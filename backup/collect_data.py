import pandas as pd
from pathlib import Path

# 데이터 원본 주소
url = "https://raw.githubusercontent.com/jannatchugh01/AI-JOB-MARKET/main/ai_jobs_market_2025_2026.csv"

# 데이터 저장 경로
base_dir = Path(__file__).resolve().parent
save_path = base_dir / "data" / "raw" / "ai_jobs_market_2025_2026.csv"

# 데이터 불러오기
df = pd.read_csv(url)

# 원본 데이터 저장
df.to_csv(save_path, index=False, encoding="utf-8-sig")

print("데이터 수집 완료!")
print("데이터 크기:", df.shape)

print("\n===== 데이터 구조 =====")
df.info()

print("\n===== 데이터 미리보기 =====")
print(df.head())

print("\n===== 컬럼 목록 =====")
print(df.columns.tolist())

print("\n===== 결측치 확인 =====")
print(df.isnull().sum())

print("\n===== 중복 데이터 =====")
print(df.duplicated().sum())