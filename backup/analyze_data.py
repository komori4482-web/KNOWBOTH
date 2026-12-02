import pandas as pd
from pathlib import Path

# 원본 데이터 불러오기
base_dir = Path(__file__).resolve().parent
file_path = base_dir / "data" / "raw" / "ai_jobs_market_2025_2026.csv"

df = pd.read_csv(file_path)

# 1. 전체 데이터 크기
print("===== 전체 데이터 크기 =====")
print(df.shape)

# 2. 직무 종류 및 개수
print("\n===== 직무 종류 및 개수 =====")
print(df["job_title"].value_counts())
print("전체 직무 종류:", df["job_title"].nunique())

# 3. 직무 카테고리
print("\n===== 직무 카테고리 =====")
print(df["job_category"].value_counts())

# 4. 직무명과 카테고리 관계
print("\n===== 직무명과 카테고리 관계 =====")
print(df[["job_title", "job_category"]]
      .drop_duplicates()
      .sort_values("job_title")
      .to_string(index=False))

# 5. 직무별 요구 기술 예시
print("\n===== 직무별 요구 기술 =====")
print(df.groupby("job_title")["required_skills"]
      .first()
      .to_string())

# 6. 연도별 데이터 개수
print("\n===== 연도별 데이터 개수 =====")
print(df["posting_year"].value_counts().sort_index())

# 7. 월별 데이터 개수
print("\n===== 연도 및 월별 데이터 개수 =====")
print(df.groupby(["posting_year", "posting_month"]).size())

# 8. 공고 ID 중복 확인
print("\n===== 공고 ID 중복 =====")
print(df["job_id"].duplicated().sum())