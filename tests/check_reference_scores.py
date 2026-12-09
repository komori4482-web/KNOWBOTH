import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "database" / "knowboth_v2.db"

if not DB_PATH.exists():
    raise FileNotFoundError(DB_PATH)

# 읽기 전용 DB 연결
conn = sqlite3.connect(
    DB_PATH.resolve().as_uri() + "?mode=ro",
    uri=True
)

cursor = conn.cursor()

# 전체 테이블 조회
tables = cursor.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
      AND name NOT LIKE 'sqlite_%'
    ORDER BY name
""").fetchall()

print("=" * 70)
print("KnowBoth V2 기준 점수 산정용 DB 검사")
print("=" * 70)
print(f"전체 테이블: {len(tables)}개")

for (table,) in tables:
    safe_name = '"' + table.replace('"', '""') + '"'

    columns = cursor.execute(
        f"PRAGMA table_info({safe_name})"
    ).fetchall()

    count = cursor.execute(
        f"SELECT COUNT(*) FROM {safe_name}"
    ).fetchone()[0]

    print(f"\n[{table}]")
    print(f"데이터 수: {count}")
    print("컬럼:", ", ".join(c[1] for c in columns))

conn.close()

print("\n" + "=" * 70)
print("검사 완료")
print("DB 변경 없음")
print("Gemini API 사용 없음")
print("=" * 70)
