import sqlite3
from pathlib import Path

base_dir = Path(__file__).resolve().parent
db_path = base_dir / "knowboth.db"
backup_path = base_dir / "knowboth_before_finalize.db"

conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys = ON")

# 기존 DB 백업
with sqlite3.connect(backup_path) as backup:
    conn.backup(backup)

try:
    conn.execute("BEGIN")

    # 전체 채용 데이터 보존 확인
    detail_count = conn.execute("""
        SELECT COUNT(*) FROM job_postings_detail
    """).fetchone()[0]

    posting_count = conn.execute("""
        SELECT COUNT(*) FROM job_postings
    """).fetchone()[0]

    if detail_count != posting_count:
        raise ValueError("채용 데이터 개수가 일치하지 않습니다.")

    # 기존 채용 공고 테이블의 컬럼 확인
    existing_columns = [
        row[1] for row in conn.execute(
            "PRAGMA table_info(job_postings)"
        )
    ]

    # 원본 데이터의 추가 컬럼 가져오기
    detail_columns = conn.execute(
        "PRAGMA table_info(job_postings_detail)"
    ).fetchall()

    for col in detail_columns:
        name = col[1]
        dtype = col[2]

        # 원본 job_id는 posting_id에 이미 저장되어 있음
        if name == "job_id":
            continue

        if name not in existing_columns:

            conn.execute(f"""
                ALTER TABLE job_postings
                ADD COLUMN "{name}" {dtype}
            """)

            conn.execute(f"""
                UPDATE job_postings
                SET "{name}" = (
                    SELECT d."{name}"
                    FROM job_postings_detail d
                    WHERE d.job_id = job_postings.posting_id
                )
            """)

    # 채용 데이터 연결 검증
    matched_count = conn.execute("""
        SELECT COUNT(*)
        FROM job_postings p
        JOIN job_postings_detail d
        ON p.posting_id = d.job_id
    """).fetchone()[0]

    if matched_count != detail_count:
        raise ValueError("채용 데이터 연결 오류")

    # 불필요한 테이블 삭제
    conn.execute("DROP TABLE matching_results")
    conn.execute("DROP TABLE user_profiles")
    conn.execute("DROP TABLE job_postings_detail")

    # 외래키 검증
    errors = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if errors:
        raise ValueError(errors)

    conn.commit()

    # 최종 테이블 확인
    tables = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    print("===== 최종 데이터베이스 =====")

    for (table,) in tables:

        count = conn.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]

        columns = conn.execute(
            f'PRAGMA table_info("{table}")'
        ).fetchall()

        print(
            f"{table:25s}: "
            f"{count:5d}건 / {len(columns)}개 컬럼"
        )

    print("\n전체 테이블:", len(tables), "개")

    print("무결성 검사:", conn.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0])

    print("외래키 오류: 0건")
    print("최종 DB 구조 변경 완료!")

except Exception as e:
    conn.rollback()
    print("변경 실패:", e)

finally:
    conn.close()