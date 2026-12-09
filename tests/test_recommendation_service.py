
from pathlib import Path
import hashlib
import math
import sqlite3

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.recommendation_service import (
    recommend_jobs,
    load_job_profiles,
    load_skill_groups,
    SKILL_GROUPS,
    DB_PATH,
)

# ============================================================
# 1. DB 변경 여부 확인
# ============================================================

def get_db_hash():
    return hashlib.sha256(
        Path(DB_PATH).read_bytes()
    ).hexdigest()


# ============================================================
# 2. 사용자 프로필 생성
# ============================================================

def make_profile(
    interest,
    aptitude,
    work_values,
    soft_skill,
    career,
    skills,
):
    return {
        "interest": interest,
        "aptitude": aptitude,
        "work_values": work_values,
        "soft_skill": soft_skill,
        "career": career,
        "skill_groups": dict(
            zip(SKILL_GROUPS, skills)
        ),
    }


# 기술 그룹 순서
# sql_db
# data_pipeline_stream
# cloud_platform
# dl_framework
# llm_rag_agent
# container_orchestration
# ml_data_lib
# web_serving
# cv_nlp

# ============================================================
# 3. 가상 사용자 8개 유형
# ============================================================

USERS = {
    "ML 중심 사용자": make_profile(
        4.5, 4.5, 4.0, 4.0, 1.0,
        [3, 2, 2, 4, 2, 2, 5, 3, 3],
    ),

    "DL 중심 사용자": make_profile(
        4.2, 4.0, 4.0, 3.8, 1.0,
        [2, 2, 3, 5, 3, 2, 4, 2, 5],
    ),

    "DS 중심 사용자": make_profile(
        4.2, 4.5, 4.0, 4.0, 1.5,
        [5, 3, 2, 3, 2, 1, 5, 2, 2],
    ),

    "DE 중심 사용자": make_profile(
        4.5, 3.6, 4.3, 4.6, 1.0,
        [5, 5, 5, 1, 1, 5, 3, 3, 1],
    ),

    "LLM 중심 사용자": make_profile(
        4.1, 4.2, 4.0, 4.4, 1.0,
        [3, 3, 4, 4, 5, 3, 3, 5, 4],
    ),

    "입문자": make_profile(
        3.0, 3.0, 3.0, 3.0, 1.0,
        [1] * 9,
    ),

    "고숙련 사용자": make_profile(
        5.0, 5.0, 5.0, 5.0, 5.0,
        [5] * 9,
    ),

    "균일 응답 사용자": make_profile(
        3.0, 3.0, 3.0, 3.0, 3.0,
        [3] * 9,
    ),
}


# ============================================================
# 4. 추천 결과 검증
# ============================================================

def validate_result(result):

    results = result["all_results"]

    assert len(results) == 5
    assert len(result["top3"]) == 3

    assert result["common_group_count"] >= 3

    assert len({
        row["job_id"]
        for row in results
    }) == 5

    scores = [
        row["match_score"]
        for row in results
    ]

    assert scores == sorted(
        scores,
        reverse=True,
    )

    assert all(
        math.isfinite(score)
        and 0 <= score <= 100
        for score in scores
    )

    assert [
        row["rank"]
        for row in results
    ] == [1, 2, 3, 4, 5]

    for row in results:

        assert len(row["radar"]["user"]) == 6
        assert len(row["radar"]["job"]) == 6

        assert (
            row["radar"]["user"]
            == result["user_vector"]
        )

        assert len(row["gaps"]) == 6

        assert all(
            1 <= score <= 5
            for score in row["radar"]["user"]
        )

        assert all(
            1 <= score <= 5
            for score in row["radar"]["job"]
        )

        pattern = row["pattern_score"]

        if pattern is not None:
            assert math.isfinite(pattern)
            assert 0 <= pattern <= 100

    assert result["top3"] == results[:3]


# ============================================================
# 5. 사용자별 추천 결과 출력
# ============================================================

def test_users():

    summary = []

    for name, profile in USERS.items():

        print("\n" + "=" * 70)
        print(name)
        print("=" * 70)

        result = recommend_jobs(
            profile,
            draft_mode=True,
        )

        validate_result(result)

        print("\n[사용자 6축 점수]")

        for axis, score in zip(
            [
                "흥미",
                "적성",
                "가치관",
                "하드스킬",
                "소프트스킬",
                "경력",
            ],
            result["user_vector"],
        ):
            print(f"{axis}: {score:.4f}")

        print("\n[전체 추천 순위]")

        for row in result["all_results"]:

            pattern = row["pattern_score"]

            pattern_text = (
                "N/A"
                if pattern is None
                else f"{pattern:.4f}"
            )

            print(
                f'{row["rank"]}위 | '
                f'{row["job_name"]} | '
                f'Match={row["match_score"]:.4f} | '
                f'Pattern={pattern_text}'
            )

        top = result["top3"][0]

        print("\n[1위 직군 역량 격차]")

        for axis, gap in top["gaps"].items():
            print(f"{axis}: {gap:+.4f}")

        scores = [
            row["match_score"]
            for row in result["all_results"]
        ]

        spread = max(scores) - min(scores)

        print(f"\n1위-5위 점수 차이: {spread:.4f}")
        print("[PASS] 추천 결과 구조 및 계산 범위 검증")

        if name == "균일 응답 사용자":

            assert all(
                row["pattern_score"] is None
                for row in result["all_results"]
            )

            print("[PASS] 균일 벡터 코사인 예외 처리")

        summary.append({
            "user": name,
            "top3": [
                row["job_name"]
                for row in result["top3"]
            ],
            "score": top["match_score"],
            "spread": spread,
        })

    return summary


# ============================================================
# 6. 기술 그룹 구성이 다른 경우 비교
# ============================================================

def test_skill_pattern():

    print("\n" + "=" * 70)
    print("하드스킬 구성 차이 분석")
    print("=" * 70)

    profile_a = make_profile(
        4, 4, 4, 4, 1,
        [5, 5, 5, 1, 1, 5, 3, 1, 1],
    )

    profile_b = make_profile(
        4, 4, 4, 4, 1,
        [1, 1, 3, 5, 5, 1, 5, 1, 5],
    )

    result_a = recommend_jobs(
        profile_a,
        draft_mode=True,
    )

    result_b = recommend_jobs(
        profile_b,
        draft_mode=True,
    )

    print("사용자 A: 데이터/인프라 기술 중심")
    print("사용자 B: DL/LLM 기술 중심")

    print(
        "A 하드스킬:",
        result_a["user_vector"][3],
    )

    print(
        "B 하드스킬:",
        result_b["user_vector"][3],
    )

    scores_a = {
        row["job_id"]: row["match_score"]
        for row in result_a["all_results"]
    }

    scores_b = {
        row["job_id"]: row["match_score"]
        for row in result_b["all_results"]
    }

    same = all(
        math.isclose(
            scores_a[job_id],
            scores_b[job_id],
            abs_tol=1e-9,
        )
        for job_id in scores_a
    )

    print("추천 점수 동일 여부:", same)

    if same:
        print(
            "[ANALYSIS] 기술별 구성이 달라도 "
            "하드스킬 평균이 같으면 "
            "추천 점수가 동일해질 수 있음"
        )

    print("알고리즘 변경 없음")


# ============================================================
# 7. 결측 및 입력 예외 검증
# ============================================================

def expect_error(name, profile):

    try:
        recommend_jobs(
            profile,
            draft_mode=True,
        )

    except (ValueError, RuntimeError) as error:
        print(f"[PASS] {name}: {error}")

    else:
        raise AssertionError(
            f"{name}: 잘못된 입력 허용"
        )


def test_invalid_inputs():

    print("\n" + "=" * 70)
    print("잘못된 입력 차단 검사")
    print("=" * 70)

    profile = make_profile(
        4, 4, 4, 4, 1,
        [3] * 9,
    )

    missing = {
        **profile,
        "interest": None,
    }

    expect_error(
        "흥미 점수 결측",
        missing,
    )

    invalid = {
        **profile,
        "aptitude": 6,
    }

    expect_error(
        "점수 범위 초과",
        invalid,
    )

    insufficient = {
        **profile,
        "skill_groups": {
            SKILL_GROUPS[0]: 3,
            SKILL_GROUPS[1]: 3,
        },
    }

    expect_error(
        "공통 기술 그룹 3개 미만",
        insufficient,
    )


# ============================================================
# 8. 최종 추천 미승인 상태 확인
# ============================================================

def test_production_guard():

    print("\n" + "=" * 70)
    print("운영 모드 승인 상태 검사")
    print("=" * 70)

    try:
        recommend_jobs(
            USERS["ML 중심 사용자"],
            draft_mode=False,
        )

    except (ValueError, RuntimeError) as error:
        print("[PASS] 미승인 추천 차단:", error)

    else:
        raise AssertionError(
            "미승인 데이터로 최종 추천 실행됨"
        )


# ============================================================
# 9. DB 무결성 검사
# ============================================================

def validate_database():

    conn = sqlite3.connect(
        Path(DB_PATH).resolve().as_uri()
        + "?mode=ro",
        uri=True,
    )

    try:

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchall()

        foreign_keys = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        assert integrity == [("ok",)]
        assert not foreign_keys

        print("[PASS] DB 무결성: ok")
        print("[PASS] 외래키 위반: 0건")

    finally:
        conn.close()


# ============================================================
# 10. 전체 실행
# ============================================================

def main():

    before_hash = get_db_hash()

    print("=" * 70)
    print("KnowBoth V2 추천 알고리즘 통합 분석")
    print("=" * 70)

    profiles = load_job_profiles(
        draft_mode=True,
    )

    groups = load_skill_groups(
        draft_mode=True,
    )

    assert len(profiles) == 5
    assert len(groups) == 5

    print("[PASS] DB 직군 프로필 5개 조회")
    print("[PASS] DB 하드스킬 그룹 조회")

    summary = test_users()

    test_skill_pattern()
    test_invalid_inputs()
    test_production_guard()

    print("\n" + "=" * 70)
    print("사용자 유형별 최종 결과")
    print("=" * 70)

    for row in summary:

        print(
            f'\n{row["user"]}'
            f' | Match={row["score"]:.4f}'
        )

        print(
            "TOP 3:",
            " > ".join(row["top3"]),
        )

        print(
            f'1위-5위 차이: '
            f'{row["spread"]:.4f}'
        )

    print("\n" + "=" * 70)
    print("최종 검증")
    print("=" * 70)

    validate_database()

    after_hash = get_db_hash()

    assert before_hash == after_hash

    print("[PASS] 실제 DB 변경 없음")
    print("[PASS] 사용자 8개 유형 검증 완료")
    print("Gemini API 호출 코드 없음")
    print("잠정 점수 기반 분석")
    print("최종 추천 알고리즘 승인 아님")
    print("=" * 70)


if __name__ == "__main__":
    main()
