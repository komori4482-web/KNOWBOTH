import sys
import json
import subprocess
import argparse
from pathlib import Path
from datetime import datetime
from collections import Counter

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from services.ingestion_service import (
    load_latest_predictions,
    separate_candidates,
    ingest_posting,
    get_analysis_counts
)

from services.analysis_repository import DB_PATH

from services.classification_review_service import (
    get_pending_classifications
)

from services.posting_repository import (
    get_pending_postings
)


PIPELINE_VERSION = "1.0.0"

OUTPUT_DIR = (
    ROOT_DIR / "data" / "processed" / "ingestion"
)

REVIEW_DIR = (
    ROOT_DIR / "data" / "review" / "ingestion"
)


# ============================================================
# 1. 실행 인자 설정
# ============================================================

def parse_args():

    parser = argparse.ArgumentParser(
        description="KnowBoth V2 자동 분석 및 DB 등록"
    )

    parser.add_argument(
        "--commit",
        action="store_true",
        help="실제 DB 등록 허용"
    )

    parser.add_argument(
        "--api",
        action="store_true",
        help="Gemini 상세 분석 허용"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=1,
        help="최대 등록 및 분석 공고 수"
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit은 1 이상이어야 합니다.")

    if args.api and not args.commit:
        parser.error("--api는 --commit과 함께 사용하세요.")

    return args


# ============================================================
# 2. 결과 파일 저장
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
            indent=2,
            allow_nan=False
        )


# ============================================================
# 3. 기존 전처리 및 분류 파이프라인 실행
# ============================================================

def get_prediction_files():

    directory = (
        ROOT_DIR
        / "data"
        / "processed"
        / "batch_predictions"
    )

    return {
        path.resolve(): path.stat().st_mtime_ns
        for path in directory.rglob(
            "batch_prediction_results.csv"
        )
    }


def run_classification_pipeline():

    scripts = [
        "preprocessing/normalize_columns.py",
        "preprocessing/check_duplicates.py",
        "classification/check_ai_relevance.py",
        "classification/batch_predict.py"
    ]

    before = get_prediction_files()

    for script in scripts:

        path = ROOT_DIR / script

        if not path.exists():

            raise FileNotFoundError(
                f"실행 파일 없음: {script}"
            )

        print("\n" + "=" * 60)
        print("실행:", script)
        print("=" * 60)

        subprocess.run(
            [sys.executable, str(path)],
            cwd=ROOT_DIR,
            check=True
        )

    after = get_prediction_files()

    new_files = {
        path
        for path, modified in after.items()
        if before.get(path) != modified
    }

    if not new_files:

        raise RuntimeError(
            "이번 실행에서 새로운 분류 결과가 "
            "생성되지 않았습니다. "
            "이전 결과 재사용을 방지하기 위해 중단합니다."
        )

    prediction_file, records = load_latest_predictions()

    if prediction_file.resolve() not in new_files:

        raise RuntimeError(
            "이전 분류 결과 사용 감지"
        )

    return prediction_file, records


# ============================================================
# 4. 실제 DB 등록 전 사용자 확인
# ============================================================

def confirm_execution(args, candidates):

    print("\n[실제 DB 작업 확인]")
    print("등록 가능 후보:", len(candidates))
    print("최대 처리 공고:", args.limit)
    print("Gemini API 사용:", args.api)

    if args.api:

        print(
            "공고 원문이 Gemini API로 전송됩니다."
        )

    answer = input(
        "실제 DB 작업을 진행할까요? (y/n): "
    ).strip().lower()

    return answer == "y"


# ============================================================
# 5. 신규 공고 등록 및 상세 분석
# ============================================================

def process_candidates(candidates, args):

    results = []

    for index, row in enumerate(
        candidates[:args.limit],
        start=1
    ):

        posting_id = (
            f"{row['source']}:{row['source_job_id']}"
        )

        print("\n" + "-" * 60)
        print(f"[{index}] {posting_id}")
        print("제목:", row.get("title"))
        print("-" * 60)

        try:

            result = ingest_posting(
                row,
                allow_api=args.api,
                db_path=DB_PATH
            )

        except Exception as error:

            result = {
                "posting_id": posting_id,
                "status": "processing_error",
                "error_type": type(error).__name__,
                "is_confirmed": False
            }

        results.append(result)

        print(
            "처리 상태:",
            result.get("status")
        )

    return results


# ============================================================
# 6. 전체 실행
# ============================================================

def main():

    args = parse_args()

    run_id = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output_path = OUTPUT_DIR / run_id
    review_path = REVIEW_DIR / run_id

    print("=" * 60)
    print("KnowBoth V2 신규 공고 자동 분석 시스템")
    print("=" * 60)

    print("실행 ID:", run_id)
    print("파이프라인 버전:", PIPELINE_VERSION)
    print("실제 DB 등록 허용:", args.commit)
    print("Gemini API 사용 허용:", args.api)

    before = get_analysis_counts(DB_PATH)

    print("\n[실제 DB 초기 상태]")
    print(before)

    # --------------------------------------------------------
    # 파일 입력부터 직군 분류까지 실행
    # --------------------------------------------------------

    prediction_file, records = (
        run_classification_pipeline()
    )

    # --------------------------------------------------------
    # 등록 가능 후보와 검토 대상 분리
    # --------------------------------------------------------

    candidates, reviews = separate_candidates(records)

    print("\n[신규 공고 등록 후보]")
    print("전체 직군 분류 결과:", len(records))
    print("등록 가능 후보:", len(candidates))
    print("등록 제외 및 검토:", len(reviews))

    for review in reviews:

        print(
            "-",
            review.get("title"),
            "|",
            review.get("reason")
        )

    # --------------------------------------------------------
    # 실제 DB 등록
    # --------------------------------------------------------

    results = []
    execution_approved = False

    if not args.commit:

        print("\n[안전 테스트 모드]")
        print("실제 DB 등록 없음")
        print("Gemini API 호출 없음")

    elif not candidates:

        print("\n등록 가능한 신규 공고가 없습니다.")

    else:

        execution_approved = confirm_execution(
            args,
            candidates
        )

        if execution_approved:

            results = process_candidates(
                candidates,
                args
            )

        else:

            print("사용자가 실제 DB 작업을 취소했습니다.")

    # --------------------------------------------------------
    # 검토 대기 목록 조회
    # --------------------------------------------------------

    pending_postings = get_pending_postings(DB_PATH)

    pending_classifications = (
        get_pending_classifications(DB_PATH)
    )

    after = get_analysis_counts(DB_PATH)

    if not execution_approved:

        assert before == after, (
            "안전 모드에서 DB 행 수 변경 감지"
        )

    status_counts = dict(
        Counter(
            result.get("status", "unknown")
            for result in results
        )
    )

    summary = {
        "run_id": run_id,
        "pipeline_version": PIPELINE_VERSION,
        "prediction_file": str(prediction_file),
        "prediction_count": len(records),
        "registration_candidates": len(candidates),
        "review_count": len(reviews),
        "processed_count": len(results),
        "processing_status_counts": status_counts,
        "commit_requested": args.commit,
        "api_requested": args.api,
        "execution_approved": execution_approved,
        "pending_postings": len(pending_postings),
        "pending_classifications": len(
            pending_classifications
        ),
        "automatically_confirmed": 0,
        "database_counts_before": before,
        "database_counts_after": after,
        "database_row_counts_changed": before != after
    }

    # --------------------------------------------------------
    # 실행 결과 저장
    # --------------------------------------------------------

    save_json(
        output_path / "summary.json",
        summary
    )

    save_json(
        output_path / "processing_results.json",
        results
    )

    save_json(
        review_path / "registration_reviews.json",
        reviews
    )

    save_json(
        review_path / "pending_classifications.json",
        pending_classifications
    )

    save_json(
        review_path / "pending_postings.json",
        pending_postings
    )

    # --------------------------------------------------------
    # 최종 결과 출력
    # --------------------------------------------------------

    print("\n" + "=" * 60)
    print("KnowBoth V2 자동 분석 최종 결과")
    print("=" * 60)

    print("직군 분류 결과:", len(records))
    print("신규 등록 가능 후보:", len(candidates))
    print("등록 제외 및 검토:", len(reviews))
    print("실제 처리 공고:", len(results))
    print("처리 상태:", status_counts)

    print(
        "분석 대기 공고:",
        len(pending_postings)
    )

    print(
        "직군 검토 대기:",
        len(pending_classifications)
    )

    print("\n[실제 DB 최종 상태]")
    print(after)

    print("\n결과 저장:", output_path)
    print("검토 대상 저장:", review_path)

    print("\n자동 확정 없음")
    print("원본 파일 삭제 없음")

    if not execution_approved:

        print("실제 DB 등록 미실시")
        print("Gemini API 호출 없음")

    print("=" * 60)
    print("자동 분석 시스템 실행 완료")
    print("=" * 60)


if __name__ == "__main__":
    main()