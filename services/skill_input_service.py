"""
KnowBoth V2 개별 기술 입력 연동 서비스

- 기존 DB 기술 사전 사용
- 기존 기술 그룹 분류 유지
- 개별 기술 숙련도를 그룹별로 변환
- 설문 및 추천 서비스 연동
- 사용자 세션 서비스 연동
- DB 변경 없음
- Gemini API 사용 없음
"""

import sys
import math
import sqlite3
from contextlib import closing
import tempfile
from copy import deepcopy

from pathlib import Path
from collections import defaultdict
from statistics import mean


ROOT_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT_DIR))


from services.recommendation_service import (
    SKILL_GROUPS,
    load_skill_groups,
    get_common_groups,
)

from services.assessment_service import (
    recommend_from_user_input,
    get_test_answers,
)

from services.assessment_session_service import (
    submit_assessment,
    require_session,
    start_assessment_session,
    get_assessment_result,
    reset_assessment,
    end_assessment_session,
)

from services.user_session_service import (
    DB_PATH,
    get_database_hash,
    copy_test_database,
)


SERVICE_VERSION = "skill_input_v1.1_draft"


# ==================================================
# 1. DB 읽기 전용 연결
# ==================================================

def connect_readonly():

    db_path = Path(DB_PATH).resolve()

    if not db_path.is_file():
        raise FileNotFoundError(db_path)

    conn = sqlite3.connect(
        db_path.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    return conn


# ==================================================
# 2. 기존 기술 그룹 매핑 조회
# ==================================================

def load_skill_mapping():

    conn = connect_readonly()

    try:

        rows = conn.execute("""
            SELECT DISTINCT
                p.skill_id,
                s.skill_name,
                s.skill_category,
                p."group" AS skill_group

            FROM candidate_job_skill_profiles p

            LEFT JOIN skills s
                ON p.skill_id = s.skill_id

            ORDER BY
                p."group",
                s.skill_name,
                p.skill_id
        """).fetchall()

    finally:

        conn.close()

    mapping = {}

    for row in rows:

        skill_id = row["skill_id"]

        skill_name = row["skill_name"]

        group = row["skill_group"]

        if not skill_name:

            raise ValueError(
                f"기술 사전 누락: {skill_id}"
            )

        if group not in SKILL_GROUPS:

            raise ValueError(
                f"정의되지 않은 기술 그룹: "
                f"{skill_id}, {group}"
            )

        if skill_id in mapping:

            if mapping[skill_id]["group"] != group:

                raise ValueError(
                    f"기술 그룹 매핑 충돌: "
                    f"{skill_id}"
                )

            continue

        mapping[skill_id] = {
            "skill_id": skill_id,
            "skill_name": skill_name,
            "skill_category": row["skill_category"],
            "group": group,
        }

    if not mapping:

        raise ValueError(
            "기술 그룹 매핑 데이터가 없습니다."
        )

    return mapping


# ==================================================
# 3. 웹에 표시할 기술 목록
# ==================================================

def get_available_skills():

    mapping = load_skill_mapping()

    return sorted(
        mapping.values(),
        key=lambda row: (
            SKILL_GROUPS.index(row["group"]),
            row["skill_name"].casefold(),
        )
    )


def get_skills_by_group():

    grouped = {
        group: []
        for group in SKILL_GROUPS
    }

    for skill in get_available_skills():

        grouped[skill["group"]].append(skill)

    return grouped


# ==================================================
# 4. 사용자 숙련도 입력 검증
# ==================================================

def validate_proficiency(value, skill_id):

    if value is None or isinstance(value, bool):

        raise ValueError(
            f"잘못된 숙련도: {skill_id}"
        )

    try:

        score = float(value)

    except (
        TypeError,
        ValueError,
        OverflowError
    ):

        raise ValueError(
            f"숫자가 아닌 숙련도: {skill_id}"
        )

    if not math.isfinite(score):

        raise ValueError(
            f"유효하지 않은 숙련도: {skill_id}"
        )

    if not 1 <= score <= 5:

        raise ValueError(
            f"숙련도 범위 오류: {skill_id}"
        )

    return score


# ==================================================
# 5. 개별 기술을 기술 그룹으로 변환
# ==================================================

def convert_skills_to_groups(skill_inputs):

    if not isinstance(skill_inputs, dict):

        raise TypeError(
            "기술 입력은 딕셔너리여야 합니다."
        )

    mapping = load_skill_mapping()

    grouped = defaultdict(list)

    details = defaultdict(list)

    for skill_id, value in skill_inputs.items():

        if skill_id not in mapping:

            raise ValueError(
                f"추천 대상이 아닌 기술 ID: "
                f"{skill_id}"
            )

        # 미입력은 계산에서 제외
        if value is None:
            continue

        score = validate_proficiency(
            value,
            skill_id
        )

        metadata = mapping[skill_id]

        group = metadata["group"]

        grouped[group].append(score)

        details[group].append({
            "skill_id": skill_id,
            "skill_name": metadata["skill_name"],
            "proficiency": score,
        })

    group_scores = {}

    group_details = {}

    for group in SKILL_GROUPS:

        if group not in grouped:
            continue

        values = grouped[group]

        group_scores[group] = mean(values)

        group_details[group] = {
            "score": mean(values),
            "skill_count": len(values),
            "skills": details[group],
        }

    return {
        "version": SERVICE_VERSION,

        "input_skill_count": sum(
            len(values)
            for values in grouped.values()
        ),

        "input_group_count": len(group_scores),

        "skill_groups": group_scores,

        "group_details": group_details,

        "missing_groups": [
            group
            for group in SKILL_GROUPS
            if group not in group_scores
        ],
    }


# ==================================================
# 6. 공통 기술 그룹 확인
# ==================================================

def validate_common_groups(
    skill_groups,
    *,
    draft_mode=False
):

    job_groups = load_skill_groups(
        draft_mode=draft_mode
    )

    return get_common_groups(
        skill_groups,
        job_groups
    )


# ==================================================
# 7. 개별 기술 기반 직무 추천
# ==================================================

def recommend_from_individual_skills(
    answers,
    skill_inputs,
    related_years,
    *,
    draft_mode=False
):

    converted = convert_skills_to_groups(
        skill_inputs
    )

    common_groups = validate_common_groups(
        converted["skill_groups"],
        draft_mode=draft_mode
    )

    result = recommend_from_user_input(
        answers=answers,

        skill_groups=converted["skill_groups"],

        related_years=related_years,

        draft_mode=draft_mode
    )

    result["skill_input"] = converted

    result["skill_input"]["common_groups"] = (
        common_groups
    )

    result["skill_input"]["common_group_count"] = (
        len(common_groups)
    )

    return result


# ==================================================
# 8. 기존 사용자 세션 연동
# ==================================================

def submit_individual_skills(
    session_state, answers, skill_inputs, related_years,
    *, draft_mode=False, db_path=DB_PATH
):
    session = require_session(session_state, db_path=db_path)
    original = deepcopy(skill_inputs)
    converted = convert_skills_to_groups(original)
    result = submit_assessment(
        session_state=session_state,
        answers=answers,
        skill_groups=converted["skill_groups"],
        related_years=related_years,
        draft_mode=draft_mode,
        db_path=db_path,
    )
    common = result["recommendation"]["common_skill_groups"]
    converted["common_groups"] = list(common)
    converted["common_group_count"] = len(common)
    converted["original_inputs"] = original
    result["skill_input"] = converted
    current = require_session(session_state, db_path=db_path)
    if current is not session:
        raise ValueError("분석 도중 세션 변경")
    # 기존 result 내부에 보관하여 기존 초기화/종료 함수와 호환
    current["result"] = deepcopy(result)
    return deepcopy(result)


def get_individual_skill_inputs(session_state, *, db_path=DB_PATH):
    result = get_assessment_result(session_state, db_path=db_path)
    if result is None or "skill_input" not in result:
        return None
    return deepcopy(result["skill_input"]["original_inputs"])


# ==================================================
# 9. 테스트용 개별 기술 입력
# ==================================================

def create_test_skill_inputs():

    grouped = get_skills_by_group()

    inputs = {}

    for index, group in enumerate(SKILL_GROUPS):

        skills = grouped[group]

        if not skills:
            continue

        inputs[skills[0]["skill_id"]] = (
            2 + index % 3
        )

        if len(skills) >= 2:

            inputs[skills[1]["skill_id"]] = (
                3 + index % 2
            )

    return inputs


# ==================================================
# 10. 기술 매핑 테스트
# ==================================================

def test_mapping():

    mapping = load_skill_mapping()

    grouped = get_skills_by_group()

    print("\n[기존 기술 그룹 매핑]")

    print("추천 대상 고유 기술 수:", len(mapping))

    for group, skills in grouped.items():

        print(f"{group}: {len(skills)}개")

        assert len(skills) > 0

    assert len(grouped) == 9

    assert sum(
        len(skills)
        for skills in grouped.values()
    ) == len(mapping)

    print("[PASS] 기존 기술 그룹 매핑 조회")

    print("[PASS] 기술 그룹 중복 및 충돌 없음")


# ==================================================
# 11. 그룹 평균 계산 테스트
# ==================================================

def test_conversion():

    grouped = get_skills_by_group()

    group = next(
        group
        for group in SKILL_GROUPS
        if len(grouped[group]) >= 2
    )

    skill1 = grouped[group][0]["skill_id"]

    skill2 = grouped[group][1]["skill_id"]

    result = convert_skills_to_groups({
        skill1: 5,
        skill2: 1,
    })

    assert result["skill_groups"][group] == 3.0

    print("[PASS] 개별 기술 평균 계산: 5, 1 -> 3")

    result = convert_skills_to_groups({
        skill1: 5,
        skill2: None,
    })

    assert result["skill_groups"][group] == 5.0

    print("[PASS] 미입력 기술 제외")

    result = convert_skills_to_groups({
        skill1: 1,
    })

    assert result["skill_groups"][group] == 1.0

    print("[PASS] 명시적 경험 없음 1점 유지")

    result = convert_skills_to_groups({})

    assert result["input_group_count"] == 0

    print("[PASS] 빈 입력 임의 점수 생성 없음")


# ==================================================
# 12. 잘못된 입력 차단 테스트
# ==================================================

def test_invalid_inputs():

    mapping = load_skill_mapping()

    skill_id = next(iter(mapping))

    cases = [
        ("존재하지 않는 기술", {
            "INVALID-SKILL": 3
        }),

        ("숙련도 0점", {
            skill_id: 0
        }),

        ("숙련도 6점", {
            skill_id: 6
        }),

        ("문자열 오류", {
            skill_id: "abc"
        }),

        ("NaN", {
            skill_id: float("nan")
        }),

        ("무한대", {
            skill_id: float("inf")
        }),

        ("Boolean", {
            skill_id: True
        }),
    ]

    for name, inputs in cases:

        try:

            convert_skills_to_groups(inputs)

        except ValueError:

            print(f"[PASS] {name} 차단")

        else:

            raise AssertionError(
                f"{name} 차단 실패"
            )

    try:

        validate_common_groups(
            {},
            draft_mode=True
        )

    except (ValueError, RuntimeError):

        print("[PASS] 공통 그룹 3개 미만 차단")

    else:

        raise AssertionError(
            "공통 그룹 검증 실패"
        )


# ==================================================
# 13. 직무 추천 통합 테스트
# ==================================================

def test_recommendation():

    answers = get_test_answers()

    inputs = create_test_skill_inputs()

    result = recommend_from_individual_skills(
        answers=answers,

        skill_inputs=inputs,

        related_years=0,

        draft_mode=True
    )

    skill_result = result["skill_input"]

    recommendation = result["recommendation"]

    print("\n[개별 기술 입력 결과]")

    print(
        "입력 기술 수:",
        skill_result["input_skill_count"]
    )

    print(
        "입력 그룹 수:",
        skill_result["input_group_count"]
    )

    print(
        "공통 그룹 수:",
        skill_result["common_group_count"]
    )

    print("\n[기술 그룹별 점수]")

    for group, score in (
        skill_result["skill_groups"].items()
    ):

        print(f"{group}: {score:.4f}")

    print("\n[사용자 6축 점수]")

    for score in recommendation["user_vector"]:

        print(round(score, 6))

    print("\n[TOP 3 추천 결과]")

    for row in recommendation["top3"]:

        print(
            f"{row['rank']}위 | "
            f"{row['job_name']} | "
            f"{row['match_score']:.4f}"
        )

    assert len(
        recommendation["top3"]
    ) == 3

    assert len(
        recommendation["all_results"]
    ) == 5

    assert len(
        recommendation["user_vector"]
    ) == 6

    assert (
        skill_result["common_group_count"]
        >= 3
    )

    common_groups = skill_result["common_groups"]

    expected_hard_score = mean([
        skill_result["skill_groups"][group]
        for group in common_groups
    ])

    assert math.isclose(
        recommendation["user_vector"][3],
        expected_hard_score,
        abs_tol=1e-9
    )

    print("\n[PASS] 개별 기술 -> 그룹 점수")

    print("[PASS] 그룹 점수 -> 하드스킬 점수")

    print("[PASS] 하드스킬 -> 6축 추천")

    print("[PASS] TOP 3 추천 결과 생성")


# ==================================================
# 14. DB 무결성 검사
# ==================================================

def validate_database():

    conn = connect_readonly()

    try:

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        foreign_keys = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        assert integrity == "ok"

        assert not foreign_keys

    finally:

        conn.close()

    print("[PASS] DB 무결성: ok")

    print("[PASS] 외래키 위반: 0건")


# ==================================================
# 15. 전체 테스트
# ==================================================

def test_session_integration():
    with tempfile.TemporaryDirectory() as folder:
        test_db = Path(folder) / "skill_session_test.db"
        copy_test_database(test_db)
        a, b = {}, {}
        start_assessment_session(a, db_path=test_db)
        start_assessment_session(b, db_path=test_db)
        answers = get_test_answers()
        inputs = create_test_skill_inputs()
        result = submit_individual_skills(
            a, answers, inputs, 0, draft_mode=True, db_path=test_db
        )
        assert get_assessment_result(a, db_path=test_db) == result
        assert get_individual_skill_inputs(a, db_path=test_db) == inputs
        assert get_individual_skill_inputs(b, db_path=test_db) is None
        print("[PASS] 기술 원본 및 상세 결과 재조회 / 사용자 분리")
        result_b = submit_individual_skills(
            b, answers, inputs, 3, draft_mode=True, db_path=test_db
        )
        assert result_b["career"]["career_score"] == 4
        returned = get_individual_skill_inputs(a, db_path=test_db)
        returned.clear()
        assert get_individual_skill_inputs(a, db_path=test_db) == inputs
        try:
            submit_individual_skills(a, answers, {"INVALID": 3}, 0,
                                     draft_mode=True, db_path=test_db)
        except ValueError:
            pass
        else:
            raise AssertionError("잘못된 입력 차단 실패")
        assert get_assessment_result(a, db_path=test_db) == result
        print("[PASS] 외부 변경 및 잘못된 입력 영향 차단")
        reset_assessment(a, db_path=test_db)
        assert get_individual_skill_inputs(a, db_path=test_db) is None
        assert get_assessment_result(a, db_path=test_db) is None
        print("[PASS] 초기화 시 기술 상세 결과 삭제")
        assert end_assessment_session(a, db_path=test_db)["deleted"]
        assert not a
        assert get_assessment_result(b, db_path=test_db) == result_b
        assert end_assessment_session(b, db_path=test_db)["deleted"]
        assert not b
        print("[PASS] 세션 종료 및 다른 사용자 보호")
        with closing(sqlite3.connect(test_db)) as conn:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        print("[PASS] 임시 DB 무결성 및 외래키 검사")


def run_tests():

    print("=" * 70)

    print("KnowBoth V2 개별 기술 입력 통합 테스트")

    print("=" * 70)

    before_hash = get_database_hash()

    test_mapping()

    print("\n[그룹 평균 검증]")

    test_conversion()

    print("\n[잘못된 입력 검증]")

    test_invalid_inputs()

    test_recommendation()

    test_session_integration()

    print("\n[DB 검증]")

    validate_database()

    after_hash = get_database_hash()

    assert before_hash == after_hash

    print("\n" + "=" * 70)

    print("최종 검증")

    print("=" * 70)

    print("[PASS] 기존 기술 사전 재사용")

    print("[PASS] 기존 9개 기술 그룹 유지")

    print("[PASS] 개별 기술 숙련도 변환")

    print("[PASS] 설문 및 직무 추천 연동")

    print("[PASS] 실제 DB 파일 해시 변경 없음")

    print("[PASS] 개별 기술 상세 결과 세션 연동")

    print("기존 DB 스키마 변경 없음")

    print("기존 추천 알고리즘 변경 없음")

    print("Gemini API 사용 없음")

    print("잠정 점수 기반 분석")

    print("=" * 70)


if __name__ == "__main__":

    run_tests()
