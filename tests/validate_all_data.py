import sqlite3
import csv
import json
import re
import hashlib

from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime


# ============================================================
# 1. 기본 설정
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "database" / "knowboth_v2.db"

OUTPUT_DIR = (
    BASE_DIR / "data" / "processed" / "validation"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

EXPECTED_COUNT = 2385

VALID_JOB_IDS = {
    "JOB-01",
    "JOB-02",
    "JOB-03",
    "JOB-04",
    "JOB-05"
}

issues = []
statistics = Counter()
source_statistics = defaultdict(Counter)
hash_groups = defaultdict(list)

valid_multi_job_count = 0


# ============================================================
# 2. DB 읽기 전용 연결
# ============================================================

conn = sqlite3.connect(
    DB_PATH.as_uri() + "?mode=ro",
    uri=True
)

conn.row_factory = sqlite3.Row


# ============================================================
# 3. 공통 함수
# ============================================================

def is_missing(value):

    if value is None:
        return True

    return str(value).strip().lower() in {
        "", "none", "null", "nan", "[]", "{}", "n/a"
    }


def add_issue(row, issue_type, detail, severity="WARNING"):

    issues.append({
        "posting_id": row.get("posting_id"),
        "title": row.get("title"),
        "source": row.get("source"),
        "job_id": row.get("job_id"),
        "issue_type": issue_type,
        "severity": severity,
        "detail": detail
    })

    statistics[issue_type] += 1


def parse_skills(value):

    if is_missing(value):
        return []

    if isinstance(value, list):
        return value

    text = str(value).strip()

    try:
        parsed = json.loads(text)

        if isinstance(parsed, list):
            return [
                str(skill).strip()
                for skill in parsed
                if not is_missing(skill)
            ]

    except (ValueError, TypeError):
        pass

    return [
        skill.strip()
        for skill in re.split(r"[|,;\n]+", text)
        if not is_missing(skill)
    ]


def normalize_skill(skill):

    return re.sub(
        r"\s+",
        " ",
        str(skill).strip()
    ).casefold()


def parse_experience_range(level):

    if is_missing(level):
        return None

    text = str(level).lower()

    match = re.search(
        r"(\d+)\s*[-~–—]\s*(\d+)",
        text
    )

    if match:
        return (
            float(match.group(1)),
            float(match.group(2))
        )

    match = re.search(
        r"(\d+)\s*(?:년\s*이상|\+)",
        text
    )

    if match:
        return float(match.group(1)), float("inf")

    match = re.search(
        r"(\d+)\s*년\s*이하",
        text
    )

    if match:
        return 0, float(match.group(1))

    return None


# ============================================================
# 4. 전체 데이터 불러오기
# ============================================================

postings = [
    dict(row)
    for row in conn.execute("""
        SELECT *
        FROM job_postings
        ORDER BY posting_id
    """)
]

job_links = defaultdict(set)
primary_links = defaultdict(set)

for row in conn.execute("""
    SELECT posting_id, job_id, is_primary
    FROM posting_job_matrix
"""):

    job_links[row["posting_id"]].add(
        row["job_id"]
    )

    if row["is_primary"] == 1:

        primary_links[row["posting_id"]].add(
            row["job_id"]
        )


total = len(postings)

print("=" * 70)
print("KnowBoth V2 통합 데이터 검증")
print("=" * 70)

print("전체 DB 공고:", total)
print("팀 확정 기준:", EXPECTED_COUNT)
print("데이터 개수 차이:", total - EXPECTED_COUNT)


# ============================================================
# 5. 전체 공고 검증
# ============================================================

for row in postings:

    posting_id = row["posting_id"]
    source = row.get("source") or "UNKNOWN"

    source_statistics[source]["total"] += 1

    # --------------------------------------------------------
    # 5-1. 주요 컬럼 결측치 검사
    # --------------------------------------------------------

    required_columns = [
        "title",
        "required_skills",
        "experience_level",
        "years_of_experience",
        "education_required"
    ]

    for col in required_columns:

        if is_missing(row.get(col)):

            add_issue(
                row,
                "MISSING_" + col.upper(),
                f"{col} 값 없음",
                "INFO"
            )

    # --------------------------------------------------------
    # 5-2. 기술 중복 및 표기 검사
    # --------------------------------------------------------

    skills = parse_skills(
        row.get("required_skills")
    )

    normalized_skills = [
        normalize_skill(skill)
        for skill in skills
    ]

    skill_counts = Counter(normalized_skills)

    duplicated = [
        skill
        for skill, count in skill_counts.items()
        if count > 1
    ]

    if duplicated:

        add_issue(
            row,
            "DUPLICATE_SKILLS",
            ", ".join(duplicated)
        )

    variants = defaultdict(set)

    for skill in skills:

        variants[normalize_skill(skill)].add(skill)

    for normalized, names in variants.items():

        if len(names) > 1:

            add_issue(
                row,
                "SKILL_FORMAT_VARIATION",
                " / ".join(sorted(names))
            )

    source_statistics[source]["skill_count"] += len(
        set(normalized_skills)
    )

    # --------------------------------------------------------
    # 5-3. 경력 정보 검사
    # --------------------------------------------------------

    experience_level = row.get("experience_level")
    years = row.get("years_of_experience")

    if not is_missing(years):

        try:

            years = float(years)

            if years < 0:

                add_issue(
                    row,
                    "INVALID_EXPERIENCE_YEARS",
                    f"경력 연수: {years}",
                    "ERROR"
                )

            exp_range = parse_experience_range(
                experience_level
            )

            if exp_range is not None:

                min_years, max_years = exp_range

                if not min_years <= years <= max_years:

                    add_issue(
                        row,
                        "EXPERIENCE_MISMATCH",
                        f"{experience_level} / {years}년"
                    )

        except (ValueError, TypeError):

            add_issue(
                row,
                "INVALID_EXPERIENCE_FORMAT",
                str(years)
            )

    # --------------------------------------------------------
    # 5-4. 직무 분류 및 연결 검사
    # --------------------------------------------------------

    job_id = row.get("job_id")

    linked_jobs = job_links.get(
        posting_id, set()
    )

    primary_jobs = primary_links.get(
        posting_id, set()
    )

    invalid_links = linked_jobs - VALID_JOB_IDS

    # 직무 연결 정보가 없는 경우

    if not linked_jobs:

        add_issue(
            row,
            "MISSING_JOB_LINK",
            "직무 연결 테이블에 데이터 없음",
            "ERROR"
        )

    # 유효하지 않은 직무 연결

    if invalid_links:

        add_issue(
            row,
            "INVALID_JOB_LINK",
            str(sorted(map(str, invalid_links))),
            "ERROR"
        )

    # 복수 직무 공고 집계

    if len(linked_jobs) > 1:

        source_statistics[source]["multi_job"] += 1

    # 대표 직무가 NULL인 경우

    if job_id is None:

        # 정상 복수 직무 공고
        # 기존 import_data.py 설계에 따라
        # 대표 직무를 임의로 지정하지 않음

        if (
            len(linked_jobs) > 1
            and not invalid_links
            and not primary_jobs
        ):

            valid_multi_job_count += 1

            source_statistics[source][
                "valid_multi_job_without_primary"
            ] += 1

        # 단일 직무인데 대표 직무가 없는 경우

        elif len(linked_jobs) == 1:

            add_issue(
                row,
                "MISSING_PRIMARY_JOB",
                "단일 직무 공고의 대표 직무 누락",
                "ERROR"
            )

        # 대표 직무는 NULL이지만
        # 연결 테이블에 대표 직무가 지정된 경우

        elif primary_jobs:

            add_issue(
                row,
                "PRIMARY_JOB_INCONSISTENCY",
                f"대표 직무 NULL / 대표 연결: {primary_jobs}",
                "ERROR"
            )

    # 대표 직무가 존재하는 경우

    else:

        if job_id not in VALID_JOB_IDS:

            add_issue(
                row,
                "INVALID_JOB_ID",
                str(job_id),
                "ERROR"
            )

        elif linked_jobs and job_id not in linked_jobs:

            add_issue(
                row,
                "JOB_LINK_MISMATCH",
                f"대표 직무: {job_id}, 연결 직무: {linked_jobs}"
            )

        if primary_jobs and job_id not in primary_jobs:

            add_issue(
                row,
                "PRIMARY_JOB_INCONSISTENCY",
                f"대표 직무: {job_id}, 대표 연결: {primary_jobs}",
                "ERROR"
            )

    # 대표 직무가 여러 개 지정된 경우

    if len(primary_jobs) > 1:

        add_issue(
            row,
            "MULTIPLE_PRIMARY_JOBS",
            f"대표 직무가 여러 개 지정됨: {primary_jobs}",
            "ERROR"
        )

    # --------------------------------------------------------
    # 5-5. 원문 및 전처리 데이터 검사
    # --------------------------------------------------------

    raw_text = row.get("raw_text")
    clean_text = row.get("clean_text")
    description = row.get("job_description")

    if not is_missing(raw_text):

        source_statistics[source]["has_raw_text"] += 1

        actual_hash = hashlib.sha256(
            raw_text.strip().encode("utf-8")
        ).hexdigest()

        hash_groups[actual_hash].append(row)

        if row.get("content_hash") != actual_hash:

            add_issue(
                row,
                "CONTENT_HASH_MISMATCH",
                "저장된 해시와 실제 원문 해시 불일치",
                "ERROR"
            )

    else:

        source_statistics[source]["missing_raw_text"] += 1

        if skills:

            source_statistics[source][
                "structured_data_available"
            ] += 1

        else:

            add_issue(
                row,
                "NO_TEXT_OR_SKILLS",
                "원문 및 기술 데이터 없음"
            )

        if (
            is_missing(clean_text)
            and is_missing(description)
        ):

            add_issue(
                row,
                "NO_TASK_EVIDENCE",
                "업무 설명 부족으로 직무행동 추출 제한",
                "INFO"
            )

    # --------------------------------------------------------
    # 5-6. 테스트 데이터 의심 여부
    # --------------------------------------------------------

    test_pattern = (
        r"(?i)(?:^|[^a-z0-9])"
        r"(test|dummy|synthetic|mock|sample)"
        r"(?:$|[^a-z0-9])"
    )

    test_fields = " ".join([
        str(posting_id),
        str(source),
        str(row.get("company") or "")
    ])

    if re.search(test_pattern, test_fields):

        add_issue(
            row,
            "POSSIBLE_TEST_DATA",
            "테스트 데이터 의심 표기 발견"
        )


# ============================================================
# 6. 원문 중복 검사
# ============================================================

duplicate_groups = 0
duplicate_contents = 0

for content_hash, group in hash_groups.items():

    if len(group) <= 1:
        continue

    duplicate_groups += 1
    duplicate_contents += len(group) - 1

    ids = [
        row["posting_id"]
        for row in group
    ]

    for row in group:

        add_issue(
            row,
            "DUPLICATE_CONTENT",
            "동일 원문 공고: " + ", ".join(ids),
            "INFO"
        )


# ============================================================
# 7. DB 무결성 검사
# ============================================================

integrity_result = [
    row[0]
    for row in conn.execute(
        "PRAGMA integrity_check"
    )
]

foreign_key_errors = [
    dict(row)
    for row in conn.execute(
        "PRAGMA foreign_key_check"
    )
]

conn.close()


# ============================================================
# 8. 검사 결과 저장
# ============================================================

issues_path = OUTPUT_DIR / "validation_issues.csv"

fieldnames = [
    "posting_id",
    "title",
    "source",
    "job_id",
    "issue_type",
    "severity",
    "detail"
]

with open(
    issues_path,
    "w",
    encoding="utf-8-sig",
    newline=""
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=fieldnames
    )

    writer.writeheader()
    writer.writerows(issues)


affected_postings = len({
    issue["posting_id"]
    for issue in issues
})

error_postings = len({
    issue["posting_id"]
    for issue in issues
    if issue["severity"] == "ERROR"
})

warning_postings = len({
    issue["posting_id"]
    for issue in issues
    if issue["severity"] == "WARNING"
})

info_postings = len({
    issue["posting_id"]
    for issue in issues
    if issue["severity"] == "INFO"
})

severity_statistics = Counter(
    issue["severity"]
    for issue in issues
)


summary = {
    "checked_at": datetime.now().isoformat(),
    "total_postings": total,
    "expected_postings": EXPECTED_COUNT,
    "count_difference": total - EXPECTED_COUNT,
    "total_issue_records": len(issues),
    "affected_postings": affected_postings,
    "error_postings": error_postings,
    "warning_postings": warning_postings,
    "info_postings": info_postings,
    "valid_multi_job_without_primary": valid_multi_job_count,
    "duplicate_content_groups": duplicate_groups,
    "duplicate_contents": duplicate_contents,
    "unique_raw_contents": len(hash_groups),
    "severity_statistics": dict(severity_statistics),
    "source_statistics": {
        source: dict(counts)
        for source, counts in source_statistics.items()
    },
    "issue_statistics": dict(statistics),
    "integrity_check": integrity_result,
    "foreign_key_error_count": len(foreign_key_errors),
    "foreign_key_errors": foreign_key_errors,
    "database_modified": False,
    "gemini_api_called": False
}

summary_path = OUTPUT_DIR / "validation_summary.json"

with open(
    summary_path,
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        summary,
        file,
        ensure_ascii=False,
        indent=2
    )


# ============================================================
# 9. 최종 검사 결과 출력
# ============================================================

print("\n" + "=" * 70)
print("출처별 검사 결과")
print("=" * 70)

for source, counts in source_statistics.items():

    print(f"\n[{source}]")

    for key, value in counts.items():

        print(f"{key}: {value}")


print("\n" + "=" * 70)
print("문제 유형별 검사 결과")
print("=" * 70)

for issue_type, count in statistics.most_common():

    print(f"{issue_type}: {count}건")


print("\n" + "=" * 70)
print("직무 연결 검증 결과")
print("=" * 70)

print("정상 복수 직무 공고:", valid_multi_job_count)
print("잘못된 대표 직무:", statistics["INVALID_JOB_ID"])
print("대표 직무 누락:", statistics["MISSING_PRIMARY_JOB"])
print("직무 연결 누락:", statistics["MISSING_JOB_LINK"])
print("잘못된 직무 연결:", statistics["INVALID_JOB_LINK"])
print("직무 연결 불일치:", statistics["JOB_LINK_MISMATCH"])
print(
    "대표 직무 설정 불일치:",
    statistics["PRIMARY_JOB_INCONSISTENCY"]
)
print(
    "복수 대표 직무 오류:",
    statistics["MULTIPLE_PRIMARY_JOBS"]
)


print("\n" + "=" * 70)
print("최종 검증 결과")
print("=" * 70)

print("전체 검사 공고:", total)
print("문제 및 참고사항 기록:", len(issues))
print("관련 고유 공고:", affected_postings)
print("오류 공고:", error_postings)
print("경고 공고:", warning_postings)
print("참고사항 공고:", info_postings)

print("\n[기술 데이터]")

print(
    "기술 결측:",
    statistics["MISSING_REQUIRED_SKILLS"]
)

print(
    "기술 중복:",
    statistics["DUPLICATE_SKILLS"]
)

print("\n[경력 데이터]")

print(
    "경력 불일치:",
    statistics["EXPERIENCE_MISMATCH"]
)

print("\n[원문 데이터]")

print("고유 원문:", len(hash_groups))
print("중복 원문:", duplicate_contents)

print("\n[DB 상태]")

print("DB 무결성:", integrity_result)
print("외래키 오류:", len(foreign_key_errors))

print("\n결과 파일:")
print(issues_path)
print(summary_path)

print("\n검증 완료")
print("DB 변경 없음")
print("데이터 삭제 없음")
print("Gemini API 사용 없음")