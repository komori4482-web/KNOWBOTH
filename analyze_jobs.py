from pathlib import Path
Path('data/processed').mkdir(parents=True, exist_ok=True)

import sqlite3
import pandas as pd
from pathlib import Path

base_dir = Path(__file__).resolve().parent
db_path = base_dir / "knowboth.db"
save_dir = base_dir / "data" / "processed"

conn = sqlite3.connect(db_path)

# 전체 채용 데이터 불러오기
df = pd.read_sql_query(
    "SELECT * FROM job_postings",
    conn
)

# 직무별 연봉 및 경력 분석
job_summary = df.groupby(
    ["knowboth_job_id", "knowboth_job_name"]
).agg(
    posting_count=("posting_id", "count"),
    avg_salary=("annual_salary_usd", "mean"),
    median_salary=("annual_salary_usd", "median"),
    min_salary=("annual_salary_usd", "min"),
    max_salary=("annual_salary_usd", "max"),
    avg_experience=("years_of_experience", "mean")
).reset_index().round(2)

# 직무별 요구 학력
education_summary = pd.crosstab(
    df["knowboth_job_name"],
    df["education_required"]
)

# 직무별 경력 수준
experience_summary = pd.crosstab(
    df["knowboth_job_name"],
    df["experience_level"]
)

# 직무별 요구 기술
skill_top10 = pd.read_sql_query("""
    SELECT
        j.job_name,
        s.skill_name,
        m.demand_count,
        m.demand_ratio
    FROM job_skill_matrix m
    JOIN jobs j ON m.job_id = j.job_id
    JOIN skills s ON m.skill_id = s.skill_id
    WHERE m.data_period = '2025-01~2026-03'
    ORDER BY j.job_id,
             m.demand_count DESC,
             s.skill_name
""", conn)

skill_top10 = (
    skill_top10.groupby("job_name")
    .head(10)
    .reset_index(drop=True)
)

skill_top10["demand_percent"] = (
    skill_top10["demand_ratio"] * 100
).round(2)

# 결과 출력
print("===== 직무별 연봉 및 경력 =====")
print(job_summary.to_string(index=False))

print("\n===== 직무별 요구 학력 =====")
print(education_summary)

print("\n===== 직무별 경력 수준 =====")
print(experience_summary)

print("\n===== 직무별 요구 기술 TOP 10 =====")
print(skill_top10.to_string(index=False))

# CSV 저장
job_summary.to_csv(
    save_dir / "job_summary.csv",
    index=False,
    encoding="utf-8-sig"
)

education_summary.to_csv(
    save_dir / "education_summary.csv",
    encoding="utf-8-sig"
)

experience_summary.to_csv(
    save_dir / "experience_summary.csv",
    encoding="utf-8-sig"
)

skill_top10.to_csv(
    save_dir / "skill_top10.csv",
    index=False,
    encoding="utf-8-sig"
)

conn.close()

print("\n직무별 요구사항 분석 완료!")
