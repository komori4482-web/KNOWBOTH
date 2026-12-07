import sys
import json
import pandas as pd

from pathlib import Path
from datetime import datetime
from collections import Counter


# ==========================================
# 1. 프로젝트 경로 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT_DIR))

from classification.predict_job import predict_job


RELEVANCE_DIR = (
    ROOT_DIR / "data" / "processed" / "ai_relevance"
)

OUTPUT_DIR = (
    ROOT_DIR / "data" / "processed" / "batch_predictions"
)

REVIEW_DIR = (
    ROOT_DIR / "data" / "review" / "classification"
)


# ==========================================
# 2. 가상 테스트 예상 직군
# ==========================================

EXPECTED_JOBS = {

    "TEST-001": "JOB-01",
    "TEST-002": "JOB-02",
    "TEST-003": "JOB-03",
    "TEST-004": "JOB-04",
    "TEST-005": "JOB-05"

}


# ==========================================
# 3. 최근 AI 관련성 검사 결과 불러오기
# ==========================================

def load_candidates():

    summaries = list(
        RELEVANCE_DIR.rglob(
            "ai_relevance_summary.json"
        )
    )

    if not summaries:

        raise FileNotFoundError(
            "AI 관련성 검사 결과가 없습니다."
        )

    latest = max(
        summaries,
        key=lambda p: p.stat().st_mtime
    )

    summary = json.loads(
        latest.read_text(encoding="utf-8")
    )

    file_path = latest.parent / "ai_related.csv"

    if not file_path.exists():

        raise FileNotFoundError(file_path)

    df = pd.read_csv(

        file_path,

        dtype=str,

        keep_default_na=False,

        encoding="utf-8-sig"

    )

    expected_count = summary[
        "status_counts"
    ].get("ai_related", 0)

    if len(df) != expected_count:

        raise ValueError(
            "AI 관련성 검사 결과 건수 불일치"
        )

    return df, summary["run_id"]


# ==========================================
# 4. 테스트 데이터 확인
# ==========================================

def is_test_data(row):

    if row["source"] == "pipeline_test":

        return True

    try:

        original = json.loads(
            row["original_data_json"]
        )

        value = str(
            original.get("test_data", "")
        ).lower().strip()

        return value in {
            "true", "1", "yes"
        }

    except (ValueError, KeyError, TypeError):

        # 원본 정보가 불명확하면 안전하게
        # 테스트 또는 검토 대상으로 취급

        return True


# ==========================================
# 5. 개별 공고 직군 분류
# ==========================================

def classify_posting(row):

    result = predict_job(

        row["title"],

        row["raw_text"]

    )

    test_data = is_test_data(row)

    expected_job_id = ""

    if (
        test_data
        and row["source"] == "pipeline_test"
    ):

        expected_job_id = EXPECTED_JOBS.get(
            row["source_job_id"],
            ""
        )

    test_correct = ""

    if expected_job_id:

        test_correct = (

            expected_job_id
            == result["predicted_job_id"]

        )

    return {

        "predicted_job_id":
            result["predicted_job_id"],

        "predicted_job_name":
            result["predicted_job_name"],

        "prediction_confidence":
            result["confidence"],

        "second_job_id":
            result["second_job_id"],

        "second_job_name":
            result["second_job_name"],

        "second_confidence":
            result["second_confidence"],

        "confidence_margin":
            result["confidence_margin"],

        "classification_status":
            result["classification_status"],

        "classification_status_name":
            result["classification_status_name"],

        "job_probabilities_json": json.dumps(

            result["probabilities"],

            ensure_ascii=False

        ),

        "model_version":
            result["model_version"],

        "threshold_version":
            result["threshold_version"],

        "expected_job_id":
            expected_job_id,

        "test_correct":
            test_correct,

        "test_data":
            test_data,

        "review_required":
            True,

        "is_confirmed":
            False,

        "db_save_allowed":
            False,

        "prediction_error":
            ""

    }


# ==========================================
# 6. 전체 직군 일괄 분류
# ==========================================

def main():

    print("=" * 60)

    print("KnowBoth V2 신규 공고 직군 일괄 분류")

    print("=" * 60)

    df, relevance_run_id = load_candidates()

    print(f"AI 관련성 검사 ID: {relevance_run_id}")

    print(f"분류 대상: {len(df):,}행")

    if df.empty:

        print("직군 분류 대상이 없습니다.")

        return

    results = []

    for index, row in df.iterrows():

        print(
            f"\n[{index + 1}/{len(df)}] "
            f"{row['title']}"
        )

        try:

            result = classify_posting(row)

            results.append(result)

            print(

                "예측 직군: "

                + result["predicted_job_name"]

            )

            print(

                "예측 확률: "

                f"{result['prediction_confidence']:.2%}"

            )

            print(

                "분류 상태: "

                + result["classification_status_name"]

            )

        except Exception as e:

            results.append({

                "classification_status":
                    "prediction_error",

                "prediction_error":
                    str(e),

                "test_data":
                    is_test_data(row),

                "review_required":
                    True,

                "is_confirmed":
                    False,

                "db_save_allowed":
                    False

            })

            print(f"[분류 오류] {e}")

    # --------------------------------------
    # 원본 데이터와 예측 결과 결합
    # --------------------------------------

    result_df = pd.concat(

        [

            df.reset_index(drop=True),

            pd.DataFrame(results)

        ],

        axis=1

    )

    if len(result_df) != len(df):

        raise ValueError(
            "분류 전후 데이터 건수 불일치"
        )

    # --------------------------------------
    # 실행별 저장 폴더 생성
    # --------------------------------------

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

    # --------------------------------------
    # 전체 분류 결과 저장
    # --------------------------------------

    result_df.to_csv(

        output_dir / "batch_prediction_results.csv",

        index=False,

        encoding="utf-8-sig"

    )

    status_names = {

        "auto_candidate": "자동 분류 후보",

        "semi_auto": "반자동 분류 후보",

        "manual_review": "수동 검토 대상",

        "prediction_error": "분류 오류"

    }

    counts = Counter(
        result_df["classification_status"]
    )

    print("\n" + "=" * 60)

    print("전체 직군 분류 결과")

    print("=" * 60)

    for status, name in status_names.items():

        subset = result_df[

            result_df["classification_status"]
            == status

        ]

        target_dir = (

            output_dir

            if status == "auto_candidate"

            else review_dir

        )

        subset.to_csv(

            target_dir / f"{status}.csv",

            index=False,

            encoding="utf-8-sig"

        )

        print(f"{name}: {len(subset):,}행")

    # --------------------------------------
    # 직군별 분류 결과
    # --------------------------------------

    print("\n[직군별 예측 결과]")

    if "predicted_job_name" in result_df.columns:

        job_counts = result_df[
            "predicted_job_name"
        ].value_counts()

        for job_name, count in job_counts.items():

            print(f"{job_name}: {count}행")

    else:

        print("성공한 직군 분류 없음")

    # --------------------------------------
    # 가상 테스트 검증
    # --------------------------------------

    test_count = 0

    test_correct = 0

    if "expected_job_id" in result_df.columns:

        test_df = result_df[

            result_df["expected_job_id"]
            .fillna("") != ""

        ].copy()

        test_count = len(test_df)

        if test_count:

            test_correct = int(

                (test_df["test_correct"] == True).sum()

            )

            test_df.to_csv(

                output_dir / "test_evaluation.csv",

                index=False,

                encoding="utf-8-sig"

            )

            print("\n[가상 테스트 검증]")

            print(f"테스트 대상: {test_count}건")

            print(f"예상 직군 일치: {test_correct}건")

            print(

                "예상 직군 일치율: "

                f"{test_correct / test_count:.2%}"

            )

    # --------------------------------------
    # 실행 결과 요약 저장
    # --------------------------------------

    summary = {

        "run_id": run_id,

        "relevance_run_id": relevance_run_id,

        "total_rows": len(result_df),

        "status_counts": dict(counts),

        "test_count": test_count,

        "test_correct": test_correct,

        "prediction_error_count":
            counts["prediction_error"],

        "database_modified": False,

        "model_modified": False,

        "automatically_confirmed": 0,

        "database_saved_rows": 0

    }

    with open(

        output_dir / "batch_prediction_summary.json",

        "w",

        encoding="utf-8"

    ) as f:

        json.dump(

            summary,

            f,

            ensure_ascii=False,

            indent=4

        )

    print(f"\n결과 저장 경로: {output_dir}")

    print(f"검토 대상 경로: {review_dir}")

    print("\n기존 DB 변경 없음")

    print("기존 학습 모델 변경 없음")

    print("자동 확정 및 DB 저장 미실시")

    print("직군 일괄 분류 완료")


if __name__ == "__main__":

    main()