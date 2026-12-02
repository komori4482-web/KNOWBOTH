from pathlib import Path
Path('data/processed').mkdir(parents=True, exist_ok=True)

import sqlite3
import pandas as pd
from pathlib import Path

base_dir = Path(__file__).resolve().parent
db_path = base_dir / "knowboth.db"
save_dir = base_dir / "data" / "processed"

# DB 데이터 불러오기
with sqlite3.connect(db_path) as conn:
    df = pd.read_sql_query(
        "SELECT * FROM job_postings",
        conn
    )

    skills = pd.read_sql_query(
        "SELECT * FROM skills",
        conn
    )

# 1. 월별 직무 데이터 수
monthly_jobs = df.groupby([
    "posted_date",
    "knowboth_job_id",
    "knowboth_job_name"
]).size().reset_index(name="posting_count")

# 월별 전체 데이터 수
monthly_jobs["total_postings"] = (
    monthly_jobs.groupby("posted_date")
    ["posting_count"].transform("sum")
)

# 월별 직무 비율
monthly_jobs["posting_ratio"] = (
    monthly_jobs["posting_count"]
    / monthly_jobs["total_postings"]
).round(4)

# 2. 기술 표준화
aliases = {}

for _, row in skills.iterrows():
    if pd.notna(row["aliases"]):
        for alias in str(row["aliases"]).split("|"):
            alias = alias.strip()

            if alias:
                aliases[alias] = row["skill_name"]

# 기술 분리
skill_df = df[[
    "posting_id",
    "posted_date",
    "knowboth_job_id",
    "knowboth_job_name",
    "required_skills"
]].copy()

skill_df["skill_name"] = (
    skill_df["required_skills"].str.split("|")
)

skill_df = skill_df.explode("skill_name")

skill_df["skill_name"] = (
    skill_df["skill_name"]
    .str.strip()
    .replace(aliases)
)

skill_df = skill_df.dropna(subset=["skill_name"])

skill_df = skill_df[
    skill_df["skill_name"] != ""
]

# 같은 공고 내 중복 기술 제거
skill_df = skill_df.drop_duplicates(
    subset=["posting_id", "skill_name"]
)

# 3. 월별 직무별 기술 수요
monthly_skills = skill_df.groupby([
    "posted_date",
    "knowboth_job_id",
    "knowboth_job_name",
    "skill_name"
]).size().reset_index(name="demand_count")

monthly_skills = monthly_skills.merge(
    monthly_jobs[[
        "posted_date",
        "knowboth_job_id",
        "posting_count"
    ]],
    on=["posted_date", "knowboth_job_id"],
    how="left"
)

monthly_skills["demand_ratio"] = (
    monthly_skills["demand_count"]
    / monthly_skills["posting_count"]
).round(4)

# 4. 딥러닝 세부 분야 분석
dl = df[
    df["knowboth_job_id"] == "JOB-02"
].copy()

dl["sub_field"] = (
    dl["sub_field"].fillna("미분류")
)

dl_summary = dl.groupby(
    "sub_field"
).size().reset_index(name="posting_count")

# 5. 연도별 데이터 분포
yearly_jobs = pd.crosstab(
    df["knowboth_job_name"],
    df["posting_year"]
)

# 6. 결과 출력
print("===== 월별 직무 동향 =====")
print(monthly_jobs.to_string(index=False))

print("\n===== 월별 기술 수요 =====")
print(monthly_skills.head(20).to_string(index=False))
print("전체 행 수:", len(monthly_skills))

print("\n===== 딥러닝 세부 분야 =====")
print(dl_summary.to_string(index=False))

print("\n===== 연도별 직무 분포 =====")
print(yearly_jobs)

print("\n===== 데이터 기간 =====")
print(df["posted_date"].min())
print(df["posted_date"].max())

# 7. CSV 저장
monthly_jobs.to_csv(
    save_dir / "monthly_job_trends.csv",
    index=False,
    encoding="utf-8-sig"
)

monthly_skills.to_csv(
    save_dir / "monthly_skill_trends.csv",
    index=False,
    encoding="utf-8-sig"
)

dl_summary.to_csv(
    save_dir / "dl_subfield_summary.csv",
    index=False,
    encoding="utf-8-sig"
)

yearly_jobs.to_csv(
    save_dir / "yearly_job_trends.csv",
    encoding="utf-8-sig"
)

print("\n월별 동향 분석 완료!")
