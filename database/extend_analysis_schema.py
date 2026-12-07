import sqlite3
import json
from pathlib import Path
from datetime import datetime


# ============================================================
# 1. 기본 경로
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"

BACKUP_DIR = ROOT_DIR / "backup"

SCHEMA_VERSION = "0.1.0"


# ============================================================
# 2. 추가 테이블 정의
# ============================================================

STATEMENTS = [

    """
    CREATE TABLE IF NOT EXISTS posting_analysis_results (

        analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,

        posting_id TEXT NOT NULL,

        content_hash TEXT NOT NULL,

        analysis_key TEXT NOT NULL,

        model_version TEXT,

        llm_model TEXT NOT NULL,

        prompt_version TEXT NOT NULL,

        extractor_version TEXT NOT NULL,

        validator_version TEXT NOT NULL,

        dictionary_version TEXT NOT NULL,

        result_json TEXT NOT NULL,

        validation_status TEXT NOT NULL
            CHECK (
                validation_status IN (
                    'auto_candidate',
                    'review_required'
                )
            ),

        confirmation_status TEXT NOT NULL
            DEFAULT 'pending'
            CHECK (
                confirmation_status IN (
                    'pending',
                    'confirmed',
                    'rejected'
                )
            ),

        test_data INTEGER NOT NULL DEFAULT 0
            CHECK (test_data = 0),

        created_at TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        confirmed_at TEXT,

        confirmed_by TEXT,

        FOREIGN KEY (posting_id)
            REFERENCES job_postings(posting_id)
            ON DELETE CASCADE,

        UNIQUE (posting_id, analysis_key)
    )
    """,

    """
    CREATE TABLE IF NOT EXISTS posting_analysis_reviews (

        analysis_review_id INTEGER
            PRIMARY KEY AUTOINCREMENT,

        analysis_id INTEGER NOT NULL,

        item_type TEXT NOT NULL
            CHECK (
                item_type IN (
                    'skill',
                    'task',
                    'competency',
                    'rejected',
                    'analysis'
                )
            ),

        item_key TEXT NOT NULL,

        item_json TEXT NOT NULL,

        review_reason TEXT NOT NULL,

        review_status TEXT NOT NULL
            DEFAULT 'pending'
            CHECK (
                review_status IN (
                    'pending',
                    'approved',
                    'rejected'
                )
            ),

        reviewer TEXT,

        review_note TEXT,

        created_at TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        reviewed_at TEXT,

        FOREIGN KEY (analysis_id)
            REFERENCES posting_analysis_results(analysis_id)
            ON DELETE CASCADE,

        UNIQUE (analysis_id, item_type, item_key)
    )
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_analysis_posting
    ON posting_analysis_results(posting_id)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_analysis_hash
    ON posting_analysis_results(content_hash)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_analysis_confirmation
    ON posting_analysis_results(confirmation_status)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_analysis_review_status
    ON posting_analysis_reviews(review_status)
    """,

    """
    CREATE INDEX IF NOT EXISTS idx_analysis_review_id
    ON posting_analysis_reviews(analysis_id)
    """
]


# ============================================================
# 3. DB 연결
# ============================================================

def connect_db():

    if not DB_PATH.exists():

        raise FileNotFoundError(
            f"DB 파일이 없습니다: {DB_PATH}"
        )

    conn = sqlite3.connect(DB_PATH)

    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# ============================================================
# 4. 기존 테이블 및 데이터 확인
# ============================================================

def get_table_counts(conn):

    tables = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    counts = {}

    for (table,) in tables:

        safe_name = table.replace('"', '""')

        count = conn.execute(
            f'SELECT COUNT(*) FROM "{safe_name}"'
        ).fetchone()[0]

        counts[table] = count

    return counts


# ============================================================
# 5. DB 백업
# ============================================================

def backup_database(conn):

    BACKUP_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_path = BACKUP_DIR / (
        f"knowboth_v2_before_analysis_schema_"
        f"{timestamp}.db"
    )

    backup_conn = sqlite3.connect(backup_path)

    try:

        conn.backup(backup_conn)

    finally:

        backup_conn.close()

    return backup_path


# ============================================================
# 6. 무결성 검사
# ============================================================

def check_integrity(conn):

    integrity = conn.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    foreign_keys = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if integrity != [("ok",)]:

        raise RuntimeError(
            f"DB 무결성 오류: {integrity}"
        )

    if foreign_keys:

        raise RuntimeError(
            f"외래키 오류: {foreign_keys}"
        )

    return integrity, foreign_keys


# ============================================================
# 7. 테스트 데이터 저장 차단 검사
# ============================================================

def test_data_protection(conn):

    posting = conn.execute("""
        SELECT posting_id, content_hash
        FROM job_postings
        LIMIT 1
    """).fetchone()

    if not posting:

        raise RuntimeError(
            "테스트에 사용할 기존 공고가 없습니다."
        )

    posting_id, content_hash = posting

    conn.execute("SAVEPOINT protection_test")

    try:

        try:

            conn.execute("""
                INSERT INTO posting_analysis_results (
                    posting_id,
                    content_hash,
                    analysis_key,
                    llm_model,
                    prompt_version,
                    extractor_version,
                    validator_version,
                    dictionary_version,
                    result_json,
                    validation_status,
                    test_data
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?
                )
            """, (
                posting_id,
                content_hash or "test_hash",
                "schema_protection_test",
                "test_model",
                "test_prompt",
                "test_extractor",
                "test_validator",
                "test_dictionary",
                json.dumps({"test": True}),
                "review_required",
                1
            ))

        except sqlite3.IntegrityError as error:

            if "test_data" not in str(error):

                raise

            print("테스트 데이터 저장 차단: 성공")

        else:

            raise RuntimeError(
                "테스트 데이터 저장 차단 실패"
            )

    finally:

        conn.execute(
            "ROLLBACK TO protection_test"
        )

        conn.execute(
            "RELEASE protection_test"
        )


# ============================================================
# 8. 테이블 확장
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 분석 결과 저장 구조 확장")
    print("=" * 60)

    conn = connect_db()

    try:

        check_integrity(conn)

        before_counts = get_table_counts(conn)

        print(
            "\n기존 테이블 수:",
            len(before_counts)
        )

        backup_path = backup_database(conn)

        print("백업 완료:", backup_path)

        conn.execute("BEGIN IMMEDIATE")

        for statement in STATEMENTS:

            conn.execute(statement)

        after_counts = get_table_counts(conn)

        added_tables = sorted(
            set(after_counts) - set(before_counts)
        )

        print("\n[추가된 테이블]")

        for table in added_tables:

            print("-", table)

        # 기존 데이터 개수 변경 여부 확인
        for table, count in before_counts.items():

            if after_counts.get(table) != count:

                raise RuntimeError(
                    f"기존 데이터 변경 발견: {table}"
                )

        # 테스트 데이터 차단 확인
        test_data_protection(conn)

        # 최종 무결성 검사
        integrity, foreign_keys = check_integrity(conn)

        conn.commit()

        print("\n[최종 검사 결과]")

        print(
            "기존 테이블 수:",
            len(before_counts)
        )

        print(
            "추가 테이블 수:",
            len(added_tables)
        )

        print(
            "최종 테이블 수:",
            len(after_counts)
        )

        print("기존 데이터 행 수 변경 없음")

        print("DB 무결성:", integrity)

        print("외래키 위반:", foreign_keys)

        print(
            "분석 결과 저장 건수:",
            after_counts["posting_analysis_results"]
        )

        print(
            "분석 검토 대상 건수:",
            after_counts["posting_analysis_reviews"]
        )

        print("\n" + "=" * 60)
        print("분석 결과 저장 구조 확장 완료")
        print("Gemini API 호출 없음")
        print("실제 분석 데이터 추가 없음")
        print("=" * 60)

    except Exception as error:

        conn.rollback()

        print("\nDB 확장 실패")
        print("오류:", error)
        print("변경사항 롤백 완료")

        raise

    finally:

        conn.close()


if __name__ == "__main__":
    main()