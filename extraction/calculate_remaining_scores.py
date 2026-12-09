
import sqlite3
import json
import re
from pathlib import Path
from statistics import mean
from collections import defaultdict

# ============================================================
# KnowBoth V2
# 흥미 / 적성 / 가치관 기준 점수 재산정
#
# Version: 2.0.0
# DB 읽기 전용
# Gemini API 사용 없음
# 검토 상태: PENDING
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "database" / "knowboth_v2.db"

AXIS_WEIGHT = 1 / 6
SUB_WEIGHT = 1 / 3
REVIEW_STATUS = "PENDING"

# 자체 설계한 최소 표본 검토 기준
MIN_EVIDENCE_COUNT = 30

JOBS = {
    "JOB-01": "머신러닝 엔지니어",
    "JOB-02": "딥러닝 엔지니어",
    "JOB-03": "데이터 사이언티스트",
    "JOB-04": "데이터 엔지니어",
    "JOB-05": "LLM 엔지니어",
}

# ============================================================
# 1. 직무행동 - 흥미 매핑
# ============================================================

INTEREST_MAPPING = {
    "I": [
        "기술 연구",
        "데이터 분석",
        "실험 및 검증",
        "모델 성능 개선",
        "문제 원인 분석 및 해결",
    ],
    "R": [
        "모델 개발",
        "모델 학습",
        "모델 성능 개선",
        "AI 에이전트 개발",
        "RAG 시스템 개발",
        "신규 솔루션 설계",
        "데이터 파이프라인 구축",
        "서비스 배포 및 운영",
    ],
    "C": [
        "데이터 파이프라인 구축",
        "서비스 배포 및 운영",
        "기술 문서화",
    ],
}

# ============================================================
# 2. 공통역량 - 적성 매핑
# ============================================================

APTITUDE_MAPPING = {
    "MATH": [
        "수학적 사고",
        "분석적 사고",
    ],
    "LOGIC": [
        "논리적 사고",
        "문제 해결",
    ],
    "APPLICATION": [
        "창의성",
    ],
}

# ============================================================
# 3. 기업문화 - 가치관 매핑
# ============================================================

VALUE_KEYWORDS = {
    "GROWTH": [
        "교육비지원",
        "직무교육",
        "직무능력향상교육",
        "자기계발",
        "자기개발",
        "도서구입",
        "도서지원",
        "도서비",
        "도서비지원",
        "업무관련도서지원",
        "학습지원",
        "교육지원",
        "멘토링",
        "세미나",
        "컨퍼런스",
        "자격증지원",
        "연수지원",
    ],
    "ACHIEVEMENT": [
        "성과급",
        "인센티브",
        "성과보상",
        "성과에따른보상",
        "스톡옵션",
        "우수사원포상",
        "성과포상",
        "승진기회",
        "승진제도",
        "장기근속포상",
        "전문성인정",
    ],
    "STABILITY": [
        "정규직",
        "수평적조직문화",
        "협업문화",
        "팀워크",
        "체계적인업무",
        "명확한업무분장",
        "체계적인프로세스",
        "자유롭고평등한근무분위기",
        "협력적인조직문화",
    ],
}

# ============================================================
# 4. 공통 함수
# ============================================================

def connect_db():

    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)

    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True,
        timeout=30,
    )

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")

    return conn


def normalize(text):

    return re.sub(
        r"\s+",
        "",
        str(text or "").lower()
    )


def parse_keywords(value):

    if not value:
        return []

    try:
        result = json.loads(value)

        if isinstance(result, list):
            return [
                str(item)
                for item in result
                if item
            ]

        if isinstance(result, str):
            return [result]

    except (ValueError, TypeError):
        pass

    return [str(value)]


def ratio_to_score(ratio):

    if ratio is None:
        return None

    if not 0 <= ratio <= 1:
        raise ValueError(
            f"잘못된 비율: {ratio}"
        )

    return round(1 + 4 * ratio, 6)


def dimension_mean(scores):

    # 결측 대체 및 가중치 재정규화 금지
    if not scores or any(
        score is None for score in scores
    ):
        return None

    return round(mean(scores), 6)


def show_score(value):

    if value is None:
        return "NULL"

    return f"{value:.4f}"


def table_columns(conn, table):

    return {
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({table})"
        )
    }


def require_columns(conn, table, columns):

    missing = set(columns) - table_columns(
        conn, table
    )

    if missing:
        raise RuntimeError(
            f"{table} 컬럼 누락: {sorted(missing)}"
        )


# ============================================================
# 5. 직군별 공고 및 직무행동 조회
# ============================================================

def load_task_data(conn):

    require_columns(
        conn,
        "candidate_postings",
        ["posting_id", "job_id"],
    )

    require_columns(
        conn,
        "candidate_job_tasks",
        ["posting_id", "task_name"],
    )

    rows = conn.execute("""
        SELECT DISTINCT
            p.job_id,
            t.posting_id,
            t.task_name
        FROM candidate_postings AS p
        JOIN candidate_job_tasks AS t
            ON p.posting_id = t.posting_id
        WHERE t.task_name IS NOT NULL
          AND TRIM(t.task_name) != ''
    """).fetchall()

    tasks = defaultdict(
        lambda: defaultdict(set)
    )

    for row in rows:

        job_id = row["job_id"]

        if job_id not in JOBS:
            continue

        tasks[job_id][
            row["posting_id"]
        ].add(
            normalize(row["task_name"])
        )

    return tasks


# ============================================================
# 6. 흥미 점수 계산
# ============================================================

def calculate_interest(tasks, job_id):

    postings = tasks.get(job_id, {})
    denominator = len(postings)

    result = {}

    for code, task_names in INTEREST_MAPPING.items():

        targets = {
            normalize(name)
            for name in task_names
        }

        matched = sum(
            bool(posting_tasks & targets)
            for posting_tasks in postings.values()
        )

        ratio = (
            matched / denominator
            if denominator else None
        )

        score = (
            ratio_to_score(ratio)
            if denominator >= MIN_EVIDENCE_COUNT
            else None
        )

        result[code] = {
            "score": score,
            "matched_postings": matched,
            "analyzed_postings": denominator,
            "ratio": ratio,
            "status": (
                "PENDING"
                if score is not None
                else "INSUFFICIENT_EVIDENCE"
            ),
        }

    return result


# ============================================================
# 7. 공통역량 요구 비율 조회
# ============================================================

def load_competency_data(conn):

    table = "candidate_job_competency_profiles"
    columns = table_columns(conn, table)

    require_columns(
        conn,
        table,
        ["job_id", "demand_ratio"],
    )

    if "competency_name" in columns:

        sql = """
            SELECT
                job_id,
                competency_name,
                demand_ratio
            FROM candidate_job_competency_profiles
        """

    elif "competency_id" in columns:

        # 역량 마스터 테이블 자동 확인
        master = None

        for name in [
            "competencies",
            "competency",
            "common_competencies",
        ]:

            available = table_columns(
                conn, name
            )

            if {
                "competency_id",
                "competency_name",
            }.issubset(available):

                master = name
                break

        if master is None:
            raise RuntimeError(
                "공통역량 마스터 테이블 확인 필요"
            )

        sql = f"""
            SELECT
                p.job_id,
                c.competency_name,
                p.demand_ratio
            FROM candidate_job_competency_profiles p
            JOIN {master} c
                ON p.competency_id = c.competency_id
        """

    else:
        raise RuntimeError(
            "공통역량 이름 컬럼 확인 필요"
        )

    result = defaultdict(dict)

    for row in conn.execute(sql):

        ratio = row["demand_ratio"]

        if ratio is not None:
            ratio = float(ratio)

            if not 0 <= ratio <= 1:
                raise ValueError(
                    f"역량 요구 비율 오류: {ratio}"
                )

        result[row["job_id"]][
            row["competency_name"]
        ] = ratio

    return result


# ============================================================
# 8. 적성 점수 계산
# ============================================================

def calculate_aptitude(competencies, job_id):

    job_data = competencies.get(job_id, {})
    result = {}

    for code, names in APTITUDE_MAPPING.items():

        ratios = {
            name: job_data.get(name)
            for name in names
        }

        values = list(ratios.values())

        if any(value is None for value in values):
            ratio = None
        else:
            ratio = mean(values)

        proxy_score = ratio_to_score(ratio)
        score = proxy_score

        status = "PENDING"

        if ratio is None:

            status = "INSUFFICIENT_EVIDENCE"

        elif code == "APPLICATION":

            # 창의성 추출률이 지나치게 낮아
            # 실제 창의·응용 요구 수준으로 확정하지 않음
            score = None
            status = "EXTRACTION_REVIEW_REQUIRED"

        result[code] = {
            "score": score,
            "proxy_score": proxy_score,
            "competency_ratios": ratios,
            "ratio": ratio,
            "status": status,
        }

    return result


# ============================================================
# 9. 기업문화 데이터 조회
# ============================================================

def load_culture_data(conn):

    require_columns(
        conn,
        "posting_source_records",
        [
            "posting_id",
            "job_id",
            "culture_keywords",
        ],
    )

    rows = conn.execute("""
        SELECT
            posting_id,
            job_id,
            culture_keywords
        FROM posting_source_records
    """).fetchall()

    cultures = defaultdict(
        lambda: defaultdict(set)
    )

    for row in rows:

        job_id = row["job_id"]

        if job_id not in JOBS:
            continue

        keywords = parse_keywords(
            row["culture_keywords"]
        )

        cultures[job_id][
            row["posting_id"]
        ].update(
            normalize(keyword)
            for keyword in keywords
            if normalize(keyword)
        )

    return cultures


# ============================================================
# 10. 가치관 키워드 검출
# ============================================================

def matches_value(keyword, target):

    if target == "정규직":

        # 전환형, 전환 가능 등을 정규직으로
        # 잘못 집계하지 않도록 정확히 비교
        return keyword == "정규직"

    return target in keyword


def calculate_work_values(cultures, job_id):

    postings = cultures.get(job_id, {})

    total_count = len(postings)

    observed = {
        posting_id: keywords
        for posting_id, keywords in postings.items()
        if keywords
    }

    observed_count = len(observed)

    result = {}

    for code, targets in VALUE_KEYWORDS.items():

        matched_count = 0
        matched_terms = defaultdict(int)

        for keywords in observed.values():

            hits = {
                target
                for target in targets
                if any(
                    matches_value(keyword, target)
                    for keyword in keywords
                )
            }

            if hits:
                matched_count += 1

            for hit in hits:
                matched_terms[hit] += 1

        ratio = (
            matched_count / observed_count
            if observed_count else None
        )

        proxy_score = ratio_to_score(ratio)

        result[code] = {
            # 문화정보 미기재는 실제 조건 부재를
            # 의미하지 않으므로 확정 점수는 보류
            "score": None,
            "proxy_score": proxy_score,
            "matched_postings": matched_count,
            "culture_postings": observed_count,
            "total_postings": total_count,
            "coverage": (
                observed_count / total_count
                if total_count else None
            ),
            "mention_ratio": ratio,
            "matched_keywords": dict(matched_terms),
            "status": "CULTURE_EVIDENCE_REVIEW_REQUIRED",
        }

    return result


# ============================================================
# 11. 결과 출력
# ============================================================

def print_details(name, data):

    print(f"\n[{name}]")

    for code, detail in data.items():

        print(f"\n{code}")
        print(
            json.dumps(
                detail,
                ensure_ascii=False,
                indent=2,
            )
        )


def calculate_all(conn):

    tasks = load_task_data(conn)
    competencies = load_competency_data(conn)
    cultures = load_culture_data(conn)

    results = []

    for job_id, job_name in JOBS.items():

        interest = calculate_interest(
            tasks, job_id
        )

        aptitude = calculate_aptitude(
            competencies, job_id
        )

        values = calculate_work_values(
            cultures, job_id
        )

        interest_score = dimension_mean([
            item["score"]
            for item in interest.values()
        ])

        aptitude_score = dimension_mean([
            item["score"]
            for item in aptitude.values()
        ])

        work_values_score = dimension_mean([
            item["score"]
            for item in values.values()
        ])

        aptitude_proxy = dimension_mean([
            item["proxy_score"]
            for item in aptitude.values()
        ])

        values_proxy = dimension_mean([
            item["proxy_score"]
            for item in values.values()
        ])

        print("\n" + "=" * 70)
        print(job_id, job_name)
        print("=" * 70)

        print_details("흥미", interest)
        print_details("적성", aptitude)
        print_details("가치관", values)

        results.append({
            "job_id": job_id,
            "job_name": job_name,
            "interest_score": interest_score,
            "aptitude_score": aptitude_score,
            "work_values_score": work_values_score,
            "aptitude_proxy": aptitude_proxy,
            "work_values_proxy": values_proxy,
            "review_status": REVIEW_STATUS,
        })

    return results


# ============================================================
# 12. 최종 요약
# ============================================================

def print_summary(results):

    print("\n" + "=" * 70)
    print("직군별 기준 점수 재산정 결과")
    print("=" * 70)

    for row in results:

        print(f"\n{row['job_id']} {row['job_name']}")

        print(
            "흥미 잠정 점수:",
            show_score(row["interest_score"])
        )

        print(
            "적성 기준 점수:",
            show_score(row["aptitude_score"])
        )

        print(
            "가치관 기준 점수:",
            show_score(row["work_values_score"])
        )

        print(
            "적성 검토용 환산값:",
            show_score(row["aptitude_proxy"])
        )

        print(
            "가치관 검토용 환산값:",
            show_score(row["work_values_proxy"])
        )

        print("검토 상태: PENDING")

    print("\n" + "=" * 70)
    print("직군별 점수 편차")
    print("=" * 70)

    for key in [
        "interest_score",
        "aptitude_proxy",
        "work_values_proxy",
    ]:

        scores = [
            row[key]
            for row in results
            if row[key] is not None
        ]

        if len(scores) < 2:

            print(key, ": 비교 불가")
            continue

        print(
            key,
            {
                "min": round(min(scores), 6),
                "max": round(max(scores), 6),
                "spread": round(
                    max(scores) - min(scores), 6
                ),
            }
        )


# ============================================================
# 13. 실행
# ============================================================

def main():

    print("=" * 70)
    print("KnowBoth V2 기준 점수 재산정")
    print("Version: 2.0.0")
    print("=" * 70)

    print("DB:", DB_PATH)
    print("전체 축 가중치:", AXIS_WEIGHT)
    print("하위 영역 가중치:", SUB_WEIGHT)

    conn = connect_db()

    try:

        results = calculate_all(conn)
        print_summary(results)

    finally:

        conn.close()

    print("\n" + "=" * 70)
    print("기준 점수 재산정 및 근거 집계 완료")
    print("평정 상태: PENDING")
    print("DB 변경 없음")
    print("기존 3축 점수 변경 없음")
    print("Gemini API 사용 없음")
    print("=" * 70)


if __name__ == "__main__":
    main()
