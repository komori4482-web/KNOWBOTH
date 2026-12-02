import sqlite3
import pandas as pd
from pathlib import Path

base_dir = Path(__file__).resolve().parent
data_dir = base_dir / "data" / "processed"
db_path = base_dir / "knowboth.db"

# CSV 불러오기
postings = pd.read_csv(
    data_dir / "knowboth_classified_jobs.csv"
)

skills = pd.read_csv(
    data_dir / "skills_categorized.csv"
)

skill_matrix = pd.read_csv(
    data_dir / "job_skill_matrix.csv"
)

keywords = pd.read_csv(
    data_dir / "keywords.csv"
)

keyword_matrix = pd.read_csv(
    data_dir / "job_keyword_matrix.csv"
)

# 결측값을 SQLite NULL로 변환
def clean(df):
    return df.astype(object).where(pd.notna(df), None)

# 데이터 저장 함수
def insert_data(conn, table, df):
    df = clean(df)

    columns = ", ".join(
        f'"{col}"' for col in df.columns
    )

    placeholders = ", ".join(
        ["?"] * len(df.columns)
    )

    sql = f"""
        INSERT OR REPLACE INTO {table}
        ({columns})
        VALUES ({placeholders})
    """

    conn.executemany(
        sql,
        df.itertuples(index=False, name=None)
    )

# DB 연결
conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys = ON")

# 기존 DB 백업
backup_path = base_dir / "knowboth_backup.db"

with sqlite3.connect(backup_path) as backup:
    conn.backup(backup)

try:
    conn.execute("BEGIN")

    # 1. 기술 출처 컬럼 추가
    columns = [
        row[1]
        for row in conn.execute(
            "PRAGMA table_info(skills)"
        )
    ]

    if "source" not in columns:
        conn.execute(
            "ALTER TABLE skills ADD COLUMN source TEXT"
        )

    # 2. 기술 데이터 저장
    insert_data(
        conn,
        "skills",
        skills[[
            "skill_id",
            "skill_name",
            "skill_category",
            "aliases",
            "source"
        ]]
    )

    # 3. 채용 공고 데이터 구성
    job_postings = pd.DataFrame({
        "posting_id": postings["job_id"],
        "title": postings["job_title"],
        "company": None,
        "country": postings["country"],
        "job_description": None,
        "experience_level": postings["experience_level"],
        "salary_min": postings["salary_min_usd"],
        "salary_max": postings["salary_max_usd"],
        "currency": "USD",
        "salary_period": "annual",
        "posted_date": (
            postings["posting_year"].astype(str)
            + "-"
            + postings["posting_month"]
            .astype(str).str.zfill(2)
        ),
        "job_id": postings["knowboth_job_id"],
        "sub_field": postings["sub_field"],
        "skills": postings["required_skills"],
        "source": postings["source"],
        "is_synthetic": postings["is_synthetic"]
    })

    insert_data(conn, "job_postings", job_postings)

    # 4. 직무별 기술 매트릭스 저장
    matrix = skill_matrix.rename(
        columns={"knowboth_job_id": "job_id"}
    ).copy()

    matrix["data_period"] = "2025-01~2026-03"
    matrix["importance_level"] = None

    matrix_columns = [
        "job_id",
        "skill_id",
        "demand_count",
        "demand_ratio",
        "importance_level",
        "data_period"
    ]

    insert_data(
        conn,
        "job_skill_matrix",
        matrix[matrix_columns]
    )

    # 5. 직무별 추천 핵심 기술
    core_skills = {
        "JOB-01": [
            "Python", "Scikit-learn", "XGBoost",
            "Pandas", "SQL", "MLflow"
        ],
        "JOB-02": [
            "Python", "PyTorch", "TensorFlow",
            "NumPy", "CUDA", "Transformer"
        ],
        "JOB-03": [
            "Python", "SQL", "Pandas",
            "Statistics", "Scikit-learn",
            "Data Visualization"
        ],
        "JOB-04": [
            "Python", "SQL", "Spark",
            "Airflow", "Kafka", "Docker", "Cloud"
        ],
        "JOB-05": [
            "Python", "Transformer", "Hugging Face",
            "RAG", "Vector DB", "LLM APIs", "LangChain"
        ]
    }

    skill_ids = dict(zip(
        skills["skill_name"],
        skills["skill_id"]
    ))

    recommendation_rows = []

    for job_id, names in core_skills.items():
        for name in names:
            recommendation_rows.append({
                "job_id": job_id,
                "skill_id": skill_ids[name],
                "demand_count": None,
                "demand_ratio": None,
                "importance_level": 5,
                "data_period": "project_definition"
            })

    recommendation_matrix = pd.DataFrame(
        recommendation_rows
    )

    insert_data(
        conn,
        "job_skill_matrix",
        recommendation_matrix[matrix_columns]
    )

    # 6. 추천 키워드 저장
    insert_data(conn, "keywords", keywords)

    # 7. 직무별 키워드 가중치 저장
    insert_data(
        conn,
        "job_keyword_matrix",
        keyword_matrix
    )

    # 8. 전체 32개 컬럼 보존용 테이블
    conn.execute("""
        DROP TABLE IF EXISTS job_postings_detail
    """)

    definitions = []

    for col in postings.columns:
        dtype = postings[col].dtype

        if pd.api.types.is_integer_dtype(dtype):
            sql_type = "INTEGER"
        elif pd.api.types.is_float_dtype(dtype):
            sql_type = "REAL"
        else:
            sql_type = "TEXT"

        definition = f'"{col}" {sql_type}'

        if col == "job_id":
            definition += " PRIMARY KEY"

        definitions.append(definition)

    conn.execute(
        "CREATE TABLE job_postings_detail ("
        + ", ".join(definitions)
        + ")"
    )

    insert_data(
        conn,
        "job_postings_detail",
        postings
    )

    # 9. 외래키 오류 검증
    errors = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if errors:
        raise ValueError(errors)

    conn.commit()

    # 10. 최종 저장 결과 확인
    tables = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    print("===== 최종 DB 저장 결과 =====")

    for (table,) in tables:
        count = conn.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]

        print(f"{table:25s}: {count}건")

    print("\n===== DB 무결성 검사 =====")
    print(
        conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]
    )

    print("\n외래키 오류: 0건")
    print("전체 데이터 저장 완료!")
    print("DB 경로:", db_path)

except Exception as e:
    conn.rollback()
    print("저장 실패:", e)

finally:
    conn.close()