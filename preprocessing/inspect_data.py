import pandas as pd
from pathlib import Path

# ==================================================
# 1. 데이터 경로 설정
# ==================================================

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"

files = sorted(RAW_DIR.glob("*.csv"))

if not files:
    raise FileNotFoundError("CSV 파일이 없습니다.")


# ==================================================
# 2. CSV 인코딩 처리
# ==================================================

def read_csv(path):

    for encoding in ["utf-8-sig", "cp949", "euc-kr"]:

        try:
            return pd.read_csv(
                path,
                encoding=encoding,
                low_memory=False
            )

        except UnicodeDecodeError:
            continue

    raise ValueError(f"파일 인코딩 확인 필요: {path.name}")


# ==================================================
# 3. 파일별 데이터 구조 확인
# ==================================================

for path in files:

    df = read_csv(path)

    print("\n" + "=" * 70)
    print(f"파일명: {path.name}")
    print("=" * 70)

    print(f"전체 행: {len(df):,}건")
    print(f"전체 컬럼: {len(df.columns)}개")
    print(f"완전 중복 행: {df.duplicated().sum():,}건")

    # 컬럼별 정보

    summary = pd.DataFrame({
        "자료형": df.dtypes.astype(str),
        "정상값": df.notna().sum(),
        "결측값": df.isna().sum(),
        "결측률(%)": (
            df.isna().mean() * 100
        ).round(2),
        "고유값": df.nunique()
    })

    print("\n[컬럼별 정보]")
    print(summary.to_string())

    # ID 중복 검사

    id_columns = [
        "posting_id",
        "job_posting_id",
        "source_job_id",
        "job_id",
        "id"
    ]

    print("\n[ID 중복 검사]")

    for col in id_columns:

        if col in df.columns:

            values = df[col].dropna()

            print(
                f"{col}: "
                f"고유값 {values.nunique():,}개 / "
                f"중복값 {values.duplicated().sum():,}건"
            )

    # 직군 분류 현황

    category_columns = [
        "knowboth_job_id",
        "knowboth_job_name",
        "classification_status",
        "job_category",
        "source",
        "직무",
        "스킬구분"
    ]

    for col in category_columns:

        if col in df.columns:

            print(f"\n[{col} 분포]")

            print(
                df[col]
                .value_counts(dropna=False)
                .head(30)
                .to_string()
            )

    # 데이터 샘플

    print("\n[데이터 샘플 3건]")
    print(df.head(3).to_string(index=False))


print("\n" + "=" * 70)
print("전체 원본 데이터 구조 확인 완료")
print("=" * 70)