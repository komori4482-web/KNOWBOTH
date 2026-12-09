
import json
import math
import sqlite3

from pathlib import Path
from statistics import mean


# ============================================================
# KnowBoth V2 추천 알고리즘 v1.2
# 가중 유클리드 거리 + 중심화 코사인 유사도
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

DB_PATH = BASE_DIR / "database" / "knowboth_v2.db"


AXES = (
    "interest",
    "aptitude",
    "work_values",
    "hard_skill",
    "soft_skill",
    "career",
)

AXIS_LABELS = (
    "흥미",
    "적성",
    "직업가치관",
    "하드스킬",
    "소프트스킬",
    "경력",
)

WEIGHTS = (1 / 6,) * 6

JOB_IDS = {
    "JOB-01",
    "JOB-02",
    "JOB-03",
    "JOB-04",
    "JOB-05",
}

SKILL_GROUPS = (
    "sql_db",
    "data_pipeline_stream",
    "cloud_platform",
    "dl_framework",
    "llm_rag_agent",
    "container_orchestration",
    "ml_data_lib",
    "web_serving",
    "cv_nlp",
)

MIN_COMMON_GROUPS = 3

# 검토 전 잠정 점수
# 테스트 모드에서만 사용



# ============================================================
# 1. 점수 검증
# ============================================================

def validate_score(value, name):

    if value is None or isinstance(value, bool):
        raise ValueError(f"{name}: 점수 입력 필요")

    try:
        value = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name}: 숫자 입력 필요")

    if not math.isfinite(value) or not 1 <= value <= 5:
        raise ValueError(f"{name}: 1~5점 범위 필요")

    return value


def validate_vector(vector):

    if len(vector) != 6:
        raise ValueError("6축 점수가 모두 필요합니다.")

    return [
        validate_score(value, AXES[i])
        for i, value in enumerate(vector)
    ]


# ============================================================
# 2. 가중 유클리드 거리
# ============================================================

def weighted_euclidean(user_vector, job_vector):

    user = validate_vector(user_vector)
    job = validate_vector(job_vector)

    return math.sqrt(
        sum(
            weight * (u - r) ** 2
            for weight, u, r in zip(
                WEIGHTS, user, job
            )
        )
    )


def calculate_match(user_vector, job_vector):

    distance = weighted_euclidean(
        user_vector,
        job_vector,
    )

    normalized_distance = distance / 4

    return max(
        0.0,
        min(
            100.0,
            (1 - normalized_distance) * 100,
        ),
    )


# ============================================================
# 3. 평균 중심화 코사인 유사도
# ============================================================

def centered_cosine(user_vector, job_vector):

    user = validate_vector(user_vector)
    job = validate_vector(job_vector)

    user_mean = mean(user)
    job_mean = mean(job)

    u = [value - user_mean for value in user]
    r = [value - job_mean for value in job]

    numerator = sum(
        a * b for a, b in zip(u, r)
    )

    user_norm = math.sqrt(
        sum(value ** 2 for value in u)
    )

    job_norm = math.sqrt(
        sum(value ** 2 for value in r)
    )

    if user_norm < 1e-12 or job_norm < 1e-12:
        return None

    similarity = numerator / (user_norm * job_norm)

    return max(-1.0, min(1.0, similarity))


def calculate_pattern_score(user_vector, job_vector):

    similarity = centered_cosine(
        user_vector,
        job_vector,
    )

    if similarity is None:
        return None

    return (similarity + 1) / 2 * 100


# ============================================================
# 4. 직군 기준 점수 조회
# ============================================================

def load_job_profiles(*, draft_mode=False):

    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)

    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True,
    )

    conn.row_factory = sqlite3.Row

    try:

        rows = conn.execute("""
            SELECT
                job_id,
                job_name,
                interest_score,
                aptitude_score,
                work_values_score,
                hard_skill_score,
                soft_skill_score,
                career_score,
                recommendation_ready
            FROM candidate_job_recommendation_profiles
            ORDER BY job_id
        """).fetchall()

        profiles = {
            row["job_id"]: dict(row)
            for row in rows
        }

        if len(rows) != 5 or set(profiles) != JOB_IDS:
            raise RuntimeError("직군 구성 불일치")

        for job_id, profile in profiles.items():

            if not draft_mode and profile["recommendation_ready"] != 1:

                raise RuntimeError(
                    f"{job_id}: 최종 추천 기준 미확정"
                )

        return profiles

    finally:
        conn.close()


# ============================================================
# 5. 직군별 하드스킬 그룹 조회
# ============================================================


def load_skill_groups(*, draft_mode=False):

    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)

    profiles = {
        job_id: {}
        for job_id in JOB_IDS
    }

    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True,
    )

    conn.row_factory = sqlite3.Row

    try:

        rows = conn.execute("""
            SELECT
                job_id,
                "group",
                group_score,
                available,
                review_status,
                import_version
            FROM candidate_job_skill_group_profiles
            ORDER BY job_id, "group"
        """).fetchall()

        seen = set()
        versions = set()

        for row in rows:

            job_id = row["job_id"]
            group = row["group"]

            if job_id not in JOB_IDS:
                continue

            if group not in SKILL_GROUPS:
                continue

            key = (job_id, group)

            if key in seen:
                raise RuntimeError(
                    f"Duplicate skill group: {key}"
                )

            seen.add(key)
            versions.add(row["import_version"])

            if row["available"] != 1:
                continue

            if not draft_mode:
                status = str(
                    row["review_status"]
                ).strip().lower()

                if status != "approved":
                    raise RuntimeError(
                        f"Unapproved skill group: {key}"
                    )

            profiles[job_id][group] = validate_score(
                row["group_score"],
                f"{job_id}/{group}",
            )

        expected = {
            (job_id, group)
            for job_id in JOB_IDS
            for group in SKILL_GROUPS
        }

        if seen != expected:
            raise RuntimeError(
                "Skill group coverage mismatch"
            )

        if len(versions) != 1 or None in versions:
            raise RuntimeError(
                "Skill group version mismatch"
            )

        return profiles

    finally:
        conn.close()


# User skill group scores

def calculate_user_group_scores(user_groups):

    if not isinstance(user_groups, dict):
        raise TypeError(
            "하드스킬 그룹 입력은 dict 형식 필요"
        )

    result = {}

    for group, values in user_groups.items():

        if group not in SKILL_GROUPS:
            raise ValueError(
                f"존재하지 않는 기술 그룹: {group}"
            )

        if values is None:
            continue

        if isinstance(values, (list, tuple)):

            if not values:
                continue

            scores = [
                validate_score(value, group)
                for value in values
            ]

            result[group] = mean(scores)

        else:

            result[group] = validate_score(
                values,
                group,
            )

    return result


# ============================================================
# 7. 모든 직군에 공통 사용 가능한 그룹
# ============================================================

def get_common_groups(user_groups, job_groups):

    common = set(user_groups)

    for job_id in JOB_IDS:

        common &= set(job_groups[job_id])

    groups = [
        group
        for group in SKILL_GROUPS
        if group in common
    ]

    if len(groups) < MIN_COMMON_GROUPS:

        raise ValueError(
            "공통 사용 가능 하드스킬 그룹 부족: "
            f"{len(groups)}개 / 최소 3개 필요"
        )

    return groups


# ============================================================
# 8. 사용자 및 직군 6축 벡터
# ============================================================

def build_user_vector(
    user_profile,
    user_groups,
    common_groups,
):

    hard_skill = mean(
        user_groups[group]
        for group in common_groups
    )

    return validate_vector([
        user_profile.get("interest"),
        user_profile.get("aptitude"),
        user_profile.get("work_values"),
        hard_skill,
        user_profile.get("soft_skill"),
        user_profile.get("career"),
    ])


def build_job_vector(
    job_profile,
    job_groups,
    common_groups,
):

    hard_skill = mean(
        job_groups[group]
        for group in common_groups
    )

    return validate_vector([
        job_profile["interest_score"],
        job_profile["aptitude_score"],
        job_profile["work_values_score"],
        hard_skill,
        job_profile["soft_skill_score"],
        job_profile["career_score"],
    ])


# ============================================================
# 9. 영역별 격차
# 양수: 사용자 점수가 직무 기준보다 높음
# 음수: 사용자 점수가 직무 기준보다 낮음
# ============================================================

def calculate_gaps(user_vector, job_vector):

    return {
        axis: round(user - job, 6)
        for axis, user, job in zip(
            AXES,
            user_vector,
            job_vector,
        )
    }


# ============================================================
# 10. 추천 결과 생성
# ============================================================

def recommend_jobs(
    user_profile,
    *,
    draft_mode=False,
):

    job_profiles = load_job_profiles(
        draft_mode=draft_mode,
    )

    job_groups = load_skill_groups(draft_mode=draft_mode)

    user_groups = calculate_user_group_scores(
        user_profile.get("skill_groups", {})
    )

    common_groups = get_common_groups(
        user_groups,
        job_groups,
    )

    user_vector = build_user_vector(
        user_profile,
        user_groups,
        common_groups,
    )

    results = []

    for job_id, profile in job_profiles.items():

        job_vector = build_job_vector(
            profile,
            job_groups[job_id],
            common_groups,
        )

        distance = weighted_euclidean(
            user_vector,
            job_vector,
        )

        match = calculate_match(
            user_vector,
            job_vector,
        )

        similarity = centered_cosine(
            user_vector,
            job_vector,
        )

        pattern_score = calculate_pattern_score(
            user_vector,
            job_vector,
        )

        results.append({
            "job_id": job_id,
            "job_name": profile["job_name"],
            "match_score": match,
            "distance": distance,
            "normalized_distance": distance / 4,
            "centered_cosine": similarity,
            "pattern_score": pattern_score,

            "radar": {
                "axes": list(AXES),
                "labels": list(AXIS_LABELS),
                "user": user_vector.copy(),
                "job": job_vector,
            },

            "gaps": calculate_gaps(
                user_vector,
                job_vector,
            ),

            "hard_skill_groups": {
                group: {
                    "user": user_groups[group],
                    "job": job_groups[job_id][group],
                }
                for group in common_groups
            },
        })

    # Match 원점수 기준 정렬
    # 동점일 때만 직군 ID 순서로 표시

    results.sort(
        key=lambda row: (
            -row["match_score"],
            row["job_id"],
        )
    )

    for rank, result in enumerate(results, start=1):

        result["rank"] = rank

    return {
        "algorithm_version": "v1.2",
        "algorithm": "weighted_euclidean",
        "draft_mode": draft_mode,
        "weights": dict(zip(AXES, WEIGHTS)),
        "common_skill_groups": common_groups,
        "common_group_count": len(common_groups),
        "user_vector": user_vector,
        "top3": results[:3],
        "all_results": results,
        "notice": (
            "Match는 직무 기준 프로파일과의 "
            "수준 근접도이며 합격 확률이 아닙니다."
        ),
    }


# ============================================================
# 11. 알고리즘 기본 검증
# ============================================================

def run_algorithm_tests():

    assert math.isclose(
        calculate_match([3] * 6, [3] * 6),
        100,
    )

    assert math.isclose(
        calculate_match([1] * 6, [5] * 6),
        0,
    )

    assert centered_cosine(
        [3] * 6,
        [1, 2, 3, 4, 5, 1],
    ) is None

    assert math.isclose(
        centered_cosine(
            [1, 2, 3, 4, 5, 3],
            [1, 2, 3, 4, 5, 3],
        ),
        1,
    )

    try:

        calculate_match(
            [None, 2, 3, 4, 5, 1],
            [1, 2, 3, 4, 5, 1],
        )

    except ValueError:
        pass

    else:
        raise AssertionError("결측치 차단 실패")

    try:

        get_common_groups(
            {"sql_db": 3},
            {
                job_id: {"sql_db": 3}
                for job_id in JOB_IDS
            },
        )

    except ValueError:
        pass

    else:
        raise AssertionError("최소 그룹 검사 실패")

    print("[PASS] 알고리즘 기본 검증")


# ============================================================
# 12. 실제 프로젝트 데이터 기반 테스트
# ============================================================

def run_tests():

    print("=" * 70)
    print("KnowBoth V2 직무 추천 테스트")
    print("=" * 70)

    run_algorithm_tests()

    # 가상 사용자
    # 실제 설문 응답자가 아닌 테스트용 데이터

    user_profile = {
        "interest": 4.6,
        "aptitude": 4.4,
        "work_values": 4.2,
        "soft_skill": 3.8,
        "career": 1.0,

        "skill_groups": {
            "sql_db": [3, 4],
            "data_pipeline_stream": [2, 2],
            "cloud_platform": [2],
            "dl_framework": [3],
            "llm_rag_agent": [2],
            "container_orchestration": [2],
            "ml_data_lib": [4, 4, 3],
            "web_serving": [3],
            "cv_nlp": [2],
        },
    }

    result = recommend_jobs(
        user_profile,
        draft_mode=True,
    )

    print("\n[공통 하드스킬 그룹]")

    for group in result["common_skill_groups"]:
        print(group)

    print(
        "사용 가능 그룹:",
        result["common_group_count"],
    )

    print("\n[사용자 6축 점수]")

    for label, score in zip(
        AXIS_LABELS,
        result["user_vector"],
    ):

        print(f"{label}: {score:.6f}")

    print("\n[전체 직군 추천 순위]")

    for row in result["all_results"]:

        pattern = row["pattern_score"]

        pattern_text = (
            f"{pattern:.4f}"
            if pattern is not None
            else "계산 불가"
        )

        print(
            f"{row['rank']}위 | "
            f"{row['job_name']} | "
            f"Match={row['match_score']:.4f} | "
            f"Distance={row['distance']:.6f} | "
            f"Pattern={pattern_text}"
        )

    print("\n[TOP 3]")

    for row in result["top3"]:

        print(
            row["rank"],
            row["job_name"],
            round(row["match_score"], 4),
        )

    print("\n[레이더 차트 연동 데이터]")

    print(json.dumps(
        result["top3"],
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
    ))

    assert len(result["all_results"]) == 5
    assert len(result["top3"]) == 3

    assert all(
        row["radar"]["user"] == result["user_vector"]
        for row in result["all_results"]
    )

    print("\n[PASS] 5개 직군 동일 사용자 벡터")
    print("[PASS] TOP 3 결과 생성")
    print("[PASS] 레이더 차트 데이터 생성")

    print("\n" + "=" * 70)
    print("추천 알고리즘 테스트 완료")
    print("잠정 점수 사용 / 최종 추천 아님")
    print("DB 변경 없음")
    print("Gemini API 사용 없음")
    print("=" * 70)


if __name__ == "__main__":

    run_tests()
