import sys
import re
import json
import pandas as pd

from pathlib import Path
from datetime import datetime


# ==========================================
# 1. 프로젝트 경로 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT_DIR))

from pipeline.file_loader import load_incoming_files


OUTPUT_DIR = (
    ROOT_DIR / "data" / "processed" / "normalized"
)

REVIEW_DIR = (
    ROOT_DIR / "data" / "review" / "normalization"
)


# ==========================================
# 2. 표준 컬럼 및 동의어 사전
# ==========================================

COLUMN_ALIASES = {

    "source": [
        "source",
        "data_source",
        "출처",
        "수집처",
        "채용사이트"
    ],

    "source_job_id": [
        "original_job_id",
        "source_job_id",
        "posting_id",
        "job_id",
        "공고ID",
        "공고번호",
        "채용공고ID"
    ],

    "title": [
        "title",
        "job_title",
        "posting_title",
        "공고명",
        "채용공고명",
        "채용제목",
        "제목"
    ],

    "company": [
        "company",
        "company_name",
        "기업명",
        "회사명"
    ],

    "location": [
        "location",
        "job_location",
        "근무지역",
        "근무지",
        "지역"
    ],

    "country": [
        "country",
        "국가"
    ],

    "city": [
        "city",
        "도시"
    ],

    "industry": [
        "industry",
        "산업",
        "업종"
    ],

    "raw_text": [
        "raw_text",
        "job_description",
        "description",
        "job_content",
        "공고본문",
        "업무내용",
        "채용내용",
        "상세내용"
    ],

    "experience_level": [
        "experience_level",
        "career",
        "experience",
        "경력",
        "경력조건"
    ],

    "years_of_experience": [
        "years_of_experience",
        "experience_years",
        "경력연수",
        "요구경력"
    ],

    "education_required": [
        "education_required",
        "education",
        "학력",
        "요구학력"
    ],

    "required_skills": [
        "required_skills",
        "final_techs",
        "skills",
        "tech_stack",
        "요구기술",
        "기술스택",
        "보유기술"
    ],

    "hard_skills": [
        "hard_skills",
        "hard_skill",
        "하드스킬"
    ],

    "soft_skills": [
        "soft_skills",
        "soft_skill",
        "소프트스킬"
    ],

    "preferences": [
        "preferences",
        "preferred_qualifications",
        "우대사항"
    ],

    "culture_keywords": [
        "culture_keywords",
        "기업문화"
    ],

    "salary_min": [
        "salary_min",
        "최소연봉",
        "연봉최소"
    ],

    "salary_max": [
        "salary_max",
        "최대연봉",
        "연봉최대"
    ],

    "currency": [
        "currency",
        "통화"
    ],

    "posted_date": [
        "posted_date",
        "posting_date",
        "등록일",
        "공고등록일"
    ],

    "original_job_category": [
        "knowboth_job_id",
        "job_category",
        "직군",
        "직무분류"
    ],

    "sub_field": [
        "sub_field",
        "job_subcategory",
        "세부직무",
        "세부분야"
    ],

    "source_record_id": [
        "record_id",
        "source_record_id",
        "레코드ID"
    ],

    "matched_tasks": [
        "matched_tasks",
        "직무행동"
    ],

    "matched_techs": [
        "matched_techs",
        "매칭기술"
    ],

    "classification_reason": [
        "classification_reason",
        "분류근거"
    ]
}


# ==========================================
# 3. 컬럼명 비교용 정규화
# ==========================================

def normalize_column_name(name):

    name = str(name).strip().lower()

    # 공백, 밑줄, 하이픈 제거

    name = re.sub(
        r"[\s_\-]+",
        "",
        name
    )

    return name


# ==========================================
# 4. 데이터 값 정리
# ==========================================

def normalize_value(value):

    if value is None:
        return ""

    if isinstance(value, (list, dict)):

        return json.dumps(
            value,
            ensure_ascii=False
        )

    if pd.isna(value):
        return ""

    return str(value).strip()


# ==========================================
# 5. 컬럼 자동 매핑
# ==========================================

def detect_column_mapping(df):

    lookup = {}

    for column in df.columns:

        normalized = normalize_column_name(
            column
        )

        lookup.setdefault(
            normalized,
            []
        ).append(column)

    mapping = {}

    ambiguous_columns = {}

    for standard_name, aliases in (
        COLUMN_ALIASES.items()
    ):

        matched_columns = []

        for alias in aliases:

            normalized_alias = (
                normalize_column_name(alias)
            )

            for column in lookup.get(
                normalized_alias,
                []
            ):

                if column not in matched_columns:

                    matched_columns.append(column)

        mapping[standard_name] = matched_columns

        if len(matched_columns) > 1:

            ambiguous_columns[standard_name] = (
                matched_columns
            )

    return mapping, ambiguous_columns


# ==========================================
# 6. 데이터셋 표준화
# ==========================================

def normalize_dataset(dataset):

    df = dataset["data"].copy()

    mapping, ambiguous_columns = (
        detect_column_mapping(df)
    )

    normalized_df = pd.DataFrame(
        index=df.index
    )

    # 각 행의 매핑 충돌 기록

    conflicts = [
        []
        for _ in range(len(df))
    ]

    # 표준 컬럼 생성

    for standard_name, source_columns in (
        mapping.items()
    ):

        normalized_df[standard_name] = ""

        if not source_columns:
            continue

        # 사전에 정의된 우선순위에 따라
        # 첫 번째 비어 있지 않은 값을 사용

        for source_column in source_columns:

            values = df[source_column].map(
                normalize_value
            )

            current = normalized_df[
                standard_name
            ]

            conflict_mask = (

                (current != "")

                & (values != "")

                & (current != values)

            )

            # 원본 값이 서로 다른 경우 기록

            for position, has_conflict in enumerate(
                conflict_mask
            ):

                if has_conflict:

                    if standard_name not in (
                        conflicts[position]
                    ):

                        conflicts[position].append(
                            standard_name
                        )

            # 기존 값이 없는 경우만 채움

            normalized_df[standard_name] = (
                current.mask(
                    current == "",
                    values
                )
            )

    # --------------------------------------
    # 원본 데이터 및 출처 정보 보존
    # --------------------------------------

    normalized_df["source_file"] = (
        dataset["file_name"]
    )

    normalized_df["source_sheet"] = (
        dataset["sheet_name"] or ""
    )

    normalized_df["source_row_number"] = range(
        1,
        len(df) + 1
    )

    normalized_df["original_data_json"] = [

        json.dumps(
            {
                str(key): normalize_value(value)
                for key, value in row.items()
            },
            ensure_ascii=False
        )

        for row in df.to_dict(
            orient="records"
        )

    ]

    normalized_df["mapping_conflicts"] = [

        json.dumps(
            item,
            ensure_ascii=False
        )

        for item in conflicts

    ]

    # --------------------------------------
    # 필수 데이터 검사
    # --------------------------------------

    statuses = []

    review_reasons = []

    for position, (_, row) in enumerate(
        normalized_df.iterrows()
    ):

        reasons = []

        if not row["source"]:

            reasons.append("출처 누락")

        if not row["source_job_id"]:

            reasons.append("공고 ID 누락")

        if not row["raw_text"]:

            reasons.append("공고 본문 누락")

        # 제목이 없더라도 본문이 있으면
        # 이후 분석 단계로 전달

        if not row["title"]:

            normalized_df.at[
                row.name,
                "title"
            ] = "[제목 미등록]"

        # original_job_id와 job_id는
        # 서로 다른 의미일 수 있으므로
        # 값 차이만으로 오류 처리하지 않음

        critical_conflicts = [

            field

            for field in conflicts[position]

            if field in {

                "source",
                "title",
                "raw_text"

            }

        ]

        if critical_conflicts:

            reasons.append(

                "주요 컬럼 값 충돌: "

                + ", ".join(
                    critical_conflicts
                )

            )

        if reasons:

            statuses.append(
                "review_required"
            )

        else:

            statuses.append(
                "normalized"
            )

        review_reasons.append(
            "; ".join(reasons)
        )

    normalized_df["normalization_status"] = (
        statuses
    )

    normalized_df["review_reason"] = (
        review_reasons
    )

    # 매핑되지 않은 원본 컬럼 확인

    used_columns = {

        column

        for columns in mapping.values()

        for column in columns

    }

    unmapped_columns = [

        column

        for column in df.columns

        if column not in used_columns

    ]

    report = {

        "file_name": dataset["file_name"],

        "sheet_name": dataset["sheet_name"],

        "original_rows": len(df),

        "original_columns": len(df.columns),

        "normalized_columns": len(
            normalized_df.columns
        ),

        "column_mapping": mapping,

        "ambiguous_columns": (
            ambiguous_columns
        ),

        "unmapped_columns": (
            unmapped_columns
        ),

        "normalized_count": int(

            (
                normalized_df[
                    "normalization_status"
                ] == "normalized"
            ).sum()

        ),

        "review_count": int(

            (
                normalized_df[
                    "normalization_status"
                ] == "review_required"
            ).sum()

        ),

        "missing_title_count": int(

            (
                normalized_df["title"]
                == "[제목 미등록]"
            ).sum()

        )

    }

    return normalized_df, report


# ==========================================
# 7. 표준화 결과 저장
# ==========================================

def save_normalized_results(
    df,
    report,
    output_dir,
    review_dir,
    dataset_number
):

    file_stem = Path(
        report["file_name"]
    ).stem

    sheet_name = (
        report["sheet_name"] or "data"
    )

    safe_name = re.sub(

        r'[<>:"/\\|?*]',

        "_",

        f"{file_stem}_{sheet_name}"

    )

    safe_name = (
        f"{dataset_number:03d}_{safe_name}"
    )

    normal_df = df[

        df["normalization_status"]
        == "normalized"

    ].copy()

    review_df = df[

        df["normalization_status"]
        == "review_required"

    ].copy()

    normal_path = (

        output_dir

        / f"{safe_name}_normalized.csv"

    )

    review_path = (

        review_dir

        / f"{safe_name}_review.csv"

    )

    report_path = (

        output_dir

        / f"{safe_name}_mapping.json"

    )

    normal_df.to_csv(

        normal_path,

        index=False,

        encoding="utf-8-sig"

    )

    review_df.to_csv(

        review_path,

        index=False,

        encoding="utf-8-sig"

    )

    with open(

        report_path,

        "w",

        encoding="utf-8"

    ) as f:

        json.dump(

            report,

            f,

            ensure_ascii=False,

            indent=4

        )

    return normal_path, review_path


# ==========================================
# 8. 매핑 결과 출력
# ==========================================

def print_mapping_report(report):

    print("\n" + "=" * 60)

    print(
        f"파일: {report['file_name']}"
    )

    print("=" * 60)

    print("\n[자동 컬럼 매핑]")

    for standard_name, source_columns in (
        report["column_mapping"].items()
    ):

        if source_columns:

            print(

                f"{standard_name}: "

                + ", ".join(source_columns)

            )

    print("\n[매핑되지 않은 원본 컬럼]")

    if report["unmapped_columns"]:

        for column in report[
            "unmapped_columns"
        ]:

            print(f"- {column}")

    else:

        print("없음")

    print("\n[처리 결과]")

    print(
        f"원본 데이터: "
        f"{report['original_rows']:,}건"
    )

    print(
        f"표준화 완료: "
        f"{report['normalized_count']:,}건"
    )

    print(
        f"검토 대상: "
        f"{report['review_count']:,}건"
    )

    print(
        f"제목 누락: "
        f"{report['missing_title_count']:,}건"
    )


# ==========================================
# 9. 전체 신규 데이터 표준화
# ==========================================

def main():

    datasets, errors = (
        load_incoming_files()
    )

    if not datasets:

        print("\n표준화할 데이터가 없습니다.")

        return

    run_id = datetime.now().strftime(

        "%Y%m%d_%H%M%S_%f"

    )

    output_dir = OUTPUT_DIR / run_id

    review_dir = REVIEW_DIR / run_id

    output_dir.mkdir(

        parents=True,

        exist_ok=False

    )

    review_dir.mkdir(

        parents=True,

        exist_ok=False

    )

    reports = []

    total_rows = 0

    total_normalized = 0

    total_review = 0

    total_missing_title = 0

    for dataset_number, dataset in enumerate(
        datasets,
        start=1
    ):

        try:

            normalized_df, report = (
                normalize_dataset(dataset)
            )

            save_normalized_results(

                normalized_df,

                report,

                output_dir,

                review_dir,

                dataset_number

            )

            print_mapping_report(report)

            reports.append(report)

            total_rows += report[
                "original_rows"
            ]

            total_normalized += report[
                "normalized_count"
            ]

            total_review += report[
                "review_count"
            ]

            total_missing_title += report[
                "missing_title_count"
            ]

        except Exception as e:

            errors.append({

                "file_name": dataset[
                    "file_name"
                ],

                "sheet_name": dataset[
                    "sheet_name"
                ],

                "error_type": type(e).__name__,

                "error_message": str(e)

            })

            print(

                f"[표준화 오류] "

                f"{dataset['file_name']}: {e}"

            )

    # 데이터 건수 검증

    if total_rows != (
        total_normalized + total_review
    ):

        raise ValueError(
            "표준화 전후 데이터 건수 불일치"
        )

    summary = {

        "run_id": run_id,

        "total_datasets": len(datasets),

        "successful_datasets": len(reports),

        "total_rows": total_rows,

        "normalized_count": total_normalized,

        "review_count": total_review,

        "missing_title_count": (
            total_missing_title
        ),

        "error_count": len(errors),

        "reports": reports,

        "errors": errors

    }

    with open(

        output_dir / "normalization_summary.json",

        "w",

        encoding="utf-8"

    ) as f:

        json.dump(

            summary,

            f,

            ensure_ascii=False,

            indent=4

        )

    print("\n" + "=" * 60)

    print("전체 컬럼 표준화 결과")

    print("=" * 60)

    print(
        f"전체 데이터셋: {len(datasets)}개"
    )

    print(
        f"처리 성공 데이터셋: {len(reports)}개"
    )

    print(
        f"처리 성공 데이터 행: {total_rows:,}건"
    )

    print(
        f"표준화 완료: {total_normalized:,}건"
    )

    print(
        f"검토 대상: {total_review:,}건"
    )

    print(
        f"제목 누락: {total_missing_title:,}건"
    )

    print(
        f"처리 오류: {len(errors)}건"
    )

    print(
        f"\n결과 저장 경로: {output_dir}"
    )

    print(
        f"검토 대상 경로: {review_dir}"
    )

    print("\n원본 파일 변경 없음")

    print("기존 데이터베이스 변경 없음")

    print("중복 데이터 제거 미실시")

    print("자동 직군 분류 미실시")

    print("컬럼 표준화 작업 완료")


# ==========================================
# 10. 프로그램 실행
# ==========================================

if __name__ == "__main__":

    main()