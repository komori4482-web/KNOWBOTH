import sqlite3
from pathlib import Path

# 기존 백업 DB 경로
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "backup" / "knowboth.db"

# DB 파일 존재 여부 확인
if not DB_PATH.exists():
    raise FileNotFoundError(DB_PATH)

# 기존 DB를 읽기 전용으로 연결
conn = sqlite3.connect(
    DB_PATH.as_uri() + "?mode=ro",
    uri=True
)

cursor = conn.cursor()

# 전체 테이블 조회
cursor.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    AND name NOT LIKE 'sqlite_%'
    ORDER BY name
""")

tables = cursor.fetchall()

print("=" * 60)
print("기존 KnowBoth DB 구조 확인")
print("=" * 60)
print(f"전체 테이블 수: {len(tables)}개")

for (table_name,) in tables:

    print("\n" + "=" * 60)
    print(f"테이블: {table_name}")
    print("=" * 60)

    # 데이터 개수 확인
    cursor.execute(f'SELECT COUNT(*) FROM "{table_name}"')
    print(f"데이터 수: {cursor.fetchone()[0]}건")

    # 컬럼 구조 확인
    cursor.execute(f'PRAGMA table_info("{table_name}")')
    columns = cursor.fetchall()

    print("\n[컬럼 정보]")

    for col in columns:
        print(
            f"컬럼: {col[1]} | "
            f"자료형: {col[2]} | "
            f"NOT NULL: {col[3]} | "
            f"기본값: {col[4]} | "
            f"PK: {col[5]}"
        )

    # 외래키 확인
    cursor.execute(f'PRAGMA foreign_key_list("{table_name}")')
    foreign_keys = cursor.fetchall()

    print("\n[외래키 정보]")

    if foreign_keys:
        for fk in foreign_keys:
            print(f"{fk[3]} -> {fk[2]}.{fk[4]}")
    else:
        print("외래키 없음")

# DB 무결성 확인
print("\n[DB 무결성 검사]")
print(cursor.execute("PRAGMA integrity_check").fetchall())

print("\n[외래키 위반 검사]")
print(cursor.execute("PRAGMA foreign_key_check").fetchall())

conn.close()

print("\nDB 구조 확인 완료")