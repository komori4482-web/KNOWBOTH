import sqlite3
from pathlib import Path

# ==================================================
# 1. 파일 경로 설정
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "knowboth_v2.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"

# ==================================================
# 2. SQL 파일 확인
# ==================================================

if not SCHEMA_PATH.exists():
    raise FileNotFoundError(
        f"schema.sql 파일이 없습니다: {SCHEMA_PATH}"
    )

# ==================================================
# 3. SQLite 데이터베이스 생성
# ==================================================

conn = sqlite3.connect(DB_PATH)

try:
    conn.execute("PRAGMA foreign_keys = ON")

    schema = SCHEMA_PATH.read_text(encoding="utf-8")

    conn.executescript(schema)

    # ==============================================
    # 4. 생성된 테이블 확인
    # ==============================================

    tables = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    print("=" * 60)
    print("KnowBoth V2 데이터베이스 생성")
    print("=" * 60)

    print(f"\nDB 경로: {DB_PATH}")
    print(f"전체 테이블 수: {len(tables)}개\n")

    for i, (table_name,) in enumerate(tables, start=1):
        print(f"{i:02d}. {table_name}")

    # ==============================================
    # 5. 무결성 검사
    # ==============================================

    integrity = conn.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    foreign_keys = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    print("\n[DB 무결성 검사]")
    print(integrity)

    print("\n[외래키 위반 검사]")
    print(foreign_keys)

    if (
        len(tables) == 25
        and integrity == [("ok",)]
        and not foreign_keys
    ):
        print("\nKnowBoth V2 DB 생성 완료")
    else:
        print("\nDB 구조 확인 필요")

except Exception as e:
    conn.rollback()
    print(f"\nDB 생성 오류: {e}")
    raise

finally:
    conn.close()