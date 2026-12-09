import csv
import json
import math

from pathlib import Path
from statistics import mean, median
from collections import defaultdict, Counter


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT / "data" / "processed" / "full_analysis"

OUTPUT_DIR = ROOT / "data" / "processed" / "job_profiles"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

VERSION = "job_profiles_v1.2_candidate"

JOBS = {
    "JOB-01": "머신러닝 엔지니어",
    "JOB-02": "딥러닝 엔지니어",
    "JOB-03": "데이터 사이언티스트",
    "JOB-04": "데이터 엔지니어",
    "JOB-05": "LLM 엔지니어"
}

COMPETENCIES = {
    1: "논리적 사고",
    2: "분석적 사고",
    3: "수학적 사고",
    4: "시스템 사고",
    5: "문제 해결",
    6: "탐구성",
    7: "실험 선호",
    8: "창의성",
    9: "체계성",
    10: "협업 선호"
}

SOFT_IDS = [5, 9, 10, 8]

GROUPS = [
    "sql_db",
    "data_pipeline_stream",
    "cloud_platform",
    "dl_framework",
    "llm_rag_agent",
    "container_orchestration",
    "ml_data_lib",
    "web_serving",
    "cv_nlp"
]

MIN_SKILL_SAMPLES = 5
MIN_JOB_SAMPLES = 20


# ============================================================
# 2. 공통 함수
# ============================================================

def read_csv(filename):

    path = DATA_DIR / filename

    if not path.is_file():
        raise FileNotFoundError(path)

    with path.open(
        encoding="utf-8-sig",
        newline=""
    ) as f:

        return list(csv.DictReader(f))


def write_csv(filename, rows):

    if not rows:
        print(f"저장할 데이터 없음: {filename}")
        return

    columns = list(dict.fromkeys(
        key
        for row in rows
        for key in row
    ))

    path = OUTPUT_DIR / filename

    with path.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=columns
        )

        writer.writeheader()
        writer.writerows(rows)

    print(f"CSV 저장: {filename} ({len(rows)}건)")


def number(value):

    try:

        result = float(value)

        if not math.isfinite(result):
            return None

        return result

    except (ValueError, TypeError):
        return None


def safe_mean(values):

    values = [
        value for value in values
        if value is not None
    ]

    return mean(values) if values else None


def rounded(value):

    if value is None:
        return None

    return round(value, 6)


def ratio(numerator, denominator):

    if denominator == 0:
        return None

    return numerator / denominator


def flag(value):

    return str(value).strip().lower() in {
        "1", "true", "yes"
    }


# ============================================================
# 3. 기존 전체 분석 데이터 불러오기
# ============================================================

postings = read_csv("postings.csv")

competency_data = read_csv(
    "posting_competencies.csv"
)

skill_data = read_csv(
    "posting_skills_normalized.csv"
)

print("=" * 70)
print("KnowBoth V2 직군별 기준 점수 산출")
print("=" * 70)

print("공고·직군 연결:", len(postings))
print("공고별 역량 연결:", len(competency_data))
print("정규화 기술 연결:", len(skill_data))
print("Gemini API 사용 없음")
print("DB 변경 없음")


# ============================================================
# 4. 직군별 분석 대상 구성
# ============================================================

job_postings = defaultdict(set)

job_text_postings = defaultdict(set)

job_skill_postings = defaultdict(set)

posting_map = {}

for row in postings:

    job_id = row["job_id"]
    posting_id = row["posting_id"]

    if job_id not in JOBS:
        continue

    key = (job_id, posting_id)

    posting_map[key] = row

    job_postings[job_id].add(posting_id)

    if flag(row.get("has_text")):

        job_text_postings[job_id].add(
            posting_id
        )

for row in skill_data:

    job_id = row["job_id"]
    posting_id = row["posting_id"]

    if (job_id, posting_id) not in posting_map:
        continue

    # 기술 분석이 수행된 공고
    # 특정 그룹에 속하지 않는 기술도 분모에 포함

    job_skill_postings[job_id].add(
        posting_id
    )


# ============================================================
# 5. 공통역량 출현 공고 집계
# ============================================================

competency_postings = defaultdict(set)

competency_strengths = defaultdict(dict)

for row in competency_data:

    job_id = row["job_id"]

    posting_id = row["posting_id"]

    competency_id = int(
        row["competency_id"]
    )

    if competency_id not in COMPETENCIES:
        continue

    if posting_id not in job_text_postings[job_id]:
        continue

    key = (job_id, competency_id)

    competency_postings[key].add(
        posting_id
    )

    strength = number(
        row.get("connection_strength")
    )

    if strength is not None:

        previous = competency_strengths[
            key
        ].get(posting_id, 0)

        competency_strengths[
            key
        ][posting_id] = max(
            previous,
            strength
        )


# ============================================================
# 6. 직군별 공통역량 요구 비율 계산
# ============================================================

competency_profiles = []

frequency_map = {}

for job_id, job_name in JOBS.items():

    total = len(
        job_text_postings[job_id]
    )

    for competency_id, name in COMPETENCIES.items():

        key = (job_id, competency_id)

        count = len(
            competency_postings[key]
        )

        frequency = ratio(
            count,
            total
        )

        frequency_map[key] = frequency

        strengths = list(
            competency_strengths[key].values()
        )

        weighted_ratio = ratio(
            sum(strengths),
            total
        )

        competency_profiles.append({

            "job_id": job_id,

            "job_name": job_name,

            "competency_id": competency_id,

            "competency_name": name,

            "demand_count": count,

            "total_postings": total,

            "demand_ratio": rounded(frequency),

            "mean_connection_strength": rounded(
                safe_mean(strengths)
            ),

            "weighted_demand_ratio": rounded(
                weighted_ratio
            ),

            "sample_warning": int(
                total < MIN_JOB_SAMPLES
            ),

            "review_status": "pending"
        })


# ============================================================
# 7. 공통역량 1~5점 상대 환산
# ============================================================

competency_score_map = {}

for competency_id in COMPETENCIES:

    values = [

        frequency_map.get(
            (job_id, competency_id)
        )

        for job_id in JOBS
    ]

    valid = [
        value for value in values
        if value is not None
    ]

    maximum = max(valid, default=0)

    for job_id in JOBS:

        key = (job_id, competency_id)

        frequency = frequency_map.get(key)

        if frequency is None or maximum == 0:

            score = None

        else:

            score = 1 + (
                4 * frequency / maximum
            )

        competency_score_map[key] = score

for row in competency_profiles:

    key = (
        row["job_id"],
        row["competency_id"]
    )

    row["profile_score"] = rounded(
        competency_score_map[key]
    )


# ============================================================
# 8. 소프트스킬 기준 점수
# ============================================================

soft_profiles = []

soft_score_map = {}

for job_id, job_name in JOBS.items():

    scores = [

        competency_score_map.get(
            (job_id, competency_id)
        )

        for competency_id in SOFT_IDS
    ]

    valid = [
        score for score in scores
        if score is not None
    ]

    # 모든 직군에서 출현 빈도가 0인 역량은
    # 공통적으로 제외

    score = safe_mean(valid)

    soft_score_map[job_id] = score

    soft_profiles.append({

        "job_id": job_id,

        "job_name": job_name,

        "problem_solving_score": rounded(
            scores[0]
        ),

        "systematic_score": rounded(
            scores[1]
        ),

        "collaboration_score": rounded(
            scores[2]
        ),

        "creativity_score": rounded(
            scores[3]
        ),

        "soft_skill_score": rounded(score),

        "valid_competencies": len(valid),

        "missing_warning": int(
            len(valid) < len(SOFT_IDS)
        ),

        "review_status": "pending"
    })


# ============================================================
# 9. 추천 대상 기술 구성
# ============================================================

skill_records = defaultdict(dict)

skill_metadata = {}

for row in skill_data:

    if row.get("skill_scope") != "recommendation_group":
        continue

    job_id = row["job_id"]
    posting_id = row["posting_id"]

    skill_id = row.get("skill_id", "").strip()

    group = row.get("group", "").strip()

    if not skill_id or group not in GROUPS:
        continue

    if (job_id, posting_id) not in posting_map:
        continue

    key = (job_id, skill_id)

    skill_metadata[skill_id] = {
        "skill_name": row["skill_name"],
        "group": group
    }

    mentions = number(row.get("mentions"))

    strength = number(row.get("strength"))

    requirement = number(
        row.get("requirement_score")
    )

    if mentions is not None:

        mentions = min(
            max(mentions, 0),
            3
        )

    if strength not in {1.0, 0.5, 0.25}:
        strength = None

    if requirement not in {4.0, 3.0, 2.0}:
        requirement = None

    current = skill_records[key].get(
        posting_id
    )

    if current is None:

        skill_records[key][posting_id] = {

            "mentions": mentions,

            "strength": strength,

            "requirement": requirement
        }

    else:

        if mentions is not None:

            previous = current["mentions"]

            current["mentions"] = (
                mentions
                if previous is None
                else max(previous, mentions)
            )

        if strength is not None:

            previous = current["strength"]

            if previous is None or strength > previous:

                current["strength"] = strength

                current["requirement"] = requirement


# ============================================================
# 10. 기술별 F, M, R, I, Req 계산
# ============================================================

skill_profiles = []

for job_id, job_name in JOBS.items():

    total = len(
        job_skill_postings[job_id]
    )

    for skill_id, metadata in sorted(
        skill_metadata.items()
    ):

        records = list(

            skill_records[
                (job_id, skill_id)
            ].values()
        )

        demand_count = len(records)

        F = ratio(
            demand_count,
            total
        )

        mention_values = [

            row["mentions"] / 3

            for row in records

            if row["mentions"] is not None
        ]

        strength_values = [

            row["strength"]

            for row in records

            if row["strength"] is not None
        ]

        requirement_values = [

            row["requirement"]

            for row in records

            if row["requirement"] is not None
        ]

        M = safe_mean(mention_values)

        R = safe_mean(strength_values)

        # 요구 수준은 분류 가능한 표본 5개 이상

        if len(requirement_values) >= MIN_SKILL_SAMPLES:

            Req = mean(requirement_values)

        else:

            Req = None

        I = None

        importance_method = "unavailable"

        if F is not None and M is not None:

            if R is not None:

                I = (
                    0.5 * F
                    + 0.2 * M
                    + 0.3 * R
                )

                importance_method = "FMR"

            else:

                # v1.2: R 미확인 시 F:M = 5:2

                I = (
                    5 * F + 2 * M
                ) / 7

                importance_method = "FM_reweighted"

        # M이 없는 경우의 재가중 규칙은
        # 팀 설계에서 확정되지 않았으므로
        # 중요도 계산 대상에서 제외

        eligible = int(

            I is not None

            and Req is not None

            and I > 0

            and total >= MIN_JOB_SAMPLES
        )

        skill_profiles.append({

            "job_id": job_id,

            "job_name": job_name,

            "skill_id": skill_id,

            "skill_name": metadata["skill_name"],

            "group": metadata["group"],

            "demand_count": demand_count,

            "total_postings": total,

            "F": rounded(F),

            "M": rounded(M),

            "R": rounded(R),

            "I": rounded(I),

            "Req": rounded(Req),

            "mention_sample_count": len(
                mention_values
            ),

            "strength_sample_count": len(
                strength_values
            ),

            "requirement_sample_count": len(
                requirement_values
            ),

            "mention_coverage": rounded(
                ratio(
                    len(mention_values),
                    demand_count
                )
            ),

            "strength_coverage": rounded(
                ratio(
                    len(strength_values),
                    demand_count
                )
            ),

            "importance_method": importance_method,

            "eligible_for_scoring": eligible,

            "review_status": "pending"
        })


# ============================================================
# 11. 기술 그룹별 요구 수준 계산
# ============================================================

group_profiles = []

group_score_map = {}

for job_id, job_name in JOBS.items():

    for group in GROUPS:

        all_skills = [

            row for row in skill_profiles

            if row["job_id"] == job_id

            and row["group"] == group
        ]

        valid = [

            row for row in all_skills

            if row["eligible_for_scoring"] == 1
        ]

        denominator = sum(

            row["I"] for row in valid
        )

        numerator = sum(

            row["I"] * row["Req"]

            for row in valid
        )

        score = ratio(
            numerator,
            denominator
        )

        group_score_map[
            (job_id, group)
        ] = score

        group_profiles.append({

            "job_id": job_id,

            "job_name": job_name,

            "group": group,

            "group_score": rounded(score),

            "eligible_skill_count": len(valid),

            "total_skill_count": len(all_skills),

            "importance_sum": rounded(
                denominator
            ),

            "available": int(
                score is not None
            ),

            "review_status": "pending"
        })


# ============================================================
# 12. 5개 직군 공통 기술 그룹
# ============================================================

common_groups = [

    group

    for group in GROUPS

    if all(

        group_score_map.get(
            (job_id, group)
        ) is not None

        for job_id in JOBS
    )
]

hard_score_map = {}

for job_id in JOBS:

    if len(common_groups) < 3:

        hard_score_map[job_id] = None

    else:

        hard_score_map[job_id] = mean([

            group_score_map[
                (job_id, group)
            ]

            for group in common_groups
        ])


# ============================================================
# 13. 경력 점수 변환
# ============================================================

def career_score(years):

    if years is None or years < 0:
        return None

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


# ============================================================
# 14. 직군별 경력 기준 점수
# ============================================================

career_profiles = []

career_score_map = {}

career_distribution = []

for job_id, job_name in JOBS.items():

    scores = []

    distribution = Counter()

    total = len(
        job_postings[job_id]
    )

    for posting_id in job_postings[job_id]:

        row = posting_map[
            (job_id, posting_id)
        ]

        kind = row.get("career_type")

        years = number(
            row.get("min_years")
        )

        status = row.get("career_status")

        if status != "valid":

            years = None

        elif kind in {

            "entry",
            "any_experience"
        }:

            years = 0.0

        score = career_score(years)

        if score is not None:

            scores.append(score)

        if years is None or years < 0:

            distribution["unspecified"] += 1

        elif kind == "entry":

            distribution["entry"] += 1

        elif kind == "any_experience":

            distribution["any_experience"] += 1

        elif 0 < years < 3:

            distribution["1_2_years"] += 1

        elif 3 <= years <= 5:

            distribution["3_5_years"] += 1

        elif years > 5:

            distribution["over_5_years"] += 1

        else:

            distribution["unspecified"] += 1

    score = median(scores) if scores else None

    career_score_map[job_id] = score

    missing = total - len(scores)

    missing_ratio = ratio(
        missing,
        total
    )

    career_profiles.append({

        "job_id": job_id,

        "job_name": job_name,

        "total_postings": total,

        "valid_career_count": len(scores),

        "missing_career_count": missing,

        "missing_ratio": rounded(
            missing_ratio
        ),

        "career_score": rounded(score),

        "missing_warning": int(

            missing_ratio is not None

            and missing_ratio >= 0.5
        ),

        "review_status": "pending"
    })

    graph_total = (

        total

        - distribution["over_5_years"]
    )

    for category in [

        "entry",
        "any_experience",
        "1_2_years",
        "3_5_years",
        "unspecified",
        "over_5_years"
    ]:

        count = distribution[category]

        graph_ratio = (

            None

            if category == "over_5_years"

            else ratio(count, graph_total)
        )

        career_distribution.append({

            "job_id": job_id,

            "job_name": job_name,

            "career_category": category,

            "count": count,

            "total_postings": total,

            "graph_denominator": graph_total,

            "graph_ratio": rounded(
                graph_ratio
            ),

            "included_in_graph": int(
                category != "over_5_years"
            )
        })


# ============================================================
# 15. 추천 알고리즘 6축 기준 데이터
# ============================================================

recommendation_profiles = []

for job_id, job_name in JOBS.items():

    recommendation_profiles.append({

        "job_id": job_id,

        "job_name": job_name,

        # 팀원 전문가 평가 결과 필요
        # 임의 점수 생성 금지

        "interest_score": None,

        "aptitude_score": None,

        "work_values_score": None,

        # 5개 직군 공통 그룹 기준 참고값
        # 실제 추천 시 사용자 보유 그룹과 재교집합

        "hard_skill_score": rounded(
            hard_score_map[job_id]
        ),

        "soft_skill_score": rounded(
            soft_score_map[job_id]
        ),

        "career_score": rounded(
            career_score_map[job_id]
        ),

        "common_group_count": len(
            common_groups
        ),

        "common_groups": "|".join(
            common_groups
        ),

        "expert_rating_required": 1,

        "recommendation_ready": 0,

        "profile_version": VERSION,

        "review_status": "pending"
    })


# ============================================================
# 16. 직군별 분석 대상 통계
# ============================================================

coverage_profiles = []

for job_id, job_name in JOBS.items():

    total = len(
        job_postings[job_id]
    )

    text_count = len(
        job_text_postings[job_id]
    )

    skill_count = len(
        job_skill_postings[job_id]
    )

    coverage_profiles.append({

        "job_id": job_id,

        "job_name": job_name,

        "total_postings": total,

        "competency_analysis_postings": text_count,

        "competency_unavailable_postings": (
            total - text_count
        ),

        "skill_analysis_postings": skill_count,

        "competency_coverage": rounded(
            ratio(text_count, total)
        ),

        "skill_coverage": rounded(
            ratio(skill_count, total)
        ),

        "competency_sample_warning": int(
            text_count < MIN_JOB_SAMPLES
        ),

        "skill_sample_warning": int(
            skill_count < MIN_JOB_SAMPLES
        )
    })


# ============================================================
# 17. 계산 결과 기본 확인
# ============================================================

assert len(competency_profiles) == 50

assert len(group_profiles) == 45

assert len(recommendation_profiles) == 5

assert len(career_profiles) == 5

for row in competency_profiles:

    value = row["demand_ratio"]

    if value is not None:

        assert 0 <= value <= 1

for row in skill_profiles:

    for field in ["F", "M", "R", "I"]:

        value = row[field]

        if value is not None:

            assert 0 <= value <= 1

    value = row["Req"]

    if value is not None:

        assert 2 <= value <= 4

for row in recommendation_profiles:

    for field in [

        "hard_skill_score",
        "soft_skill_score",
        "career_score"
    ]:

        value = row[field]

        if value is not None:

            assert 1 <= value <= 5


# ============================================================
# 18. CSV 저장
# ============================================================

print("\n[계산 결과 저장]")

write_csv(

    "job_competency_profiles.csv",

    competency_profiles
)

write_csv(

    "job_soft_skill_profiles.csv",

    soft_profiles
)

write_csv(

    "job_skill_profiles.csv",

    skill_profiles
)

write_csv(

    "job_skill_group_profiles.csv",

    group_profiles
)

write_csv(

    "job_career_profiles.csv",

    career_profiles
)

write_csv(

    "job_career_distribution.csv",

    career_distribution
)

write_csv(

    "job_recommendation_profiles.csv",

    recommendation_profiles
)

write_csv(

    "job_analysis_coverage.csv",

    coverage_profiles
)


# ============================================================
# 19. 계산 보고서
# ============================================================

eligible_skills = sum(

    row["eligible_for_scoring"]

    for row in skill_profiles
)

available_groups = sum(

    row["available"]

    for row in group_profiles
)

report = {

    "version": VERSION,

    "jobs": len(JOBS),

    "competency_profiles": len(
        competency_profiles
    ),

    "skill_profiles": len(
        skill_profiles
    ),

    "eligible_skill_profiles": eligible_skills,

    "group_profiles": len(
        group_profiles
    ),

    "available_group_profiles": available_groups,

    "common_groups": common_groups,

    "common_group_count": len(
        common_groups
    ),

    "minimum_skill_samples": MIN_SKILL_SAMPLES,

    "minimum_job_samples": MIN_JOB_SAMPLES,

    "importance_weights": {

        "F": 0.5,

        "M": 0.2,

        "R": 0.3
    },

    "expert_rating_required": True,

    "gemini_api_calls": 0,

    "database_modified": False,

    "review_status": "pending",

    "limitations": [

        "규칙 기반 분석 후보를 사용한 잠정 점수",

        "원문 없는 공고는 공통역량 분모에서 제외",

        "원문 보유 미검출 공고는 분모에 포함",

        "기술 언급 횟수 및 요구 강도 결측값 유지",

        "M 결측 시 기술 중요도 산출 제외",

        "R 결측 시 F:M 5:2 재가중",

        "기술 요구 수준 표본 5건 미만 제외",

        "기술 그룹 확장 분류는 잠정 기준",

        "하드스킬 점수는 사용자 그룹 교집합으로 재계산 필요",

        "흥미 적성 가치관은 전문가 평가 대기",

        "기존 경력 정규화 결과를 사용",

        "분석 JSON 및 최종 DB 테이블 동기화 필요"
    ]
}

report_path = (

    OUTPUT_DIR / "job_profile_report.json"
)

report_path.write_text(

    json.dumps(

        report,

        ensure_ascii=False,

        indent=2
    ),

    encoding="utf-8"
)


# ============================================================
# 20. 최종 결과 출력
# ============================================================

print("\n" + "=" * 70)
print("KnowBoth V2 직군별 기준 점수 산출 완료")
print("=" * 70)

print("\n[공통역량 기준 데이터]")

print("직군별 역량 프로필:", len(
    competency_profiles
))

print("\n[기술 기준 데이터]")

print("전체 기술 프로필:", len(
    skill_profiles
))

print("점수 계산 가능 기술:", eligible_skills)

print("기술 그룹 프로필:", len(
    group_profiles
))

print("계산 가능 그룹:", available_groups)

print("\n[5개 직군 공통 기술 그룹]")

print("공통 그룹 수:", len(common_groups))

for group in common_groups:

    print("-", group)

if len(common_groups) < 3:

    print("경고: 공통 기술 그룹 3개 미만")

print("\n[직군별 추천 기준 점수]")

for row in recommendation_profiles:

    print("-" * 50)

    print(row["job_id"], row["job_name"])

    print("흥미: 전문가 평가 대기")

    print("적성: 전문가 평가 대기")

    print("가치관: 전문가 평가 대기")

    print("하드스킬:", row["hard_skill_score"])

    print("소프트스킬:", row["soft_skill_score"])

    print("경력:", row["career_score"])

print("\n[직군별 경력 결측률]")

for row in career_profiles:

    missing_ratio = row["missing_ratio"]

    percentage = (

        round(missing_ratio * 100, 2)

        if missing_ratio is not None

        else None
    )

    print(

        row["job_id"],

        "유효:", row["valid_career_count"],

        "결측:", row["missing_career_count"],

        "결측률:", percentage
    )

print("\n[최종 상태]")

print("기본 계산 범위 검사 통과")

print("결과 저장 경로:", OUTPUT_DIR)

print("기존 분석 데이터 변경 없음")

print("DB 변경 없음")

print("Gemini API 사용 없음")

print("사람 검토 상태: pending")