import sqlite3
from pathlib import Path

# 프로젝트 경로
ROOT_DIR = Path(__file__).resolve().parent.parent
DB_DIR = ROOT_DIR / "database"

# 기존 데이터베이스 찾기
db_files = list(DB_DIR.glob("*.db"))

if len(db_files) != 1:
    raise RuntimeError(
        f"DB 파일 확인 필요: {db_files}"
    )

DB_PATH = db_files[0]

# 데이터베이스 연결
conn = sqlite3.connect(DB_PATH)
conn.execute("PRAGMA foreign_keys = ON")

# 추가 테이블 생성 SQL
sql = """
BEGIN;

-- 1. 채용공고와 복수 직군 연결
CREATE TABLE IF NOT EXISTS posting_job_matrix (
    posting_id TEXT NOT NULL,
    job_id TEXT NOT NULL,

    classification_status TEXT,
    classification_reason TEXT,
    classification_method TEXT,

    is_primary INTEGER
        CHECK (is_primary IN (0, 1)),

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (posting_id, job_id),

    FOREIGN KEY (posting_id)
        REFERENCES job_postings(posting_id)
        ON DELETE CASCADE,

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id)
);


-- 2. 기존 CSV의 원본 데이터 보존
CREATE TABLE IF NOT EXISTS posting_source_records (
    record_id TEXT PRIMARY KEY NOT NULL,

    posting_id TEXT NOT NULL,
    job_id TEXT NOT NULL,

    source TEXT NOT NULL,
    source_file TEXT NOT NULL,
    source_record_id TEXT,

    hard_skills TEXT,
    soft_skills TEXT,
    final_techs TEXT,

    preferences TEXT,
    culture_keywords TEXT,

    matched_tasks TEXT,
    matched_techs TEXT,

    original_data_json TEXT NOT NULL,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (posting_id, job_id)
        REFERENCES posting_job_matrix(
            posting_id, job_id
        )
        ON DELETE CASCADE
);


-- 3. 기존 직군별 키워드 통계
CREATE TABLE IF NOT EXISTS job_keyword_statistics (
    statistic_id INTEGER PRIMARY KEY,

    job_id TEXT NOT NULL,

    skill_type TEXT NOT NULL
        CHECK (
            skill_type IN (
                '하드스킬',
                '소프트스킬'
            )
        ),

    keyword TEXT NOT NULL,

    demand_count INTEGER NOT NULL
        CHECK (demand_count >= 0),

    total_postings INTEGER NOT NULL
        CHECK (total_postings > 0),

    demand_ratio REAL NOT NULL
        CHECK (demand_ratio BETWEEN 0 AND 1),

    source_file TEXT NOT NULL,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    CHECK (demand_count <= total_postings),

    UNIQUE (
        job_id,
        skill_type,
        keyword,
        source_file
    ),

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id)
);


-- 조회 성능 개선용 인덱스
CREATE INDEX IF NOT EXISTS idx_posting_job_job
ON posting_job_matrix(job_id);

CREATE INDEX IF NOT EXISTS idx_source_record_posting
ON posting_source_records(posting_id);

CREATE INDEX IF NOT EXISTS idx_keyword_statistics_job
ON job_keyword_statistics(job_id, skill_type);

COMMIT;
"""

try:

    conn.executescript(sql)

    print("=" * 60)
    print("추가 테이블 생성 완료")
    print("=" * 60)

    tables = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    print(f"\nDB 경로: {DB_PATH}")
    print(f"전체 테이블: {len(tables)}개")

    for i, table in enumerate(tables, start=1):
        print(f"{i:02d}. {table[0]}")

    # 데이터베이스 무결성 검사
    integrity = conn.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    foreign_keys = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    print("\n[무결성 검사]")
    print(integrity)

    print("\n[외래키 검사]")
    print(foreign_keys)

    print("\n[추가 테이블 데이터 확인]")

    new_tables = [
        "posting_job_matrix",
        "posting_source_records",
        "job_keyword_statistics"
    ]

    for table in new_tables:

        count = conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        print(f"{table}: {count:,}건")

except Exception:

    conn.rollback()
    raise

finally:

    conn.close()