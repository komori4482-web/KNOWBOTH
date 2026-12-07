import sqlite3
import shutil
from pathlib import Path
from datetime import datetime


# 1. 경로 설정
ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"
SCHEMA_PATH = ROOT_DIR / "database" / "schema.sql"
BACKUP_DIR = ROOT_DIR / "backup"

BACKUP_DIR.mkdir(parents=True, exist_ok=True)

if not DB_PATH.is_file():
    raise FileNotFoundError(DB_PATH)


# 2. 현재 DB 읽기 전용 연결
conn = sqlite3.connect(
    DB_PATH.as_uri() + "?mode=ro",
    uri=True
)

try:

    # 3. 현재 DB 테이블 목록 조회
    original_tables = {
        row[0]
        for row in conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
        """)
    }

    print(f"현재 DB 테이블 수: {len(original_tables)}개")

    # 4. 테이블 및 인덱스 생성 SQL 추출
    rows = conn.execute("""
        SELECT type, name, sql
        FROM sqlite_master
        WHERE sql IS NOT NULL
          AND name NOT LIKE 'sqlite_%'
          AND type IN ('table', 'index', 'view', 'trigger')
        ORDER BY
            CASE type
                WHEN 'table' THEN 1
                WHEN 'index' THEN 2
                WHEN 'view' THEN 3
                WHEN 'trigger' THEN 4
            END,
            name
    """).fetchall()

    statements = ["PRAGMA foreign_keys = ON;"]

    for object_type, name, sql in rows:
        statements.append(sql.rstrip(";") + ";")

    schema_text = "\n\n".join(statements) + "\n"

    # 5. 메모리 DB에서 스키마 재생성 테스트
    test_conn = sqlite3.connect(":memory:")

    try:
        test_conn.executescript(schema_text)

        recreated_tables = {
            row[0]
            for row in test_conn.execute("""
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                  AND name NOT LIKE 'sqlite_%'
            """)
        }

        # 고정된 숫자가 아닌 실제 테이블 목록 비교
        if original_tables != recreated_tables:
            raise RuntimeError(
                "원본 DB와 재생성 DB의 테이블 불일치"
            )

        integrity = test_conn.execute(
            "PRAGMA integrity_check"
        ).fetchall()

        foreign_keys = test_conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if integrity != [("ok",)]:
            raise RuntimeError("무결성 검사 실패")

        if foreign_keys:
            raise RuntimeError("외래키 검사 실패")

        print(f"재생성 테이블 수: {len(recreated_tables)}개")
        print("테이블 목록 일치")
        print("Integrity Check:", integrity)
        print("Foreign Key Check:", foreign_keys)

    finally:
        test_conn.close()

    # 6. 기존 schema.sql 백업
    if SCHEMA_PATH.exists():

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        backup_path = (
            BACKUP_DIR
            / f"schema_before_update_{timestamp}.sql"
        )

        shutil.copy2(SCHEMA_PATH, backup_path)

        print(f"기존 스키마 백업: {backup_path}")

    # 7. 검증 성공 후 schema.sql 저장
    temp_path = SCHEMA_PATH.with_suffix(".sql.tmp")

    temp_path.write_text(
        schema_text,
        encoding="utf-8"
    )

    temp_path.replace(SCHEMA_PATH)

    print("\n" + "=" * 60)
    print("스키마 동기화 완료")
    print("=" * 60)
    print(f"전체 테이블: {len(original_tables)}개")
    print(f"저장 경로: {SCHEMA_PATH}")
    print("기존 DB 데이터 변경 없음")
    print("스키마 재생성 테스트 성공")

finally:
    conn.close()