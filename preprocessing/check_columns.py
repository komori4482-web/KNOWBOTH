import pandas as pd
from pathlib import Path

# 프로젝트 및 데이터 폴더 경로
ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"

# 확인할 채용공고 파일
files = [
    "knowboth_classified_jobs.csv",
    "saramin_cleaning.csv",
    "wanted_cleaning.csv"
]

for filename in files:

    path = RAW_DIR / filename

    df = pd.read_csv(
        path,
        encoding="utf-8-sig",
        low_memory=False
    )

    print("\n" + "=" * 60)
    print(f"파일명: {filename}")
    print("=" * 60)

    # 데이터 기본 정보
    print(f"전체 데이터: {len(df):,}건")
    print(f"전체 컬럼: {len(df.columns)}개")

    # 컬럼 목록 확인
    print("\n[컬럼 목록]")

    for i, col in enumerate(df.columns, start=1):
        print(f"{i:02d}. {col}")

    # 직군 및 분류 상태 확인
    print("\n[직군 및 분류 상태]")

    check_columns = [
        "source",
        "knowboth_job_id",
        "knowboth_job_name",
        "job_category",
        "classification_status",
        "is_synthetic"
    ]

    for col in check_columns:

        if col in df.columns:
            print(f"\n{col}")
            print(df[col].value_counts(dropna=False))

    # 공고 식별자 확인
    print("\n[식별자 확인]")

    id_columns = [
        "posting_id",
        "job_id",
        "original_job_id",
        "record_id"
    ]

    for col in id_columns:

        if col in df.columns:

            print(
                f"{col}: "
                f"고유값 {df[col].nunique():,}개 / "
                f"결측값 {df[col].isna().sum():,}개"
            )

    # 동일 공고의 복수 직군 분류 확인
    if {"job_id", "job_category"}.issubset(df.columns):

        counts = df.groupby("job_id")[
            "job_category"
        ].nunique()

        print(
            "\n복수 직군 공고:",
            (counts > 1).sum(),
            "건"
        )

    # 완전히 동일한 행 확인
    print(
        "\n완전 중복 행:",
        df.duplicated().sum(),
        "건"
    )

print("\n" + "=" * 60)
print("전체 확인 완료")
print("=" * 60)