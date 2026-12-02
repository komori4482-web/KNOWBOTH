import sqlite3
from pathlib import Path

db_path = Path(__file__).resolve().parent / "knowboth.db"
conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys = ON")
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

print("===== KnowBoth 데이터베이스 =====")
print(f"전체 테이블 수: {len(tables)}개\n")

for table in tables:
    table_name = table[0]

    cursor.execute(f'SELECT COUNT(*) FROM "{table_name}"')
    count = cursor.fetchone()[0]

    print(f"{table_name}: {count}건")

conn.close()