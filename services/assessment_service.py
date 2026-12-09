"""
KnowBoth V2 사용자 설문 및 경력 분석 서비스

- 기존 DB 설문 49문항 사용
- 하위 영역 및 상위 영역 점수 계산
- v1.2 경력 연수 환산 기준 적용
- 기존 추천 서비스 연동
- 사용자 6축 벡터 생성
- TOP 3 추천 및 레이더 차트 데이터 생성
- 결측값 자동 대체 금지
- DB 읽기 전용
- 사용자 데이터 저장 없음
- Gemini API 사용 없음
"""

import math
import sqlite3

from pathlib import Path
from statistics import mean
from collections import defaultdict

try:
    from .recommendation_service import recommend_jobs
except ImportError:
    from recommendation_service import recommend_jobs


# ==================================================
# 1. 기본 설정
# ==================================================

BASE_DIR = Path(__file__).resolve().parents[1]

DB_PATH = BASE_DIR / "database" / "knowboth_v2.db"

SCORING_VERSION = "assessment_v1.2_draft"
CAREER_SCORING_VERSION = "career_v1.2"

DIMENSION_MAP = {
    "INTEREST": "interest",
    "APTITUDE": "aptitude",
    "WORK_VALUES": "work_values",
    "SOFT_SKILL": "soft_skill",
}

DIMENSION_LABELS = {
    "INTEREST": "흥미",
    "APTITUDE": "적성",
    "WORK_VALUES": "직업가치관",
    "SOFT_SKILL": "소프트스킬",
}

EXPECTED_STRUCTURE = {
    "INTEREST": {
        "I": 5,
        "R": 5,
        "C": 5,
    },
    "APTITUDE": {
        "MATH": 5,
        "LOGIC": 5,
        "APPLICATION": 5,
    },
    "WORK_VALUES": {
        "GROWTH": 5,
        "ACHIEVEMENT": 5,
        "STABILITY": 5,
    },
    "SOFT_SKILL": {
        "COMMUNICATION": 1,
        "COLLABORATION": 1,
        "PROBLEM_SOLVING": 1,
        "SELF_MANAGEMENT": 1,
    },
}

EXPECTED_ITEM_COUNT = 49

AXIS_LABELS = [
    "흥미",
    "적성",
    "직업가치관",
    "하드스킬",
    "소프트스킬",
    "경력",
]


# ==================================================
# 2. DB 연결
# ==================================================

def get_connection():

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"DB 파일 없음: {DB_PATH}"
        )

    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    return conn


# ==================================================
# 3. 점수 검증
# ==================================================

def validate_score(value, name):

    if value is None or isinstance(value, bool):
        raise ValueError(
            f"{name}: 점수 입력 필요"
        )

    try:
        score = float(value)

    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            f"{name}: 숫자 입력 필요"
        )

    if not math.isfinite(score):
        raise ValueError(
            f"{name}: 유효하지 않은 점수"
        )

    if not 1 <= score <= 5:
        raise ValueError(
            f"{name}: 1~5점 범위 필요"
        )

    return score


def validate_likert(value, item_id):

    score = validate_score(
        value,
        f"문항 {item_id}"
    )

    if not score.is_integer():
        raise ValueError(
            f"문항 {item_id}: "
            "1~5 사이의 정수 응답 필요"
        )

    return int(score)


# ==================================================
# 4. 기존 DB 설문 문항 조회
# ==================================================

def load_assessment_items():

    conn = get_connection()

    try:

        rows = conn.execute("""
            SELECT
                a.item_id,
                a.dimension_id,
                d.dimension_code,
                a.subdimension_code,
                a.question_text,
                a.response_type,
                a.scoring_rule
            FROM assessment_items a
            JOIN competency_dimensions d
                ON a.dimension_id = d.dimension_id
            WHERE a.is_active = 1
            ORDER BY a.item_id
        """).fetchall()

    finally:
        conn.close()

    items = [dict(row) for row in rows]

    if len(items) != EXPECTED_ITEM_COUNT:

        raise RuntimeError(
            "설문 문항 수 불일치: "
            f"{len(items)}개 / "
            f"기준 {EXPECTED_ITEM_COUNT}개"
        )

    actual_structure = defaultdict(
        lambda: defaultdict(int)
    )

    for item in items:

        dimension = item["dimension_code"]
        subdimension = item["subdimension_code"]

        if item["response_type"] != "LIKERT_5":

            raise RuntimeError(
                "지원하지 않는 응답 형식: "
                f"{item['item_id']}"
            )

        if item["scoring_rule"] != "DIRECT":

            raise RuntimeError(
                "지원하지 않는 채점 규칙: "
                f"{item['item_id']}"
            )

        actual_structure[dimension][
            subdimension
        ] += 1

    actual_structure = {
        dimension: dict(groups)
        for dimension, groups
        in actual_structure.items()
    }

    if actual_structure != EXPECTED_STRUCTURE:

        raise RuntimeError(
            "기존 설문 영역 구조와 "
            "현재 DB 구조가 일치하지 않습니다."
        )

    return items


# ==================================================
# 5. 사용자 응답 검증
# ==================================================

def validate_answers(answers, items):

    if not isinstance(answers, dict):

        raise ValueError(
            "설문 응답은 dict 형식이어야 합니다."
        )

    normalized = {}

    for key, value in answers.items():

        if isinstance(key, bool):

            raise ValueError(
                f"잘못된 문항 ID: {key}"
            )

        if not isinstance(key, (int, str)):

            raise ValueError(
                f"잘못된 문항 ID: {key}"
            )

        try:

            item_id = int(key)

        except (TypeError, ValueError):

            raise ValueError(
                f"잘못된 문항 ID: {key}"
            )

        if item_id in normalized:

            raise ValueError(
                f"중복 응답: 문항 {item_id}"
            )

        normalized[item_id] = validate_likert(
            value,
            item_id
        )

    expected_ids = {
        item["item_id"]
        for item in items
    }

    received_ids = set(normalized)

    missing_ids = sorted(
        expected_ids - received_ids
    )

    unknown_ids = sorted(
        received_ids - expected_ids
    )

    if missing_ids:

        raise ValueError(
            f"미응답 문항: {missing_ids}"
        )

    if unknown_ids:

        raise ValueError(
            f"존재하지 않는 문항: {unknown_ids}"
        )

    return normalized


# ==================================================
# 6. 하위 영역 및 상위 영역 점수 계산
# ==================================================

def calculate_assessment_scores(answers):

    items = load_assessment_items()

    answers = validate_answers(
        answers,
        items
    )

    grouped = defaultdict(
        lambda: defaultdict(list)
    )

    for item in items:

        dimension = item["dimension_code"]

        subdimension = item[
            "subdimension_code"
        ]

        score = answers[item["item_id"]]

        grouped[dimension][subdimension].append(
            score
        )

    subdimension_scores = {}
    dimension_scores = {}

    for dimension, subgroups in grouped.items():

        subdimension_scores[dimension] = {}

        for subdimension, scores in subgroups.items():

            subdimension_scores[dimension][
                subdimension
            ] = mean(scores)

        dimension_scores[dimension] = mean(
            subdimension_scores[dimension].values()
        )

    return {
        "scoring_version": SCORING_VERSION,
        "answered_count": len(answers),
        "subdimension_scores": subdimension_scores,
        "dimension_scores": dimension_scores,
        "review_status": "PENDING",
    }


# ==================================================
# 7. 경력 연수 환산
# ==================================================
#
# 추천 알고리즘 및 그래프 설계서 v1.2
# 2.4.4 경력 영역 확정 기준
#
# 0년          : 1.0
# 0년 초과~1년 : 1.5
# 1년~2년 미만 : 2.0
# 2년~3년 미만 : 3.0
# 3년~5년 미만 : 4.0
# 5년 이상     : 5.0
#
# 결측값을 신입으로 대체하지 않음
# ==================================================

def calculate_career_score(related_years):

    if related_years is None or isinstance(
        related_years, bool
    ):

        raise ValueError(
            "직무 관련 경력 연수를 입력해야 합니다."
        )

    try:

        years = float(related_years)

    except (TypeError, ValueError, OverflowError):

        raise ValueError(
            "경력 연수는 숫자로 입력해야 합니다."
        )

    if not math.isfinite(years):

        raise ValueError(
            "유효하지 않은 경력 연수입니다."
        )

    if years < 0:

        raise ValueError(
            "경력 연수는 음수일 수 없습니다."
        )

    if years == 0:
        return 1.0

    if years < 1:
        return 1.5

    if years < 2:
        return 2.0

    if years < 3:
        return 3.0

    if years < 5:
        return 4.0

    return 5.0


# ==================================================
# 8. 추천 서비스 입력 형식 변환
# ==================================================

def build_user_profile(
    answers,
    skill_groups,
    career_score
):

    assessment = calculate_assessment_scores(
        answers
    )

    if not isinstance(skill_groups, dict):

        raise ValueError(
            "기술 그룹은 dict 형식이어야 합니다."
        )

    career = validate_score(
        career_score,
        "경력"
    )

    user_profile = {}

    for dimension, key in DIMENSION_MAP.items():

        user_profile[key] = (
            assessment["dimension_scores"][
                dimension
            ]
        )

    user_profile["career"] = career

    user_profile["skill_groups"] = skill_groups

    return {
        "assessment": assessment,
        "user_profile": user_profile,
    }


# ==================================================
# 9. 설문 및 추천 서비스 통합
# ==================================================
#
# 기존 함수 유지
# 이미 환산된 경력 점수를 입력받는 방식
# ==================================================

def recommend_from_assessment(
    answers,
    skill_groups,
    career_score,
    *,
    draft_mode=False
):

    if not draft_mode:

        raise RuntimeError(
            "설문 점수 변환 및 소프트스킬 "
            "매핑이 최종 승인되지 않았습니다. "
            "현재는 draft_mode=True만 "
            "사용할 수 있습니다."
        )

    converted = build_user_profile(
        answers=answers,
        skill_groups=skill_groups,
        career_score=career_score
    )

    recommendation = recommend_jobs(
        converted["user_profile"],
        draft_mode=draft_mode
    )

    return {
        "scoring_version": SCORING_VERSION,
        "assessment": converted["assessment"],
        "user_profile": converted["user_profile"],
        "recommendation": recommendation,
        "draft_mode": draft_mode,
        "notice": (
            "잠정 설문 및 직군 기준 점수 기반 "
            "추천 결과입니다."
        ),
        "warnings": [
            "소프트스킬 세부 영역 매핑 "
            "최종 검토 필요",

            "경력 점수는 기존 기준에 따라 "
            "변환된 1~5점 입력값 사용",

            "Match는 취업 가능성이 아닌 "
            "직군 기준과의 유사도",
        ],
    }


# ==================================================
# 10. 실제 사용자 입력 기반 통합 추천
# ==================================================
#
# 웹에서 최종 호출할 함수
#
# answers       : 설문 49문항 응답
# skill_groups  : 기술 그룹별 숙련도
# related_years : 실제 직무 관련 경력 연수
#
# ==================================================

def recommend_from_user_input(
    answers,
    skill_groups,
    related_years,
    *,
    draft_mode=False
):

    career_score = calculate_career_score(
        related_years
    )

    result = recommend_from_assessment(
        answers=answers,
        skill_groups=skill_groups,
        career_score=career_score,
        draft_mode=draft_mode
    )

    result["career"] = {
        "related_years": float(related_years),
        "career_score": career_score,
        "scoring_version": CAREER_SCORING_VERSION,
    }

    return result


# ==================================================
# 11. 테스트용 사용자 기술 데이터
# ==================================================

def get_test_skill_groups():

    return {
        "sql_db": [3, 4],
        "data_pipeline_stream": [2, 2],
        "cloud_platform": [2],
        "dl_framework": [3],
        "llm_rag_agent": [2],
        "container_orchestration": [2],
        "ml_data_lib": [4, 4, 3],
        "web_serving": [3],
        "cv_nlp": [2],
    }


# ==================================================
# 12. 테스트용 설문 응답
# ==================================================

def get_test_answers():

    items = load_assessment_items()

    answer_values = [

        # 흥미 I
        5, 5, 4, 5, 4,

        # 흥미 R
        4, 5, 4, 4, 5,

        # 흥미 C
        4, 4, 3, 4, 4,

        # 적성 MATH
        4, 4, 5, 4, 4,

        # 적성 LOGIC
        5, 5, 4, 5, 4,

        # 적성 APPLICATION
        4, 4, 5, 4, 4,

        # 가치관 GROWTH
        5, 5, 4, 5, 5,

        # 가치관 ACHIEVEMENT
        4, 4, 4, 5, 4,

        # 가치관 STABILITY
        4, 4, 3, 4, 4,

        # 소프트스킬
        4, 4, 5, 3,
    ]

    assert len(answer_values) == len(items)

    return {
        item["item_id"]: score
        for item, score in zip(
            items,
            answer_values
        )
    }


# ==================================================
# 13. 결과 출력
# ==================================================

def print_assessment_result(result):

    assessment = result["assessment"]

    print("\n[설문 응답 수]")

    print(
        assessment["answered_count"]
    )

    print("\n[하위 영역 점수]")

    for dimension, groups in (
        assessment["subdimension_scores"].items()
    ):

        print(
            f"\n{DIMENSION_LABELS[dimension]}"
        )

        for group, score in groups.items():

            print(
                f"  {group}: {score:.4f}"
            )

    print("\n[사용자 설문 영역 점수]")

    for dimension, score in (
        assessment["dimension_scores"].items()
    ):

        print(
            f"{DIMENSION_LABELS[dimension]}: "
            f"{score:.4f}"
        )

    if "career" in result:

        career = result["career"]

        print("\n[사용자 경력 환산]")

        print(
            f"실제 경력: "
            f"{career['related_years']}년"
        )

        print(
            f"환산 점수: "
            f"{career['career_score']}점"
        )

    recommendation = result["recommendation"]

    print("\n[최종 사용자 6축 점수]")

    for label, score in zip(
        AXIS_LABELS,
        recommendation["user_vector"]
    ):

        print(
            f"{label}: {score:.4f}"
        )

    print("\n[공통 기술 그룹]")

    print(
        recommendation["common_group_count"]
    )

    print("\n[TOP 3 추천 결과]")

    for item in recommendation["top3"]:

        print(
            f"{item['rank']}위 | "
            f"{item['job_name']} | "
            f"Match={item['match_score']:.4f}"
        )

    print("\n[1위 직군 레이더 차트 데이터]")

    radar = recommendation["top3"][0]["radar"]

    print("영역:", radar["labels"])
    print("사용자:", radar["user"])
    print("직군:", radar["job"])


# ==================================================
# 14. 기존 설문 통합 테스트
# ==================================================

def run_tests():

    print("=" * 70)
    print("KnowBoth V2 설문 추천 통합 테스트")
    print("=" * 70)

    items = load_assessment_items()

    assert len(items) == 49

    print("[PASS] 기존 DB 설문 49문항 조회")
    print("[PASS] 설문 영역 구조 일치")
    print("[PASS] 기존 채점 규칙 일치")

    answers = get_test_answers()

    skill_groups = get_test_skill_groups()

    career_score = 1.0

    result = recommend_from_assessment(
        answers=answers,
        skill_groups=skill_groups,
        career_score=career_score,
        draft_mode=True
    )

    print_assessment_result(result)

    assert (
        result["assessment"]["answered_count"]
        == 49
    )

    assert len(
        result["recommendation"]["user_vector"]
    ) == 6

    assert len(
        result["recommendation"]["top3"]
    ) == 3

    assert len(
        result["recommendation"]["all_results"]
    ) == 5

    expected_scores = {
        "INTEREST": 64 / 15,
        "APTITUDE": 65 / 15,
        "WORK_VALUES": 64 / 15,
        "SOFT_SKILL": 4.0,
    }

    for dimension, expected in (
        expected_scores.items()
    ):

        actual = result["assessment"][
            "dimension_scores"
        ][dimension]

        assert math.isclose(
            actual,
            expected,
            abs_tol=1e-9
        ), f"{dimension} 점수 계산 불일치"

    print("\n[PASS] 설문 점수 계산")
    print("[PASS] 사용자 6축 벡터 생성")
    print("[PASS] 전체 5개 직군 추천")
    print("[PASS] TOP 3 생성")
    print("[PASS] 레이더 차트 데이터 생성")

    # ----------------------------------------------
    # 잘못된 설문 응답 차단
    # ----------------------------------------------

    print("\n[잘못된 응답 차단 검사]")

    invalid_cases = []

    missing = answers.copy()
    missing.pop(1)

    invalid_cases.append(
        ("문항 누락", missing)
    )

    invalid_score = answers.copy()
    invalid_score[1] = 6

    invalid_cases.append(
        ("점수 범위 초과", invalid_score)
    )

    fractional = answers.copy()
    fractional[1] = 3.5

    invalid_cases.append(
        ("정수가 아닌 설문 응답", fractional)
    )

    unknown = answers.copy()
    unknown[999] = 4

    invalid_cases.append(
        ("존재하지 않는 문항", unknown)
    )

    for name, invalid_answers in invalid_cases:

        try:

            calculate_assessment_scores(
                invalid_answers
            )

        except ValueError as error:

            print(
                f"[PASS] {name}: {error}"
            )

        else:

            raise AssertionError(
                f"[FAIL] {name} 차단 실패"
            )

    # ----------------------------------------------
    # 미승인 운영 모드 차단
    # ----------------------------------------------

    try:

        recommend_from_assessment(
            answers=answers,
            skill_groups=skill_groups,
            career_score=career_score,
            draft_mode=False
        )

    except RuntimeError as error:

        print(
            f"[PASS] 미승인 운영 모드 차단: "
            f"{error}"
        )

    else:

        raise AssertionError(
            "미승인 운영 모드 차단 실패"
        )

    print("\n[PASS] 설문 추천 통합 테스트 완료")


# ==================================================
# 15. 경력 환산 테스트
# ==================================================

def run_career_tests():

    print("\n" + "=" * 70)
    print("KnowBoth V2 경력 환산 테스트")
    print("=" * 70)

    test_cases = [
        (0, 1.0),
        (0.1, 1.5),
        (0.5, 1.5),
        (0.9999, 1.5),
        (1, 2.0),
        (1.5, 2.0),
        (1.9999, 2.0),
        (2, 3.0),
        (2.5, 3.0),
        (2.9999, 3.0),
        (3, 4.0),
        (4, 4.0),
        (4.9999, 4.0),
        (5, 5.0),
        (10, 5.0),
    ]

    for years, expected in test_cases:

        actual = calculate_career_score(
            years
        )

        assert actual == expected, (
            f"경력 환산 오류: {years}년"
        )

        print(
            f"[PASS] {years}년 -> {actual}점"
        )

    # ----------------------------------------------
    # 잘못된 경력 입력 차단
    # ----------------------------------------------

    print("\n[잘못된 경력 입력 차단]")

    invalid_cases = [
        None,
        -1,
        "",
        "abc",
        True,
        float("nan"),
        float("inf"),
    ]

    for value in invalid_cases:

        try:

            calculate_career_score(value)

        except ValueError as error:

            print(
                f"[PASS] {value!r}: {error}"
            )

        else:

            raise AssertionError(
                f"잘못된 경력 입력 허용: {value}"
            )

    # ----------------------------------------------
    # 실제 설문 + 기술 + 경력 연수 통합 테스트
    # ----------------------------------------------

    items = load_assessment_items()

    answers = {
        item["item_id"]: 4
        for item in items
    }

    skill_groups = get_test_skill_groups()

    print("\n[경력 연수별 추천 결과]")

    for years in [0, 0.5, 1, 2, 3, 5]:

        result = recommend_from_user_input(
            answers=answers,
            skill_groups=skill_groups,
            related_years=years,
            draft_mode=True
        )

        recommendation = result[
            "recommendation"
        ]

        career_score = result[
            "career"
        ]["career_score"]

        assert recommendation[
            "user_vector"
        ][5] == career_score

        assert len(
            recommendation["top3"]
        ) == 3

        assert len(
            recommendation["all_results"]
        ) == 5

        print(
            f"\n경력: {years}년 | "
            f"환산: {career_score}점"
        )

        for item in recommendation["top3"]:

            print(
                f"  {item['rank']}위 | "
                f"{item['job_name']} | "
                f"Match="
                f"{item['match_score']:.4f}"
            )

    # ----------------------------------------------
    # 기존 함수와 신규 함수 결과 일치 확인
    # ----------------------------------------------

    old_result = recommend_from_assessment(
        answers=answers,
        skill_groups=skill_groups,
        career_score=1.5,
        draft_mode=True
    )

    new_result = recommend_from_user_input(
        answers=answers,
        skill_groups=skill_groups,
        related_years=0.5,
        draft_mode=True
    )

    assert (
        old_result["recommendation"]
        == new_result["recommendation"]
    )

    print(
        "\n[PASS] 기존 함수와 신규 함수 "
        "추천 결과 일치"
    )

    # ----------------------------------------------
    # 신규 함수 운영 모드 차단 확인
    # ----------------------------------------------

    try:

        recommend_from_user_input(
            answers=answers,
            skill_groups=skill_groups,
            related_years=0,
            draft_mode=False
        )

    except RuntimeError as error:

        print(
            f"[PASS] 신규 함수 운영 모드 차단: "
            f"{error}"
        )

    else:

        raise AssertionError(
            "신규 함수 운영 모드 차단 실패"
        )

    print("\n[PASS] v1.2 경력 환산 기준 적용")
    print("[PASS] 경력 구간 경계값 검사")
    print("[PASS] 경력 결측 및 잘못된 입력 차단")
    print("[PASS] 실제 경력 연수 추천 연동")
    print("[PASS] 사용자 6축 경력 점수 일치")
    print("[PASS] TOP 3 추천 생성")


# ==================================================
# 16. 최종 DB 무결성 검사
# ==================================================

def validate_database():

    conn = get_connection()

    try:

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        fk_errors = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        assert integrity == "ok"

        assert len(fk_errors) == 0

    finally:

        conn.close()

    print("[PASS] DB 무결성: ok")
    print("[PASS] 외래키 위반: 0건")


# ==================================================
# 17. 전체 테스트 실행
# ==================================================

def main():

    run_tests()

    run_career_tests()

    print("\n" + "=" * 70)
    print("KnowBoth V2 최종 통합 검증")
    print("=" * 70)

    validate_database()

    print("[PASS] 기존 DB 설문 조회")
    print("[PASS] 49문항 응답 검증")
    print("[PASS] 13개 하위 영역 계산")
    print("[PASS] 설문 상위 영역 계산")
    print("[PASS] 경력 연수 자동 환산")
    print("[PASS] 사용자 6축 벡터 생성")
    print("[PASS] DB 기반 5개 직군 추천")
    print("[PASS] TOP 3 추천 생성")
    print("[PASS] 레이더 차트 데이터 생성")
    print("[PASS] 기존 추천 함수 호환")
    print("[PASS] 잘못된 입력 차단")
    print("[PASS] 미승인 운영 모드 차단")

    print("-" * 70)

    print("DB 읽기 전용")
    print("사용자 데이터 저장 없음")
    print("기존 추천 알고리즘 변경 없음")
    print("Gemini API 사용 없음")
    print("잠정 점수 기반 분석")
    print("최종 운영 승인 아님")

    print("=" * 70)


if __name__ == "__main__":

    main()