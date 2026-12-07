import sqlite3
import pandas as pd
import json
import hashlib
from pathlib import Path
from datetime import datetime

# ==========================================
# 1. 프로젝트 경로 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"
RAW_DIR = ROOT_DIR / "data" / "raw"
BACKUP_DIR = ROOT_DIR / "backup"

BACKUP_DIR.mkdir(exist_ok=True)

if not DB_PATH.is_file():
    raise FileNotFoundError(DB_PATH)

# ==========================================
# 2. 직군 매핑
# ==========================================

JOB_MAPPING = {
    "ML 엔지니어": "JOB-01",
    "머신러닝 엔지니어": "JOB-01",
    "딥러닝 엔지니어": "JOB-02",
    "데이터 사이언티스트": "JOB-03",
    "데이터 엔지니어": "JOB-04",
    "LLM 엔지니어": "JOB-05"
}

FILES = [
    "knowboth_classified_jobs.csv",
    "saramin_cleaning.csv",
    "wanted_cleaning.csv"
]

KEYWORD_FILE = "직무별_하드스킬_소프트스킬_전체키워드.csv"

# ==========================================
# 3. 공통 함수
# ==========================================

def read_csv(filename):

    path = RAW_DIR / filename

    for encoding in ["utf-8-sig", "cp949", "euc-kr"]:

        try:
            return pd.read_csv(
                path,
                encoding=encoding,
                dtype=str,
                keep_default_na=False
            )

        except UnicodeDecodeError:
            continue

    raise ValueError(f"파일 읽기 실패: {filename}")


def clean_value(value):

    if value is None or pd.isna(value):
        return None

    value = str(value).strip()

    if value == "":
        return None

    return value


def number_value(value):

    value = clean_value(value)

    if value is None:
        return None

    return float(value)


def get_hash(text):

    if not text:
        return None

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def get_job_id(row):

    job_id = clean_value(
        row.get("knowboth_job_id")
    )

    if job_id in JOB_MAPPING.values():
        return job_id

    job_name = clean_value(
        row.get("job_category")
    )

    if job_name not in JOB_MAPPING:
        raise ValueError(
            f"등록되지 않은 직군: {job_name}"
        )

    return JOB_MAPPING[job_name]


# ==========================================
# 4. 데이터베이스 연결 및 백업
# ==========================================

conn = sqlite3.connect(DB_PATH)

conn.execute("PRAGMA foreign_keys = ON")

backup_path = BACKUP_DIR / (
    "knowboth_v2_before_import_"
    + datetime.now().strftime("%Y%m%d_%H%M%S")
    + ".db"
)

with sqlite3.connect(backup_path) as backup_conn:
    conn.backup(backup_conn)

print(f"DB 백업 완료: {backup_path}")

# ==========================================
# 5. 채용공고 저장 함수
# ==========================================

def import_postings(filename):

    df = read_csv(filename)

    print(f"\n파일 처리 중: {filename}")

    for _, row in df.iterrows():

        source = clean_value(row.get("source"))

        source_job_id = (
            clean_value(row.get("original_job_id"))
            or clean_value(row.get("job_id"))
        )

        if not source or not source_job_id:
            raise ValueError("공고 식별자 누락")

        job_id = get_job_id(row)

        # 출처별 공고 ID 생성
        posting_id = f"{source}:{source_job_id}"

        # 원본 레코드 ID 생성
        source_record_id = (
            clean_value(row.get("record_id"))
            or source_job_id
        )

        record_id = f"{source}:{source_record_id}"

        title = (
            clean_value(row.get("title"))
            or clean_value(row.get("job_title"))
        )

        if not title:
            title = "[제목 미등록]"

            print(
                f"[경고] 공고 제목 누락: {posting_id}"
            )
        raw_text = clean_value(row.get("raw_text"))

        required_skills = (
            clean_value(row.get("required_skills"))
            or clean_value(row.get("final_techs"))
        )

        classification_status = (
            clean_value(row.get("classification_status"))
            or "imported"
        )

        classification_reason = clean_value(
            row.get("classification_reason")
        )

        # ----------------------------------
        # 채용공고 기본 정보 저장
        # ----------------------------------

        conn.execute("""
            INSERT INTO job_postings (
                posting_id,
                source_job_id,
                title,
                company,
                country,
                city,
                industry,
                job_description,
                experience_level,
                years_of_experience,
                education_required,
                required_skills,
                salary_min,
                salary_max,
                currency,
                salary_period,
                sub_field,
                source,
                raw_text,
                content_hash,
                processing_status
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(posting_id) DO NOTHING
        """, (
            posting_id,
            source_job_id,
            title,
            clean_value(row.get("company")),
            clean_value(row.get("country")),
            clean_value(row.get("city")),
            clean_value(row.get("industry")),
            raw_text,
            clean_value(row.get("experience_level")),
            number_value(row.get("years_of_experience")),
            clean_value(row.get("education_required")),
            required_skills,
            number_value(row.get("salary_min_usd")),
            number_value(row.get("salary_max_usd")),
            "USD" if clean_value(
                row.get("salary_min_usd")
            ) or clean_value(
                row.get("salary_max_usd")
            ) else None,
            None,
            clean_value(row.get("sub_field")),
            source,
            raw_text,
            get_hash(raw_text),
            "imported"
        ))

        # ----------------------------------
        # 공고와 직군 연결
        # ----------------------------------

        conn.execute("""
            INSERT INTO posting_job_matrix (
                posting_id,
                job_id,
                classification_status,
                classification_reason,
                classification_method
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(posting_id, job_id)
            DO NOTHING
        """, (
            posting_id,
            job_id,
            classification_status,
            classification_reason,
            "existing_classification"
        ))

        # ----------------------------------
        # 기존 CSV 전체 정보 보존
        # ----------------------------------

        original_data = row.to_dict()

        original_json = json.dumps(
            original_data,
            ensure_ascii=False,
            allow_nan=False
        )

        conn.execute("""
            INSERT INTO posting_source_records (
                record_id,
                posting_id,
                job_id,
                source,
                source_file,
                source_record_id,
                hard_skills,
                soft_skills,
                final_techs,
                preferences,
                culture_keywords,
                matched_tasks,
                matched_techs,
                original_data_json
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(record_id) DO NOTHING
        """, (
            record_id,
            posting_id,
            job_id,
            source,
            filename,
            source_record_id,
            clean_value(row.get("hard_skills")),
            clean_value(row.get("soft_skills")),
            clean_value(row.get("final_techs")),
            clean_value(row.get("preferences")),
            clean_value(row.get("culture_keywords")),
            clean_value(row.get("matched_tasks")),
            clean_value(row.get("matched_techs")),
            original_json
        ))

    print(f"처리 완료: {len(df):,}건")


# ==========================================
# 6. 대표 직군 설정
# ==========================================

def update_primary_jobs():

    # 직군이 하나뿐인 공고만 대표 직군 설정
    # 복수 직군 공고는 임의로 대표 직군을 지정하지 않음

    conn.execute("""
        UPDATE job_postings
        SET job_id = (
            SELECT MIN(m.job_id)
            FROM posting_job_matrix m
            WHERE m.posting_id = job_postings.posting_id
        )
        WHERE (
            SELECT COUNT(*)
            FROM posting_job_matrix m
            WHERE m.posting_id = job_postings.posting_id
        ) = 1
        AND processing_status = 'imported'
        AND job_id IS NULL
    """)

    conn.execute("""
        UPDATE posting_job_matrix
        SET is_primary = 1
        WHERE (
            SELECT COUNT(*)
            FROM posting_job_matrix m
            WHERE m.posting_id =
                posting_job_matrix.posting_id
        ) = 1
        AND is_primary IS NULL
    """)


# ==========================================
# 7. 키워드 통계 저장
# ==========================================

def import_keyword_statistics():

    df = read_csv(KEYWORD_FILE)

    print(f"\n파일 처리 중: {KEYWORD_FILE}")

    for _, row in df.iterrows():

        job_name = clean_value(row["직무"])
        job_id = JOB_MAPPING[job_name]

        skill_type = clean_value(row["스킬구분"])
        keyword = clean_value(row["키워드"])

        demand_count = int(row["공고수"])
        total_postings = int(row["전체공고수"])

        # 원본 백분율을 0~1 비율로 변환
        demand_ratio = float(
            row["공고비율(%)"]
        ) / 100

        conn.execute("""
            INSERT INTO job_keyword_statistics (
                job_id,
                skill_type,
                keyword,
                demand_count,
                total_postings,
                demand_ratio,
                source_file
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (
                job_id,
                skill_type,
                keyword,
                source_file
            )
            DO NOTHING
        """, (
            job_id,
            skill_type,
            keyword,
            demand_count,
            total_postings,
            demand_ratio,
            KEYWORD_FILE
        ))

    print(f"처리 완료: {len(df):,}건")


# ==========================================
# 8. 데이터 삽입 및 검증
# ==========================================

try:

    conn.execute("BEGIN")

    for filename in FILES:
        import_postings(filename)

    update_primary_jobs()

    import_keyword_statistics()

    expected_counts = {
        "job_postings": 2853,
        "posting_job_matrix": 3391,
        "posting_source_records": 3391,
        "job_keyword_statistics": 8750
    }

    print("\n" + "=" * 60)
    print("데이터 저장 결과")
    print("=" * 60)

    for table, expected in expected_counts.items():

        count = conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        print(
            f"{table}: {count:,}건 "
            f"/ 예상 {expected:,}건"
        )

        if count != expected:
            raise ValueError(
                f"{table} 데이터 수 불일치"
            )

    integrity = conn.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    foreign_keys = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if integrity != [("ok",)] or foreign_keys:
        raise RuntimeError("DB 무결성 검사 실패")

    conn.commit()

    print("\n[무결성 검사]")
    print(integrity)

    print("\n[외래키 검사]")
    print(foreign_keys)

    print("\n[출처별 채용공고 수]")

    rows = conn.execute("""
        SELECT source, COUNT(*)
        FROM job_postings
        GROUP BY source
    """).fetchall()

    for source, count in rows:
        print(f"{source}: {count:,}건")

    print("\n[직군별 분류 데이터 수]")

    rows = conn.execute("""
        SELECT j.job_name, COUNT(*)
        FROM posting_job_matrix m
        JOIN jobs j ON m.job_id = j.job_id
        GROUP BY j.job_id, j.job_name
        ORDER BY j.job_id
    """).fetchall()

    for job_name, count in rows:
        print(f"{job_name}: {count:,}건")

    print("\n전체 데이터 저장 완료")

except Exception as e:

    conn.rollback()

    print(f"\n오류 발생: {e}")
    print("저장 작업 취소 및 롤백 처리")

    raise

finally:

    conn.close()