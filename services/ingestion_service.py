import sys
import json
import tempfile
from pathlib import Path
from collections import Counter

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from services.analysis_repository import (
    DB_PATH,
    connect_db,
    copy_database,
    get_posting,
    build_analysis_context,
    find_existing_analysis,
    save_analysis
)

from services.posting_repository import (
    register_new_posting,
    validate_posting,
    get_counts
)

from services.posting_analysis_service import (
    analyze_existing_posting
)

INGESTION_VERSION = "0.1.0"

PREDICTION_DIR = (
    ROOT_DIR / "data" / "processed" / "batch_predictions"
)

# ============================================================
# 1. 직군 분류 결과 읽기
# ============================================================

def load_latest_predictions():

    files = list(
        PREDICTION_DIR.rglob(
            "batch_prediction_results.csv"
        )
    )

    if not files:
        raise FileNotFoundError(
            "직군 분류 결과 파일이 없습니다."
        )

    latest = max(
        files,
        key=lambda path: path.stat().st_mtime_ns
    )

    df = pd.read_csv(
        latest,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig"
    )

    return latest, df.to_dict("records")


# ============================================================
# 2. 등록 가능 공고 분리
# ============================================================

def separate_candidates(records):

    candidates = []
    reviews = []

    for row in records:

        try:

            validate_posting(
                row,
                test_data=False
            )

            candidates.append(row)

        except (ValueError, TypeError) as error:

            reviews.append({
                "source": row.get("source"),
                "source_job_id": row.get("source_job_id"),
                "title": row.get("title"),
                "reason": str(error)
            })

    return candidates, reviews


# ============================================================
# 3. 분석 대기 공고 조회
# ============================================================

def get_analysis_waiting(db_path=DB_PATH):

    conn = connect_db(db_path)

    try:

        rows = conn.execute("""
            SELECT
                posting_id,
                title,
                predicted_job_id,
                prediction_confidence,
                processing_status
            FROM job_postings
            WHERE processing_status IN (
                'pending_analysis',
                'analysis_failed'
            )
            AND job_id IS NULL
            AND source NOT IN (
                'pipeline_test',
                'repository_mock',
                'ingestion_mock'
            )
            ORDER BY created_at, posting_id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# ============================================================
# 4. 처리 상태 및 이력 기록
# ============================================================

def update_processing_status(
    posting_id,
    status,
    message,
    db_path=DB_PATH
):

    allowed_statuses = [
        "pending_analysis",
        "analysis_failed",
        "pending_review"
    ]

    if status not in allowed_statuses:
        raise ValueError("잘못된 처리 상태")

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        posting = get_posting(
            conn,
            posting_id
        )

        row = conn.execute("""
            SELECT job_id, processing_status
            FROM job_postings
            WHERE posting_id = ?
        """, (posting_id,)).fetchone()

        if row["job_id"] is not None:
            raise ValueError(
                "기존 확정 공고 상태 변경 금지"
            )

        previous_status = row["processing_status"]

        conn.execute("""
            UPDATE job_postings
            SET
                processing_status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE posting_id = ?
        """, (
            status,
            posting_id
        ))

        conn.execute("""
            INSERT INTO processing_logs (
                posting_id,
                source,
                source_job_id,
                process_type,
                process_status,
                previous_value,
                new_value,
                message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            posting_id,
            posting["source"],
            posting["source_job_id"],
            "ingestion",
            status,
            previous_status,
            status,
            message
        ))

        conn.commit()

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ============================================================
# 5. 신규 공고 등록 및 상세 분석 연결
# ============================================================

def ingest_posting(
    row,
    *,
    allow_api=False,
    db_path=DB_PATH,
    analyzer=None
):

    db_path = Path(db_path).resolve()

    # 실제 분석 서비스는 실제 DB를 사용함.
    # 임시 DB에서는 반드시 테스트 분석 함수를 사용.
    if analyzer is None:

        if db_path != DB_PATH.resolve():
            raise ValueError(
                "임시 DB에서는 테스트 분석 함수가 필요합니다."
            )

        analyzer = analyze_existing_posting

    elif db_path == DB_PATH.resolve():

        raise ValueError(
            "실제 DB에서 가상 분석 함수 사용 금지"
        )

    # 신규 공고 등록
    registration = register_new_posting(
        row,
        test_data=False,
        db_path=db_path
    )

    posting_id = registration["posting_id"]

    if registration["status"] == "duplicate_candidate":

        return {
            "posting_id": posting_id,
            "status": "duplicate_candidate",
            "api_called": False
        }

    # 중복 등록이라도 이전에 분석 실패한
    # 미확정 공고라면 재처리 가능
    conn = connect_db(db_path)

    try:

        posting = conn.execute("""
            SELECT
                job_id,
                processing_status
            FROM job_postings
            WHERE posting_id = ?
        """, (posting_id,)).fetchone()

        if posting is None:
            raise ValueError("등록 공고 조회 실패")

        if posting["job_id"] is not None:

            return {
                "posting_id": posting_id,
                "status": "existing_confirmed",
                "api_called": False
            }

        if posting["processing_status"] == "pending_review":

            return {
                "posting_id": posting_id,
                "status": "already_analyzed",
                "api_called": False
            }

        if posting["processing_status"] not in [
            "pending_analysis",
            "analysis_failed"
        ]:

            return {
                "posting_id": posting_id,
                "status": "review_required",
                "api_called": False
            }

    finally:

        conn.close()

    # API 미허용 시 등록까지만 진행
    if not allow_api:

        return {
            "posting_id": posting_id,
            "status": "pending_analysis",
            "registration": registration,
            "api_called": False
        }

    try:

        analysis = analyzer(
            posting_id,
            save=True
        )

        if analysis.get("analysis_id") is None:

            raise RuntimeError(
                "분석 결과 DB 저장 실패"
            )

        update_processing_status(
            posting_id,
            "pending_review",
            "상세 분석 완료 및 최종 검토 대기",
            db_path
        )

        return {
            "posting_id": posting_id,
            "status": "pending_review",
            "registration": registration,
            "analysis_id": analysis["analysis_id"],
            "reused": analysis.get("reused", False),
            "api_called": analysis.get(
                "api_called", False
            ),
            "is_confirmed": False
        }

    except Exception as error:

        update_processing_status(
            posting_id,
            "analysis_failed",
            f"상세 분석 실패: {type(error).__name__}",
            db_path
        )

        return {
            "posting_id": posting_id,
            "status": "analysis_failed",
            "error_type": type(error).__name__,
            "retry_available": True,
            "is_confirmed": False
        }


# ============================================================
# 6. 분석 결과 개수 확인
# ============================================================

def get_analysis_counts(db_path):

    conn = connect_db(db_path)

    try:

        tables = [
            "job_postings",
            "classification_history",
            "review_queue",
            "posting_analysis_results",
            "posting_analysis_reviews",
            "job_tasks",
            "task_competency_matrix",
            "processing_logs"
        ]

        return {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }

    finally:

        conn.close()


# ============================================================
# 7. 임시 DB 통합 테스트
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 신규 공고 통합 등록 테스트")
    print("=" * 60)

    before = get_analysis_counts(DB_PATH)

    print("\n[실제 DB 초기 상태]")
    print(before)

    # --------------------------------------------------------
    # 실제 분류 결과 파일 검사
    # --------------------------------------------------------

    prediction_file, records = load_latest_predictions()

    candidates, reviews = separate_candidates(records)

    print("\n[최근 직군 분류 결과 확인]")
    print("파일:", prediction_file)
    print("전체 분류 결과:", len(records))
    print("등록 가능 후보:", len(candidates))
    print("등록 제외 및 검토:", len(reviews))

    for review in reviews:

        print(
            "-",
            review["title"],
            "|",
            review["reason"]
        )

    # --------------------------------------------------------
    # 임시 DB에서만 저장 기능 테스트
    # --------------------------------------------------------

    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = (
            Path(temp_dir) / "ingestion_test.db"
        )

        copy_database(test_db)

        print("\n임시 DB 복사 완료")

        row = {
            "source": "ingestion_mock",
            "source_job_id": "MOCK-001",
            "source_file": "ingestion_mock.csv",
            "title": "통합 분석 테스트 ML 엔지니어",
            "company": "테스트 기업",
            "raw_text": (
                "머신러닝 모델을 개발하고 "
                "Python을 활용하여 모델 성능을 평가합니다."
            ),
            "required_skills": "Python",
            "duplicate_status": "new_posting",
            "batch_status": "",
            "batch_cross_id_duplicate": False,
            "ai_relevance_status": "ai_related",
            "classification_status": "auto_candidate",
            "predicted_job_id": "JOB-01",
            "prediction_confidence": 0.95,
            "model_version": "ingestion_test",
            "test_data": False,
            "original_data_json": json.dumps({
                "test_data": False,
                "temporary_database_only": True
            })
        }

        # ----------------------------------------------------
        # 실제 API 대신 가상 분석 함수
        # ----------------------------------------------------

        def mock_analyzer(posting_id, *, save=False):

            versions = {
                "model_version": "ingestion_test",
                "llm_model": "ingestion_test",
                "prompt_version": "ingestion_test",
                "extractor_version": "ingestion_test",
                "validator_version": "ingestion_test"
            }

            existing = find_existing_analysis(
                posting_id,
                versions,
                db_path=test_db
            )

            if existing is not None:

                return {
                    "analysis_id": existing["analysis_id"],
                    "reused": True,
                    "api_called": False
                }

            conn = connect_db(test_db)

            try:

                context = build_analysis_context(
                    conn,
                    posting_id,
                    versions
                )

            finally:

                conn.close()

            result = {
                **versions,
                "posting_id": posting_id,
                "content_hash": context["content_hash"],
                "analysis_key": context["analysis_key"],
                "test_data": False,
                "skills": [],
                "job_tasks": [],
                "review_skills": [],
                "review_tasks": [],
                "rejected_skills": [],
                "rejected_tasks": [],
                "review_reasons": [
                    "통합 저장 기능 테스트"
                ],
                "validation_status": "review_required",
                "is_confirmed": False
            }

            if not save:
                raise ValueError("저장 요청 필요")

            saved = save_analysis(
                posting_id,
                result,
                versions,
                test_data=False,
                db_path=test_db
            )

            return {
                "analysis_id": saved["analysis_id"],
                "reused": saved["reused"],
                "api_called": False
            }

        # ----------------------------------------------------
        # 1. API 미허용 상태 등록
        # ----------------------------------------------------

        print("\n[1. 신규 공고 등록 및 분석 대기]")

        pending = ingest_posting(
            row,
            allow_api=False,
            db_path=test_db,
            analyzer=mock_analyzer
        )

        assert pending["status"] == "pending_analysis"

        print(pending)

        # ----------------------------------------------------
        # 2. 분석 실패 테스트
        # ----------------------------------------------------

        print("\n[2. 상세 분석 실패 및 상태 기록]")

        def failed_analyzer(posting_id, *, save=False):

            raise RuntimeError(
                "분석 실패 모의 테스트"
            )

        failed = ingest_posting(
            row,
            allow_api=True,
            db_path=test_db,
            analyzer=failed_analyzer
        )

        assert failed["status"] == "analysis_failed"

        print(failed)

        # ----------------------------------------------------
        # 3. 실패 공고 재처리
        # ----------------------------------------------------

        print("\n[3. 실패 공고 재처리 및 분석 저장]")

        completed = ingest_posting(
            row,
            allow_api=True,
            db_path=test_db,
            analyzer=mock_analyzer
        )

        assert completed["status"] == "pending_review"
        assert completed["analysis_id"] is not None

        print(completed)

        # ----------------------------------------------------
        # 4. 중복 분석 방지
        # ----------------------------------------------------

        print("\n[4. 완료 공고 중복 분석 방지]")

        duplicate = ingest_posting(
            row,
            allow_api=True,
            db_path=test_db,
            analyzer=mock_analyzer
        )

        assert duplicate["status"] == "already_analyzed"

        print(duplicate)

        # ----------------------------------------------------
        # 5. 자동 확정 방지
        # ----------------------------------------------------

        print("\n[5. 자동 확정 방지 확인]")

        conn = connect_db(test_db)

        try:

            posting = conn.execute("""
                SELECT
                    job_id,
                    predicted_job_id,
                    processing_status
                FROM job_postings
                WHERE posting_id = ?
            """, (
                completed["posting_id"],
            )).fetchone()

            assert posting["job_id"] is None

            analysis = conn.execute("""
                SELECT confirmation_status
                FROM posting_analysis_results
                WHERE analysis_id = ?
            """, (
                completed["analysis_id"],
            )).fetchone()

            assert analysis["confirmation_status"] == "pending"

            print("확정 직군:", posting["job_id"])
            print("예측 직군:", posting["predicted_job_id"])
            print("처리 상태:", posting["processing_status"])
            print("분석 확정 상태:", analysis["confirmation_status"])

            # ------------------------------------------------
            # 6. DB 무결성 검사
            # ------------------------------------------------

            print("\n[6. DB 무결성 검사]")

            integrity = [
                row[0] for row in conn.execute(
                    "PRAGMA integrity_check"
                )
            ]

            foreign_keys = conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            assert integrity == ["ok"]
            assert not foreign_keys

            print("Integrity:", integrity)
            print("Foreign keys:", foreign_keys)

        finally:

            conn.close()

        print("\n[임시 DB 최종 상태]")
        print(get_analysis_counts(test_db))

    # --------------------------------------------------------
    # 실제 DB 변경 여부 확인
    # --------------------------------------------------------

    after = get_analysis_counts(DB_PATH)

    assert before == after

    print("\n[실제 DB 최종 상태]")
    print(after)

    print("\n" + "=" * 60)
    print("신규 공고 통합 등록 테스트 완료")
    print("분석 실패 재처리 성공")
    print("임시 DB 자동 삭제 완료")
    print("Gemini API 호출 없음")
    print("자동 확정 없음")
    print("실제 DB 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()