import pandas as pd
from pathlib import Path

base_dir = Path(__file__).resolve().parent

file_path = base_dir / "data" / "processed" / "knowboth_classified_jobs.csv"

df = pd.read_csv(file_path)

# 데이터 크기 확인
print("===== 데이터 크기 =====")
print(df.shape)

# 직무별 데이터 개수
print("\n===== 직무별 데이터 개수 =====")
print(df["knowboth_job_name"].value_counts())

# 요구 기술 분리
df["skill"] = df["required_skills"].str.split("|")
skills = df.explode("skill").copy()

# 공백 및 중복 제거
skills["skill"] = skills["skill"].str.strip()
skills = skills.dropna(subset=["skill"])
skills = skills[skills["skill"] != ""]
skills = skills.drop_duplicates(subset=["job_id", "skill"])

# 전체 기술 종류
print("\n===== 전체 기술 종류 =====")
print(skills["skill"].nunique())

# 직무별 요구 기술 TOP 20
print("\n===== 직무별 요구 기술 TOP 20 =====")

for job in df["knowboth_job_name"].unique():
    print(f"\n[{job}]")

    result = skills[
        skills["knowboth_job_name"] == job
    ]["skill"].value_counts().head(20)

    print(result.to_string())

# 전체 기술 목록
print("\n===== 전체 기술 목록 =====")
print(sorted(skills["skill"].unique()))