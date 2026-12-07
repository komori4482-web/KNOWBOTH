import sqlite3
import re
import math
import json
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"

BACKUP_DIR = ROOT_DIR / "database" / "backups"
OUTPUT_DIR = ROOT_DIR / "data" / "processed" / "validation"

BACKUP_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

BACKUP_PATH = BACKUP_DIR / f"before_experience_{TIMESTAMP}.db"

REPORT_PATH = OUTPUT_DIR / f"experience_report_{TIMESTAMP}.json"

if not DB_PATH.is_file():
    raise FileNotFoundError(DB_PATH)


# ============================================================
# 2. 경력 점수 환산
# ============================================================

def experience_score(years):

    if years is None:
        return None

    years = float(years)

    if not math.isfinite(years) or years < 0:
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
# 3. 공통 함수
# ============================================================

def is_missing(value):

    return value is None or str(value).strip().lower() in {
        "", "none", "null", "nan", "n/a", "[]", "{}"
    }


def make_result(
    experience_type,
    minimum=None,
    maximum=None,
    evidence=None,
    method="none",
    status="valid",
    review=0
):

    return {
        "experience_type": experience_type,
        "required_years_min": minimum,
        "required_years_max": maximum,
        "evidence": evidence,
        "extraction_method": method,
        "validation_status": status,
        "review_required": review,
        "experience_score": None,
        "eligible_for_scoring": 0
    }


# ============================================================
# 4. 경력 등급 해석
# ============================================================

def parse_experience_level(value):

    if is_missing(value):
        return None

    original = str(value).strip()

    text = re.sub(r"\s+", "", original.lower())

    text = text.replace("～", "~")
    text = text.replace("–", "-")
    text = text.replace("—", "-")

    # 경력무관

    if text in {
        "경력무관",
        "경력제한없음",
        "경력상관없음"
    }:

        return make_result(
            "any_experience",
            evidence=original,
            method="experience_level"
        )

    # 신입 및 경력 모두 지원 가능

    if text in {
        "신입/경력",
        "신입·경력",
        "신입,경력",
        "신입및경력",
        "신입경력"
    }:

        return make_result(
            "entry_or_experienced",
            evidence=original,
            method="experience_level"
        )

    # 신입

    if text in {"신입", "신입사원", "0년"}:

        return make_result(
            "entry",
            0,
            0,
            original,
            "experience_level"
        )

    # 경력직이지만 연수 미기재

    if text in {"경력", "경력직"}:

        return make_result(
            "experienced_unspecified",
            evidence=original,
            method="experience_level"
        )

    # AI Job Market 영문 경력 등급

    english_ranges = {
        "entry(0-2yrs)": (0, 2),
        "mid(3-5yrs)": (3, 5),
        "senior(6-9yrs)": (6, 9),
        "lead(10+yrs)": (10, None)
    }

    if text in english_ranges:

        minimum, maximum = english_ranges[text]

        return make_result(
            "experience_range",
            minimum,
            maximum,
            original,
            "experience_level"
        )

    # 예: 3년 이상 ~ 10년 이하
    # 예: 5년 이상 12년 이하

    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)년이상"
        r"[~-]?"
        r"(\d+(?:\.\d+)?)년이하",
        text
    )

    if match:

        minimum = float(match.group(1))
        maximum = float(match.group(2))

        if minimum <= maximum:

            return make_result(
                "experience_range",
                minimum,
                maximum,
                original,
                "experience_level"
            )

    # 예: 3~5년차
    # 예: 4년 ~ 7년
    # 예: 6년 ~ 10년 이하

    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)(?:년)?"
        r"[~-]"
        r"(\d+(?:\.\d+)?)년(?:차|이하)?",
        text
    )

    if match:

        minimum = float(match.group(1))
        maximum = float(match.group(2))

        if minimum <= maximum:

            return make_result(
                "experience_range",
                minimum,
                maximum,
                original,
                "experience_level"
            )

    # 예: 3년 이상
    # 예: 3년 이상 -
    # 예: 2년 이상 경력

    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)년이상"
        r"(?:경력|[~-])?",
        text
    )

    if match:

        return make_result(
            "minimum_required",
            float(match.group(1)),
            None,
            original,
            "experience_level"
        )

    # 예: 5년~

    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)년[~-]",
        text
    )

    if match:

        return make_result(
            "minimum_required",
            float(match.group(1)),
            None,
            original,
            "experience_level"
        )

    # 예: 5년 이하

    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)년이하",
        text
    )

    if match:

        return make_result(
            "maximum_required",
            None,
            float(match.group(1)),
            original,
            "experience_level"
        )

    # 예: 5년
    # 최소 요구인지 정확한 연수인지 불명확

    match = re.fullmatch(
        r"(\d+(?:\.\d+)?)년(?:차)?",
        text
    )

    if match:

        return make_result(
            "ambiguous",
            evidence=original,
            method="experience_level",
            status="review_required",
            review=1
        )

    # 비정상적인 경력 표기
    # 예: 12년 이상 2

    return make_result(
        "ambiguous",
        evidence=original,
        method="experience_level",
        status="review_required",
        review=1
    )


# ============================================================
# 5. 원문 자격요건에서 경력 복원
# ============================================================

def extract_from_raw_text(raw_text):

    if is_missing(raw_text):
        return None

    text = str(raw_text)

    # 기업 소개, 복지, 우대사항 등의 연수를
    # 필수 경력으로 잘못 추출하지 않도록 제한

    section_pattern = (
        r"(?:자격\s*요건|지원\s*자격|필수\s*요건|"
        r"필수\s*자격|필수\s*사항)"
        r"\s*[:：]?\s*(.*?)"
        r"(?=우대\s*사항|우대\s*조건|우대\s*요건|"
        r"복지\s*및\s*혜택|근무\s*조건|"
        r"채용\s*절차|마감일|$)"
    )

    sections = re.findall(
        section_pattern,
        text,
        flags=re.DOTALL
    )

    candidates = []

    for section in sections:

        # 경력무관 / 신입 명시

        for pattern, kind in [
            (r"경력\s*무관", "any_experience"),
            (
                r"신입\s*[/·,]\s*경력",
                "entry_or_experienced"
            ),
            (
                r"신입\s*(?:가능|지원\s*가능)",
                "entry_or_experienced"
            )
        ]:

            for match in re.finditer(pattern, section):

                candidates.append((
                    kind,
                    None,
                    None,
                    match.group(0)
                ))

        # 예: 경력 3년 이상
        # 예: Python 백엔드 개발 3년 이상

        pattern = (
            r"(?:경력|실무|개발|업무|관련|분야|경험)"
            r"[^•\n;]{0,35}?"
            r"(\d+(?:\.\d+)?)\s*년\s*이상"
        )

        for match in re.finditer(pattern, section):

            candidates.append((
                "minimum_required",
                float(match.group(1)),
                None,
                match.group(0)
            ))

        # 예: 3년 이상 AI/ML 서비스 개발 경험

        pattern = (
            r"(\d+(?:\.\d+)?)\s*년\s*이상"
            r"[^•\n;]{0,70}?"
            r"(?:경력|실무|경험)"
        )

        for match in re.finditer(pattern, section):

            candidates.append((
                "minimum_required",
                float(match.group(1)),
                None,
                match.group(0)
            ))

    if not candidates:
        return None

    unique = {
        (kind, minimum, maximum)
        for kind, minimum, maximum, evidence in candidates
    }

    evidence = " | ".join(dict.fromkeys(
        item[3] for item in candidates
    ))

    # 여러 경력 조건이 발견되면 임의 선택하지 않음

    if len(unique) != 1:

        return make_result(
            "ambiguous",
            evidence=evidence,
            method="raw_text",
            status="review_required",
            review=1
        )

    kind, minimum, maximum = next(iter(unique))

    # 정규식으로 복원한 원문 결과는
    # 사람이 검토하기 전까지 확정하지 않음

    return make_result(
        kind,
        minimum,
        maximum,
        evidence,
        "raw_text",
        "review_required",
        1
    )


# ============================================================
# 6. 공고별 경력 데이터 정규화
# ============================================================

def normalize_posting(row):

    level = row["experience_level"]
    original_years = row["years_of_experience"]

    result = parse_experience_level(level)

    years = None

    if not is_missing(original_years):

        try:
            years = float(original_years)

            if not math.isfinite(years) or years < 0:
                raise ValueError("잘못된 경력 연수")

        except (ValueError, TypeError):

            return make_result(
                "invalid",
                evidence=str(original_years),
                method="original_years",
                status="invalid",
                review=1
            )

    # AI Job Market 경력 등급과 연수 비교

    if (
        row["source"] == "AI Job Market 2025-2026"
        and result is not None
        and years is not None
    ):

        minimum = result["required_years_min"]
        maximum = result["required_years_max"]

        mismatch = (
            (minimum is not None and years < minimum)
            or
            (maximum is not None and years > maximum)
        )

        if mismatch:

            return make_result(
                "conflicting",
                evidence=f"{level} / {years}년",
                method="original_comparison",
                status="conflict",
                review=1
            )

        if result["validation_status"] == "valid":

            result["extraction_method"] = (
                "original_comparison"
            )

            result["evidence"] = f"{level} / {years}년"

            # 원본 연수의 환산 점수
            # 채용공고 범위의 대표 점수와는 구분

            result["experience_score"] = (
                experience_score(years)
            )

            if years <= 5:
                result["eligible_for_scoring"] = 1

            return result

    # 기존 경력 등급이 없는 경우 원문 복원

    if result is None:

        result = extract_from_raw_text(
            row["raw_text"]
        )

    if result is None:

        return make_result(
            "unspecified",
            status="missing"
        )

    # 검토가 필요한 데이터는 점수 산출 제외

    if result["validation_status"] != "valid":
        return result

    minimum = result["required_years_min"]
    maximum = result["required_years_max"]

    # 신입 공고

    if result["experience_type"] == "entry":

        result["experience_score"] = 1.0
        result["eligible_for_scoring"] = 1

    # 최소 요구 경력만 명시된 공고
    # 최소 요구 조건의 환산 점수로 저장

    elif (
        result["experience_type"] == "minimum_required"
        and minimum is not None
    ):

        result["experience_score"] = (
            experience_score(minimum)
        )

        if minimum <= 5:
            result["eligible_for_scoring"] = 1

    # 범위형 공고는 양 끝의 환산 점수가
    # 동일할 때만 점수 확정

    elif minimum is not None and maximum is not None:

        low_score = experience_score(minimum)
        high_score = experience_score(maximum)

        if low_score == high_score:

            result["experience_score"] = low_score

            if maximum <= 5:
                result["eligible_for_scoring"] = 1

    return result


# ============================================================
# 7. DB 연결 및 백업
# ============================================================

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

conn.execute("PRAGMA foreign_keys = ON")

with sqlite3.connect(BACKUP_PATH) as backup_conn:
    conn.backup(backup_conn)

print("=" * 70)
print("KnowBoth V2 경력 데이터 정규화")
print("=" * 70)

print("DB 백업:", BACKUP_PATH)

postings = conn.execute("""
    SELECT
        posting_id,
        source,
        experience_level,
        years_of_experience,
        raw_text
    FROM job_postings
    ORDER BY posting_id
""").fetchall()

total_before = len(postings)

statistics = Counter()
source_statistics = defaultdict(Counter)

review_samples = []
restored_samples = []


# ============================================================
# 8. 경력 정규화 테이블 생성 및 저장
# ============================================================

try:

    conn.execute("BEGIN IMMEDIATE")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS posting_experience (

            posting_id TEXT PRIMARY KEY NOT NULL,

            experience_type TEXT NOT NULL,

            required_years_min REAL
                CHECK (required_years_min >= 0),

            required_years_max REAL
                CHECK (required_years_max >= 0),

            experience_score REAL
                CHECK (experience_score BETWEEN 1 AND 5),

            original_experience_level TEXT,

            original_years REAL,

            evidence TEXT,

            extraction_method TEXT NOT NULL,

            validation_status TEXT NOT NULL,

            review_required INTEGER NOT NULL
                CHECK (review_required IN (0, 1)),

            eligible_for_scoring INTEGER NOT NULL
                CHECK (eligible_for_scoring IN (0, 1)),

            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

            CHECK (
                required_years_min IS NULL
                OR required_years_max IS NULL
                OR required_years_min <= required_years_max
            ),

            FOREIGN KEY (posting_id)
                REFERENCES job_postings(posting_id)
                ON DELETE CASCADE
        )
    """)

    for row in postings:

        result = normalize_posting(row)

        source = row["source"]
        status = result["validation_status"]
        kind = result["experience_type"]

        conn.execute("""
            INSERT INTO posting_experience (
                posting_id,
                experience_type,
                required_years_min,
                required_years_max,
                experience_score,
                original_experience_level,
                original_years,
                evidence,
                extraction_method,
                validation_status,
                review_required,
                eligible_for_scoring
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(posting_id) DO NOTHING

        """, (
            row["posting_id"],
            kind,
            result["required_years_min"],
            result["required_years_max"],
            result["experience_score"],
            row["experience_level"],
            row["years_of_experience"],
            result["evidence"],
            result["extraction_method"],
            status,
            result["review_required"],
            result["eligible_for_scoring"]
        ))

    # 실제 저장된 결과 기준으로 집계

    saved_rows = conn.execute("""
        SELECT
            e.*,
            p.source
        FROM posting_experience e
        JOIN job_postings p
            ON e.posting_id = p.posting_id
    """).fetchall()

    for row in saved_rows:

        source = row["source"]
        status = row["validation_status"]
        kind = row["experience_type"]

        statistics["total"] += 1
        statistics[f"status_{status}"] += 1
        statistics[f"type_{kind}"] += 1

        source_statistics[source]["total"] += 1
        source_statistics[source][status] += 1

        if row["eligible_for_scoring"]:

            statistics["eligible_for_scoring"] += 1

            source_statistics[source][
                "eligible_for_scoring"
            ] += 1

        if row["review_required"]:

            statistics["review_required"] += 1

            if len(review_samples) < 30:
                review_samples.append(dict(row))

        if row["extraction_method"] == "raw_text":

            statistics["raw_text_candidates"] += 1

            if len(restored_samples) < 30:
                restored_samples.append(dict(row))

        if (
            row["required_years_min"] is not None
            and row["required_years_min"] > 5
        ):

            statistics["minimum_over_5_years"] += 1

        if (
            row["required_years_max"] is not None
            and row["required_years_max"] > 5
        ):

            statistics["maximum_over_5_years"] += 1

    # ========================================================
    # 9. 최종 검증
    # ========================================================

    total_after = conn.execute("""
        SELECT COUNT(*)
        FROM job_postings
    """).fetchone()[0]

    experience_count = conn.execute("""
        SELECT COUNT(*)
        FROM posting_experience
    """).fetchone()[0]

    invalid_scoring = conn.execute("""
        SELECT COUNT(*)
        FROM posting_experience
        WHERE eligible_for_scoring = 1
        AND (
            experience_score IS NULL
            OR validation_status != 'valid'
            OR review_required = 1
        )
    """).fetchone()[0]

    conflict_scoring = conn.execute("""
        SELECT COUNT(*)
        FROM posting_experience
        WHERE validation_status = 'conflict'
        AND (
            eligible_for_scoring = 1
            OR experience_score IS NOT NULL
        )
    """).fetchone()[0]

    missing_scoring = conn.execute("""
        SELECT COUNT(*)
        FROM posting_experience
        WHERE experience_type IN (
            'any_experience',
            'entry_or_experienced',
            'unspecified'
        )
        AND experience_score IS NOT NULL
    """).fetchone()[0]

    integrity = [
        row[0]
        for row in conn.execute(
            "PRAGMA integrity_check"
        )
    ]

    foreign_key_errors = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if total_before != total_after:
        raise RuntimeError("원본 공고 수 변경")

    if experience_count != total_before:
        raise RuntimeError("경력 데이터 수 불일치")

    if invalid_scoring:
        raise RuntimeError("점수 산출 조건 오류")

    if conflict_scoring:
        raise RuntimeError("불일치 공고 점수 산출 오류")

    if missing_scoring:
        raise RuntimeError("경력무관 또는 결측 점수 오류")

    if integrity != ["ok"] or foreign_key_errors:
        raise RuntimeError("DB 무결성 검사 실패")

    conn.commit()

except Exception:

    conn.rollback()

    print("오류 발생: DB 변경 롤백")

    raise

finally:

    conn.close()


# ============================================================
# 10. 결과 보고서 저장
# ============================================================

report = {
    "created_at": datetime.now().isoformat(),
    "total_postings_before": total_before,
    "total_postings_after": total_after,
    "experience_count": experience_count,
    "statistics": dict(statistics),
    "source_statistics": {
        source: dict(counts)
        for source, counts in source_statistics.items()
    },
    "review_samples": review_samples,
    "raw_text_candidates": restored_samples,
    "invalid_scoring": invalid_scoring,
    "conflict_scoring": conflict_scoring,
    "missing_scoring": missing_scoring,
    "integrity": integrity,
    "foreign_key_error_count": len(foreign_key_errors),
    "backup_path": str(BACKUP_PATH),
    "original_postings_modified": False,
    "posting_deleted": False,
    "gemini_api_called": False
}

with open(REPORT_PATH, "w", encoding="utf-8") as file:

    json.dump(
        report,
        file,
        ensure_ascii=False,
        indent=2
    )


# ============================================================
# 11. 결과 출력
# ============================================================

print("\n" + "=" * 70)
print("출처별 경력 처리 결과")
print("=" * 70)

for source, counts in source_statistics.items():

    print(f"\n[{source}]")

    for key, value in counts.items():
        print(f"{key}: {value}건")


print("\n" + "=" * 70)
print("경력 유형별 처리 결과")
print("=" * 70)

for key, value in statistics.items():

    print(f"{key}: {value}건")


print("\n" + "=" * 70)
print("원문 경력 복원 후보")
print("=" * 70)

for row in restored_samples[:10]:

    print("\n공고 ID:", row["posting_id"])
    print("경력 유형:", row["experience_type"])
    print("최소 경력:", row["required_years_min"])
    print("최대 경력:", row["required_years_max"])
    print("근거:", row["evidence"])
    print("검토 필요:", row["review_required"])


print("\n" + "=" * 70)
print("최종 검증 결과")
print("=" * 70)

print("기존 공고 수:", total_before)
print("처리 후 공고 수:", total_after)
print("경력 정규화 데이터:", experience_count)

print(
    "경력 불일치:",
    statistics["status_conflict"]
)

print(
    "경력 미기재:",
    statistics["status_missing"]
)

print(
    "경력 점수 분석 가능:",
    statistics["eligible_for_scoring"]
)

print(
    "원문 복원 후보:",
    statistics["raw_text_candidates"]
)

print(
    "사람 검토 필요:",
    statistics["review_required"]
)

print("잘못된 점수 산출:", invalid_scoring)
print("불일치 공고 점수 오류:", conflict_scoring)
print("경력무관 및 결측 점수 오류:", missing_scoring)

print("DB 무결성:", integrity)
print("외래키 오류:", len(foreign_key_errors))

print("\n저장 테이블: posting_experience")
print("백업 파일:", BACKUP_PATH)
print("결과 보고서:", REPORT_PATH)

print("\n경력 데이터 정규화 완료")
print("기존 채용공고 변경 없음")
print("채용공고 삭제 없음")
print("Gemini API 사용 없음")