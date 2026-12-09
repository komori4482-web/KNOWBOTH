import sys
import json
import subprocess
import hashlib
from pathlib import Path
from datetime import datetime
from collections import Counter

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from extraction.posting_extractor import analyze_posting
from extraction.result_validator import validate_result

PIPELINE_VERSION = "0.1.0"

DATA_DIR = ROOT_DIR / "data"
INCOMING_DIR = DATA_DIR / "incoming"
PROCESSED_DIR = DATA_DIR / "processed"
REVIEW_DIR = DATA_DIR / "review"

OUTPUT_DIR = PROCESSED_DIR / "pipeline"
PIPELINE_REVIEW_DIR = REVIEW_DIR / "pipeline"

# API 사용량 제한
MAX_API_CALLS = 3


# ============================================================
# 1. 공통 함수
# ============================================================

def save_json(path, data):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(path, "w", encoding="utf-8") as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )


def save_csv(path, records):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    pd.DataFrame(records).to_csv(
        path,
        index=False,
        encoding="utf-8-sig"
    )


def make_hash(text):

    return hashlib.sha256(
        text.strip().encode("utf-8")
    ).hexdigest()


# ============================================================
# 2. 기존 프로그램 순차 실행
# ============================================================

def run_script(relative_path):

    script = ROOT_DIR / relative_path

    if not script.exists():

        raise FileNotFoundError(script)

    print("\n" + "=" * 60)
    print("실행:", relative_path)
    print("=" * 60)

    subprocess.run(
        [sys.executable, str(script)],
        cwd=ROOT_DIR,
        check=True
    )


# ============================================================
# 3. 실행 결과 파일 확인
# ============================================================

def get_summary_files(folder):

    if not folder.exists():
        return set()

    return set(
        folder.rglob("*summary.json")
    )


def run_and_get_summary(script, folder):

    before = get_summary_files(folder)

    run_script(script)

    after = get_summary_files(folder)

    created = after - before

    if not created:
        return None, None

    latest = max(
        created,
        key=lambda path: path.stat().st_mtime_ns
    )

    with open(latest, "r", encoding="utf-8") as file:

        summary = json.load(file)

    return latest.parent, summary


# ============================================================
# 4. CSV 결과 읽기
# ============================================================

def read_csv_records(path):

    if not path.exists():
        return []

    try:

        df = pd.read_csv(
            path,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8-sig"
        )

    except pd.errors.EmptyDataError:

        return []

    return df.to_dict("records")


# ============================================================
# 5. 테스트 데이터 확인
# ============================================================

def is_test_data(row):

    if row.get("source") == "pipeline_test":
        return True

    if str(
        row.get("test_data", "")
    ).lower() in ["true", "1", "yes"]:

        return True

    try:

        original = json.loads(
            row.get("original_data_json") or "{}"
        )

        if not isinstance(original, dict):
            return True

        value = str(
            original.get("test_data", "")
        ).lower()

        if value in ["true", "1", "yes"]:
            return True

    except (ValueError, TypeError):

        # 원본 정보가 잘못된 경우 보수적으로 처리
        return True

    return False


# ============================================================
# 6. 분석 대상 안전 검사
# ============================================================

def check_candidate(row):

    if is_test_data(row):

        return False, "테스트 데이터"

    if row.get("prediction_error"):

        return False, "직군 분류 오류"

    if row.get("duplicate_status") != "new_posting":

        return False, "신규 공고가 아님"

    if row.get("batch_status") == "conflicting_content":

        return False, "동일 ID의 서로 다른 원문 존재"

    if str(
        row.get("batch_cross_id_duplicate", "")
    ).lower() in ["true", "1", "yes"]:

        return False, "다른 ID의 동일 원문 존재"

    if not row.get("raw_text", "").strip():

        return False, "공고 원문 누락"

    if row.get("classification_status") != "auto_candidate":

        return False, "직군 분류 검토 필요"

    return True, ""


# ============================================================
# 7. 신규 공고 상세 분석
# ============================================================

def analyze_candidates(
    records,
    output_folder,
    allow_api=False
):

    results = []
    review_records = []
    seen_hashes = set()

    api_calls = 0

    for index, row in enumerate(records, start=1):

        source = row.get("source")
        source_job_id = row.get("source_job_id")

        posting_id = f"{source}:{source_job_id}"

        print(
            f"\n[{index}/{len(records)}] "
            f"{posting_id}"
        )

        allowed, reason = check_candidate(row)

        if not allowed:

            review_records.append({
                **row,
                "pipeline_status": "review_required",
                "pipeline_reason": reason
            })

            print("분리:", reason)
            continue

        raw_text = row["raw_text"]

        content_hash = make_hash(raw_text)

        if content_hash in seen_hashes:

            review_records.append({
                **row,
                "pipeline_status": "review_required",
                "pipeline_reason": "실행 내 동일 원문 중복"
            })

            continue

        seen_hashes.add(content_hash)

        if not allow_api:

            review_records.append({
                **row,
                "pipeline_status": "api_waiting",
                "pipeline_reason": "API 호출 미허용"
            })

            continue

        if api_calls >= MAX_API_CALLS:

            review_records.append({
                **row,
                "pipeline_status": "api_waiting",
                "pipeline_reason": "이번 실행 API 호출 한도 도달"
            })

            continue

        try:

            api_calls += 1

            extracted = analyze_posting(raw_text)

            validated = validate_result(extracted)

            validated.update({
                "posting_id": posting_id,
                "title": row.get("title"),
                "source": source,
                "source_job_id": source_job_id,
                "content_hash": content_hash,
                "predicted_job_id": row.get(
                    "predicted_job_id"
                ),
                "prediction_confidence": row.get(
                    "prediction_confidence"
                ),
                "classification_status": row.get(
                    "classification_status"
                ),
                "token_usage": extracted.get(
                    "token_usage"
                ),
                "test_data": False,
                "is_confirmed": False,
                "db_save_allowed": False,
                "pipeline_version": PIPELINE_VERSION
            })

            result_name = (
                f"analysis_{index:05d}.json"
            )

            result_path = (
                output_folder / "analyses" / result_name
            )

            save_json(result_path, validated)

            results.append({
                "posting_id": posting_id,
                "title": row.get("title"),
                "predicted_job_id": row.get(
                    "predicted_job_id"
                ),
                "validation_status": validated[
                    "validation_status"
                ],
                "skill_count": len(
                    validated["skills"]
                ),
                "task_count": len(
                    validated["job_tasks"]
                ),
                "result_file": str(result_path),
                "database_saved": False
            })

            if validated["review_reasons"]:

                review_records.append({
                    **row,
                    "pipeline_status": "review_required",
                    "pipeline_reason": " / ".join(
                        validated["review_reasons"]
                    ),
                    "result_file": str(result_path)
                })

            print("상세 분석 완료")

        except Exception as error:

            review_records.append({
                **row,
                "pipeline_status": "analysis_error",
                "pipeline_reason": type(error).__name__
            })

            print(
                "분석 오류:",
                type(error).__name__
            )

    return results, review_records, api_calls


# ============================================================
# 8. 전체 파이프라인 실행
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 통합 자동 분석 파이프라인")
    print("=" * 60)

    run_id = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output_folder = OUTPUT_DIR / run_id

    review_folder = PIPELINE_REVIEW_DIR / run_id

    output_folder.mkdir(
        parents=True,
        exist_ok=True
    )

    review_folder.mkdir(
        parents=True,
        exist_ok=True
    )

    incoming_files = [
        path for path in INCOMING_DIR.iterdir()
        if path.is_file()
        and path.suffix.lower() in [
            ".csv", ".xlsx", ".xlsm", ".json"
        ]
        and not path.name.startswith(("~$", "."))
    ]

    if not incoming_files:

        print("입력 파일이 없습니다.")
        return

    print("\n[입력 파일]")

    for path in incoming_files:

        print("-", path.name)

    print("\n이번 실행은 통합 테스트입니다.")
    print("실제 DB에는 데이터를 저장하지 않습니다.")
    print("원본 파일도 이동하거나 삭제하지 않습니다.")

    # --------------------------------------------------------
    # 1. 컬럼 표준화
    # --------------------------------------------------------

    normalization_folder, normalization = (
        run_and_get_summary(
            "preprocessing/normalize_columns.py",
            PROCESSED_DIR / "normalized"
        )
    )

    if normalization is None:

        raise RuntimeError(
            "새로운 표준화 결과가 생성되지 않았습니다."
        )

    if normalization.get("error_count", 0):

        raise RuntimeError(
            "컬럼 표준화 오류가 존재합니다."
        )

    # --------------------------------------------------------
    # 2. 중복 검사
    # --------------------------------------------------------

    duplicate_folder, duplicates = (
        run_and_get_summary(
            "preprocessing/check_duplicates.py",
            PROCESSED_DIR / "duplicates"
        )
    )

    if duplicates is None:

        raise RuntimeError(
            "새로운 중복 검사 결과가 없습니다."
        )

    if duplicates.get("normalization_run_id") != (
        normalization.get("run_id")
    ):

        raise RuntimeError(
            "표준화 실행 ID 불일치"
        )

    duplicate_counts = duplicates.get(
        "status_counts", {}
    )

    candidate_count = (
        duplicate_counts.get("new_posting", 0)
        + duplicate_counts.get("changed_posting", 0)
    )

    relevance = {}
    predictions = {}
    records = []

    # --------------------------------------------------------
    # 3. AI 관련성 검사
    # --------------------------------------------------------

    if candidate_count > 0:

        relevance_folder, relevance = (
            run_and_get_summary(
                "classification/check_ai_relevance.py",
                PROCESSED_DIR / "ai_relevance"
            )
        )

        if relevance is None:

            raise RuntimeError(
                "새로운 AI 관련성 검사 결과가 없습니다."
            )

        if relevance.get("duplicate_run_id") != (
            duplicates.get("run_id")
        ):

            raise RuntimeError(
                "중복 검사 실행 ID 불일치"
            )

        ai_count = relevance.get(
            "status_counts", {}
        ).get("ai_related", 0)

        # ----------------------------------------------------
        # 4. 직군 자동 분류
        # ----------------------------------------------------

        if ai_count > 0:

            prediction_folder, predictions = (
                run_and_get_summary(
                    "classification/batch_predict.py",
                    PROCESSED_DIR / "batch_predictions"
                )
            )

            if predictions is None:

                raise RuntimeError(
                    "새로운 직군 분류 결과가 없습니다."
                )

            if predictions.get("relevance_run_id") != (
                relevance.get("run_id")
            ):

                raise RuntimeError(
                    "AI 관련성 검사 실행 ID 불일치"
                )

            records = read_csv_records(
                prediction_folder
                / "batch_prediction_results.csv"
            )

            if len(records) != predictions.get(
                "total_rows"
            ):

                raise RuntimeError(
                    "직군 분류 결과 행 수 불일치"
                )

    # --------------------------------------------------------
    # 5. 상세 분석 가능 대상 확인
    # --------------------------------------------------------

    eligible = [
        row for row in records
        if check_candidate(row)[0]
    ]

    print("\n[상세 분석 대상 확인]")
    print("직군 분류 결과:", len(records))
    print("API 분석 가능 후보:", len(eligible))

    allow_api = False

    if eligible:

        print(
            f"이번 실행 API 최대 호출: "
            f"{MAX_API_CALLS}회"
        )

        answer = input(
            "실제 공고를 Gemini API로 전송할까요? (y/n): "
        ).strip().lower()

        allow_api = answer == "y"

    # --------------------------------------------------------
    # 6. Gemini 분석 및 결과 검증
    # --------------------------------------------------------

    results, reviews, api_calls = analyze_candidates(
        records,
        output_folder,
        allow_api=allow_api
    )

    # --------------------------------------------------------
    # 7. 결과 저장
    # --------------------------------------------------------

    save_csv(
        output_folder / "analysis_results.csv",
        results
    )

    save_csv(
        review_folder / "review_required.csv",
        reviews
    )

    review_counts = dict(
        Counter(
            row["pipeline_status"]
            for row in reviews
        )
    )

    summary = {
        "run_id": run_id,
        "pipeline_version": PIPELINE_VERSION,
        "input_files": [
            path.name for path in incoming_files
        ],
        "normalization": normalization,
        "duplicates": duplicates,
        "ai_relevance": relevance,
        "classification": predictions,
        "eligible_count": len(eligible),
        "analysis_completed": len(results),
        "review_count": len(reviews),
        "review_status_counts": review_counts,
        "api_calls": api_calls,
        "database_modified": False,
        "automatically_confirmed": 0,
        "source_files_deleted": 0,
        "finished_at": datetime.now().isoformat()
    }

    save_json(
        output_folder / "pipeline_summary.json",
        summary
    )

    # --------------------------------------------------------
    # 8. 최종 출력
    # --------------------------------------------------------

    print("\n" + "=" * 60)
    print("KnowBoth V2 통합 분석 결과")
    print("=" * 60)

    print("입력 파일:", len(incoming_files))

    print(
        "전체 입력 행:",
        normalization.get("total_rows")
    )

    print(
        "중복 검사 결과:",
        duplicate_counts
    )

    print(
        "AI 관련성 결과:",
        relevance.get("status_counts", {})
    )

    print(
        "직군 분류 결과:",
        predictions.get("status_counts", {})
    )

    print("상세 분석 가능 후보:", len(eligible))
    print("상세 분석 완료:", len(results))
    print("최종 단계 검토·대기:", len(reviews))
    print("Gemini API 호출:", api_calls)

    print("\n결과 저장:", output_folder)
    print("검토 대상 저장:", review_folder)

    print("\n자동 확정 없음")
    print("원본 파일 삭제 없음")
    print("실제 DB 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()