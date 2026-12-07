import json
import pandas as pd

from pathlib import Path


# ==========================================
# 1. 프로젝트 경로 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT_DIR / "data"

INCOMING_DIR = DATA_DIR / "incoming"

SUPPORTED_EXTENSIONS = {
    ".csv",
    ".xlsx",
    ".xlsm",
    ".json"
}

ENCODINGS = [
    "utf-8-sig",
    "utf-8",
    "cp949",
    "euc-kr"
]


# ==========================================
# 2. 필요한 폴더 확인
# ==========================================

def initialize_directories():

    folders = [
        "incoming",
        "processing",
        "processed",
        "review",
        "failed",
        "archive"
    ]

    for folder in folders:

        (DATA_DIR / folder).mkdir(
            parents=True,
            exist_ok=True
        )


# ==========================================
# 3. 신규 파일 검색
# ==========================================

def find_incoming_files():

    initialize_directories()

    files = []

    for file_path in INCOMING_DIR.iterdir():

        # 폴더 제외
        if not file_path.is_file():
            continue

        # Excel 임시 파일 제외
        if file_path.name.startswith("~$"):
            continue

        # 숨김 파일 제외
        if file_path.name.startswith("."):
            continue

        # 지원하는 파일만 선택
        if file_path.suffix.lower() in SUPPORTED_EXTENSIONS:

            files.append(file_path)

    return sorted(files)


# ==========================================
# 4. CSV 파일 읽기
# ==========================================

def read_csv_file(file_path):

    for encoding in ENCODINGS:

        try:

            df = pd.read_csv(
                file_path,
                encoding=encoding,
                dtype=str,
                keep_default_na=False
            )

            return df, encoding

        except UnicodeDecodeError:

            continue

    raise ValueError(
        f"CSV 인코딩 확인 실패: {file_path.name}"
    )


# ==========================================
# 5. Excel 파일 읽기
# ==========================================

def read_excel_file(file_path):

    # 모든 시트를 개별적으로 읽음

    sheets = pd.read_excel(
        file_path,
        sheet_name=None,
        engine="openpyxl",
        dtype=str,
        keep_default_na=False
    )

    return sheets


# ==========================================
# 6. JSON 파일 읽기
# ==========================================

def read_json_file(file_path):

    content = None
    used_encoding = None

    # JSON 인코딩 검사

    for encoding in ENCODINGS:

        try:

            with open(
                file_path,
                "r",
                encoding=encoding
            ) as f:

                content = json.load(f)

            used_encoding = encoding

            break

        except UnicodeDecodeError:

            continue

    if used_encoding is None:

        raise ValueError(
            f"JSON 인코딩 확인 실패: {file_path.name}"
        )

    # --------------------------------------
    # 유형 1. 리스트 형태 JSON
    # --------------------------------------

    if isinstance(content, list):

        records = content

    # --------------------------------------
    # 유형 2. 딕셔너리 형태 JSON
    # --------------------------------------

    elif isinstance(content, dict):

        possible_keys = [
            "data",
            "records",
            "items",
            "jobs",
            "job_postings",
            "results",
            "postings"
        ]

        matched_keys = [
            key
            for key in possible_keys
            if isinstance(content.get(key), list)
        ]

        if len(matched_keys) == 1:

            records = content[matched_keys[0]]

        elif len(matched_keys) > 1:

            raise ValueError(
                "JSON에 여러 데이터 목록이 존재합니다. "
                "사용할 목록을 확인해야 합니다."
            )

        else:

            # 단일 채용공고 객체인지 확인

            if any(
                isinstance(value, (dict, list))
                for value in content.values()
            ):

                raise ValueError(
                    "지원하지 않는 JSON 구조입니다. "
                    "데이터 구조 확인이 필요합니다."
                )

            records = [content]

    else:

        raise ValueError(
            "지원하지 않는 JSON 구조입니다."
        )

    # 각 데이터가 객체 형태인지 검사

    if not all(
        isinstance(record, dict)
        for record in records
    ):

        raise ValueError(
            "JSON 내부 데이터가 객체 형태가 아닙니다."
        )

    # 중첩된 딕셔너리 구조 펼치기

    df = pd.json_normalize(records)

    # 리스트 형태 데이터는 JSON 문자열로 보존

    for column in df.columns:

        df[column] = df[column].map(
            lambda value: json.dumps(
                value,
                ensure_ascii=False
            )
            if isinstance(value, (list, dict))
            else value
        )

    # 결측값은 빈 문자열로 변환

    df = df.fillna("").astype(str)

    return df, used_encoding


# ==========================================
# 7. 데이터셋 정보 생성
# ==========================================

def create_dataset(
    file_path,
    df,
    file_type,
    sheet_name=None,
    encoding=None
):

    return {

        "file_name": file_path.name,

        "file_path": str(file_path),

        "file_type": file_type,

        "sheet_name": sheet_name,

        "encoding": encoding,

        "row_count": len(df),

        "column_count": len(df.columns),

        "columns": df.columns.tolist(),

        "data": df

    }


# ==========================================
# 8. 파일 형식별 데이터 불러오기
# ==========================================

def load_file(file_path):

    file_path = Path(file_path)

    if not file_path.exists():

        raise FileNotFoundError(
            f"파일 없음: {file_path}"
        )

    extension = file_path.suffix.lower()

    datasets = []

    # CSV 파일

    if extension == ".csv":

        df, encoding = read_csv_file(file_path)

        datasets.append(
            create_dataset(
                file_path=file_path,
                df=df,
                file_type="CSV",
                encoding=encoding
            )
        )

    # Excel 파일

    elif extension in {".xlsx", ".xlsm"}:

        sheets = read_excel_file(file_path)

        for sheet_name, df in sheets.items():

            datasets.append(
                create_dataset(
                    file_path=file_path,
                    df=df,
                    file_type="EXCEL",
                    sheet_name=sheet_name
                )
            )

    # JSON 파일

    elif extension == ".json":

        df, encoding = read_json_file(file_path)

        datasets.append(
            create_dataset(
                file_path=file_path,
                df=df,
                file_type="JSON",
                encoding=encoding
            )
        )

    else:

        raise ValueError(
            f"지원하지 않는 파일 형식: {extension}"
        )

    return datasets


# ==========================================
# 9. 데이터셋 정보 출력
# ==========================================

def print_dataset_info(dataset):

    print("\n" + "-" * 60)

    print(f"파일명: {dataset['file_name']}")

    print(f"파일 형식: {dataset['file_type']}")

    if dataset["sheet_name"] is not None:

        print(f"시트명: {dataset['sheet_name']}")

    if dataset["encoding"] is not None:

        print(f"인코딩: {dataset['encoding']}")

    print(f"전체 행: {dataset['row_count']:,}건")

    print(f"전체 컬럼: {dataset['column_count']}개")

    print("\n[컬럼 목록]")

    for index, column in enumerate(
        dataset["columns"],
        start=1
    ):

        print(f"{index:02d}. {column}")

    if dataset["data"].empty:

        print("\n[경고] 비어 있는 데이터")

    else:

        print("\n[데이터 읽기 성공]")


# ==========================================
# 10. 신규 파일 전체 읽기
# ==========================================

def load_incoming_files():

    files = find_incoming_files()

    all_datasets = []

    errors = []

    print("=" * 60)
    print("KnowBoth V2 신규 파일 검사")
    print("=" * 60)

    print(f"\n신규 파일 폴더: {INCOMING_DIR}")

    print(f"발견된 파일: {len(files)}개")

    if not files:

        print("\n처리할 신규 파일이 없습니다.")

        return all_datasets, errors

    for file_path in files:

        print(f"\n파일 읽는 중: {file_path.name}")

        try:

            datasets = load_file(file_path)

            for dataset in datasets:

                print_dataset_info(dataset)

                all_datasets.append(dataset)

        except Exception as e:

            errors.append({

                "file_name": file_path.name,

                "file_path": str(file_path),

                "error_type": type(e).__name__,

                "error_message": str(e)

            })

            print(f"[오류] {file_path.name}")

            print(str(e))

    return all_datasets, errors


# ==========================================
# 11. 실행 결과 요약
# ==========================================

def main():

    datasets, errors = load_incoming_files()

    total_rows = sum(
        dataset["row_count"]
        for dataset in datasets
    )

    success_files = {
        dataset["file_path"]
        for dataset in datasets
    }

    empty_datasets = sum(
        dataset["data"].empty
        for dataset in datasets
    )

    print("\n" + "=" * 60)
    print("신규 파일 검사 결과")
    print("=" * 60)

    print(
        f"읽기 성공 파일: {len(success_files)}개"
    )

    print(
        f"데이터셋 수: {len(datasets)}개"
    )

    print(
        f"전체 데이터 행: {total_rows:,}건"
    )

    print(
        f"빈 데이터셋: {empty_datasets}개"
    )

    print(
        f"읽기 실패 파일: {len(errors)}개"
    )

    if errors:

        print("\n[오류 파일 목록]")

        for error in errors:

            print(
                f"- {error['file_name']}: "
                f"{error['error_message']}"
            )

    print("\n원본 파일 변경 없음")

    print("기존 데이터베이스 변경 없음")

    print("자동 직군 분류 미실시")

    print("신규 파일 검사 완료")


# ==========================================
# 12. 프로그램 실행
# ==========================================

if __name__ == "__main__":

    main()