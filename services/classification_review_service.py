import sys
import json
import tempfile
import hashlib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from services.analysis_repository import (
    DB_PATH,
    connect_db,
    copy_database
)

from services.posting_repository import (
    register_new_posting
)

REVIEW_VERSION = "0.1.0"


# ============================================================
# 1. 직군 검토 대기 목록 조회
# ============================================================

def get_pending_classifications(db_path=DB_PATH):

    conn = connect_db(db_path)

    try:

        rows = conn.execute("""
            SELECT
                r.review_id,
                r.classification_id,
                p.posting_id,
                p.title,
                p.company,
                p.predicted_job_id,
                j.job_name AS predicted_job_name,
                p.prediction_confidence,
                r.review_reason,
                r.review_status
            FROM review_queue AS r
            JOIN job_postings AS p
                ON r.posting_id = p.posting_id
            LEFT JOIN jobs AS j
                ON p.predicted_job_id = j.job_id
            WHERE r.review_status = 'pending'
              AND p.job_id IS NULL
            ORDER BY r.review_id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:

        conn.close()


# ============================================================
# 2. 검토 대상 조회 및 상태 확인
# ============================================================

def get_review_target(conn, review_id):

    row = conn.execute("""
        SELECT
            r.review_id,
            r.classification_id,
            r.review_status,
            p.*,
            h.predicted_job_id AS history_job_id,
            h.confirmed_job_id AS history_confirmed_job_id
        FROM review_queue AS r
        JOIN job_postings AS p
            ON r.posting_id = p.posting_id
        JOIN classification_history AS h
            ON r.classification_id = h.classification_id
           AND h.posting_id = p.posting_id
        WHERE r.review_id = ?
    """, (review_id,)).fetchone()

    if row is None:
        raise ValueError("검토 대상이 없습니다.")

    if row["review_status"] != "pending":
        raise ValueError("이미 처리된 검토 대상입니다.")

    if row["job_id"] is not None:
        raise ValueError("이미 확정된 공고입니다.")

    if row["history_confirmed_job_id"] is not None:
        raise ValueError("이미 확정된 분류 이력입니다.")

    if row["classification_status"] == "rejected":
        raise ValueError("반려된 공고입니다.")

    if row["history_job_id"] != row["predicted_job_id"]:
        raise ValueError("현재 예측 직군과 분류 이력 불일치")

    raw_text = row["raw_text"]

    if not raw_text or not raw_text.strip():
        raise ValueError("공고 원문 누락")

    current_hash = hashlib.sha256(
        raw_text.strip().encode("utf-8")
    ).hexdigest()

    if current_hash != row["content_hash"]:
        raise ValueError("공고 원문 변경 감지")

    return dict(row)


# ============================================================
# 3. 신규 등록 당시 원본 데이터 조회
# ============================================================

def get_registration_data(conn, posting_id):

    row = conn.execute("""
        SELECT new_value
        FROM processing_logs
        WHERE posting_id = ?
          AND process_type = 'new_posting_registration'
        ORDER BY log_id DESC
        LIMIT 1
    """, (posting_id,)).fetchone()

    if row is None:
        raise ValueError("신규 등록 이력이 없습니다.")

    data = json.loads(row["new_value"])

    if not isinstance(data.get("original_data"), dict):
        raise ValueError("원본 데이터 형식 오류")

    if not isinstance(data.get("normalized_data"), dict):
        raise ValueError("표준화 데이터 형식 오류")

    return data


# ============================================================
# 4. 처리 이력 저장
# ============================================================

def write_log(
    conn,
    posting,
    status,
    previous_value,
    new_value,
    reviewer,
    note
):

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
        posting["posting_id"],
        posting["source"],
        posting["source_job_id"],
        "classification_review",
        status,
        previous_value,
        new_value,
        f"검토자: {reviewer}, 근거: {note}"
    ))


# ============================================================
# 5. 직군 최종 확정
# ============================================================

def confirm_classification(
    review_id,
    confirmed_job_id,
    reviewer,
    note,
    db_path=DB_PATH
):

    if not reviewer.strip():
        raise ValueError("검토자 이름이 필요합니다.")

    if not note.strip():
        raise ValueError("확정 근거가 필요합니다.")

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        posting = get_review_target(
            conn,
            review_id
        )

        posting_id = posting["posting_id"]

        # 유효한 직군인지 확인
        job = conn.execute("""
            SELECT job_id, job_name
            FROM jobs
            WHERE job_id = ?
              AND is_active = 1
        """, (confirmed_job_id,)).fetchone()

        if job is None:
            raise ValueError("유효하지 않은 직군 ID")

        # 기존 직군 매핑 보호
        existing = conn.execute("""
            SELECT COUNT(*)
            FROM posting_job_matrix
            WHERE posting_id = ?
        """, (posting_id,)).fetchone()[0]

        if existing:
            raise ValueError("기존 직군 매핑 덮어쓰기 금지")

        registration = get_registration_data(
            conn,
            posting_id
        )

        original = registration["original_data"]
        normalized = registration["normalized_data"]

        # 테스트 데이터 차단
        for data in [original, normalized]:

            if str(
                data.get("test_data", "")
            ).strip().lower() in [
                "true", "1", "yes"
            ]:

                raise ValueError("테스트 데이터 확정 금지")

        if posting["source"] == "pipeline_test":
            raise ValueError("테스트 출처 확정 금지")

        # 등록 당시 원문과 현재 원문 비교
        registered_text = str(
            normalized.get("raw_text", "")
        ).strip()

        if registered_text != posting["raw_text"].strip():
            raise ValueError("등록 이후 공고 원문 변경")

        # 상세 분석이 완료되고 승인되었는지 확인
        analysis = conn.execute("""
            SELECT analysis_id
            FROM posting_analysis_results
            WHERE posting_id = ?
              AND content_hash = ?
              AND confirmation_status = 'confirmed'
              AND test_data = 0
            LIMIT 1
        """, (
            posting_id,
            posting["content_hash"]
        )).fetchone()

        if analysis is None:
            raise ValueError(
                "직무행동 및 역량 분석 최종 승인이 필요합니다."
            )

        # 예측 직군과 관리자 확정 직군 비교
        corrected = (
            posting["predicted_job_id"]
            != confirmed_job_id
        )

        method = (
            "human_corrected"
            if corrected
            else "human_confirmed"
        )

        # ----------------------------------------------------
        # 확정 직군 매핑 저장
        # ----------------------------------------------------

        conn.execute("""
            INSERT INTO posting_job_matrix (
                posting_id,
                job_id,
                classification_status,
                classification_reason,
                classification_method,
                is_primary
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            posting_id,
            confirmed_job_id,
            "confirmed",
            note,
            method,
            1
        ))

        # ----------------------------------------------------
        # 원본 데이터 보존
        # ----------------------------------------------------

        source_record_id = (
            normalized.get("source_record_id")
            or posting["source_job_id"]
        )

        record_id = (
            f"{posting_id}:{confirmed_job_id}"
        )

        conn.execute("""
            INSERT INTO posting_source_records (
                record_id,
                posting_id,
                job_id,
                source,
                source_file,
                source_record_id,
                hard_skills,
                soft_skills,
                final_techs,
                preferences,
                culture_keywords,
                matched_tasks,
                matched_techs,
                original_data_json
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?
            )
        """, (
            record_id,
            posting_id,
            confirmed_job_id,
            posting["source"],
            registration["source_file"],
            source_record_id,
            normalized.get("hard_skills"),
            normalized.get("soft_skills"),
            normalized.get("required_skills"),
            normalized.get("preferences"),
            normalized.get("culture_keywords"),
            normalized.get("matched_tasks"),
            normalized.get("matched_techs"),
            json.dumps(
                original,
                ensure_ascii=False
            )
        ))

        # ----------------------------------------------------
        # 공고 확정 상태 반영
        # ----------------------------------------------------

        conn.execute("""
            UPDATE job_postings
            SET
                job_id = ?,
                classification_status = 'confirmed',
                classification_reason = ?,
                processing_status = 'confirmed',
                updated_at = CURRENT_TIMESTAMP
            WHERE posting_id = ?
        """, (
            confirmed_job_id,
            note,
            posting_id
        ))

        # ----------------------------------------------------
        # 분류 이력 반영
        # ----------------------------------------------------

        conn.execute("""
            UPDATE classification_history
            SET confirmed_job_id = ?
            WHERE classification_id = ?
        """, (
            confirmed_job_id,
            posting["classification_id"]
        ))

        # ----------------------------------------------------
        # 검토 큐 처리 완료
        # ----------------------------------------------------

        conn.execute("""
            UPDATE review_queue
            SET
                review_status = 'approved',
                reviewer = ?,
                review_note = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE review_id = ?
        """, (
            reviewer,
            note,
            review_id
        ))

        write_log(
            conn,
            posting,
            "confirmed",
            posting["predicted_job_id"],
            confirmed_job_id,
            reviewer,
            note
        )

        conn.commit()

        return {
            "posting_id": posting_id,
            "predicted_job_id": posting["predicted_job_id"],
            "confirmed_job_id": confirmed_job_id,
            "confirmed_job_name": job["job_name"],
            "corrected": corrected,
            "classification_method": method,
            "classification_status": "confirmed",
            "is_confirmed": True
        }

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ============================================================
# 6. 직군 분류 반려
# ============================================================

def reject_classification(
    review_id,
    reviewer,
    note,
    db_path=DB_PATH
):

    if not reviewer.strip() or not note.strip():
        raise ValueError("검토자와 반려 사유가 필요합니다.")

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        posting = get_review_target(
            conn,
            review_id
        )

        posting_id = posting["posting_id"]

        # 이미 승인된 상세 분석이 있다면 별도 검토 필요
        confirmed = conn.execute("""
            SELECT COUNT(*)
            FROM posting_analysis_results
            WHERE posting_id = ?
              AND confirmation_status = 'confirmed'
        """, (posting_id,)).fetchone()[0]

        if confirmed:
            raise ValueError(
                "승인된 상세 분석이 존재합니다. "
                "별도 재검토가 필요합니다."
            )

        conn.execute("""
            UPDATE job_postings
            SET
                classification_status = 'rejected',
                classification_reason = ?,
                processing_status = 'rejected',
                updated_at = CURRENT_TIMESTAMP
            WHERE posting_id = ?
        """, (
            note,
            posting_id
        ))

        conn.execute("""
            UPDATE review_queue
            SET
                review_status = 'rejected',
                reviewer = ?,
                review_note = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE review_id = ?
        """, (
            reviewer,
            note,
            review_id
        ))

        # 미확정 상세 분석도 반려
        conn.execute("""
            UPDATE posting_analysis_reviews
            SET
                review_status = 'rejected',
                reviewer = ?,
                review_note = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE review_status = 'pending'
              AND analysis_id IN (
                  SELECT analysis_id
                  FROM posting_analysis_results
                  WHERE posting_id = ?
                    AND confirmation_status = 'pending'
              )
        """, (
            reviewer,
            note,
            posting_id
        ))

        conn.execute("""
            UPDATE posting_analysis_results
            SET
                confirmation_status = 'rejected',
                confirmed_at = CURRENT_TIMESTAMP,
                confirmed_by = ?
            WHERE posting_id = ?
              AND confirmation_status = 'pending'
        """, (
            reviewer,
            posting_id
        ))

        write_log(
            conn,
            posting,
            "rejected",
            posting["predicted_job_id"],
            None,
            reviewer,
            note
        )

        conn.commit()

        return {
            "posting_id": posting_id,
            "classification_status": "rejected",
            "confirmed_job_id": None,
            "is_confirmed": False
        }

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ============================================================
# 7. DB 상태 확인
# ============================================================

def get_counts(db_path):

    conn = connect_db(db_path)

    try:

        tables = [
            "job_postings",
            "posting_job_matrix",
            "posting_source_records",
            "classification_history",
            "review_queue",
            "posting_analysis_results",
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
# 8. 임시 DB 테스트
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 직군 최종 확정 테스트")
    print("=" * 60)

    before = get_counts(DB_PATH)

    print("\n[실제 DB 초기 상태]")
    print(before)

    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = Path(temp_dir) / "classification_test.db"

        copy_database(test_db)

        print("\n임시 DB 복사 완료")

        # 임시 DB 전용 가상 공고
        base_row = {
            "source": "classification_mock",
            "source_job_id": "MOCK-001",
            "source_file": "classification_mock.csv",
            "title": "직군 확정 테스트",
            "company": "테스트 기업",
            "raw_text": (
                "머신러닝 모델 개발 및 평가 업무를 수행합니다."
            ),
            "duplicate_status": "new_posting",
            "batch_status": "",
            "batch_cross_id_duplicate": False,
            "ai_relevance_status": "ai_related",
            "classification_status": "auto_candidate",
            "predicted_job_id": "JOB-01",
            "prediction_confidence": 0.95,
            "model_version": "classification_test",
            "test_data": False,
            "original_data_json": json.dumps({
                "test_data": False,
                "temporary_database_only": True
            })
        }

        saved = register_new_posting(
            base_row,
            test_data=False,
            db_path=test_db
        )

        posting_id = saved["posting_id"]

        print("\n[1. 신규 공고 등록]")
        print(saved)

        pending = get_pending_classifications(test_db)

        review_id = next(
            row["review_id"]
            for row in pending
            if row["posting_id"] == posting_id
        )

        print("\n[2. 상세 분석 승인 전 확정 차단]")

        try:

            confirm_classification(
                review_id,
                "JOB-01",
                "test_reviewer",
                "임시 DB 테스트",
                test_db
            )

        except ValueError as error:

            print("차단 성공:", error)

        else:

            raise RuntimeError("확정 차단 실패")

        # ----------------------------------------------------
        # 임시 DB에서만 상세 분석 승인 상태 모의 생성
        # ----------------------------------------------------

        conn = connect_db(test_db)

        try:

            posting = conn.execute("""
                SELECT content_hash
                FROM job_postings
                WHERE posting_id = ?
            """, (posting_id,)).fetchone()

            conn.execute("""
                INSERT INTO posting_analysis_results (
                    posting_id,
                    content_hash,
                    analysis_key,
                    model_version,
                    llm_model,
                    prompt_version,
                    extractor_version,
                    validator_version,
                    dictionary_version,
                    result_json,
                    validation_status,
                    confirmation_status,
                    test_data,
                    confirmed_by
                )
                VALUES (
                    ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?
                )
            """, (
                posting_id,
                posting["content_hash"],
                "temporary_classification_test",
                "test",
                "test",
                "test",
                "test",
                "test",
                "test",
                "{}",
                "auto_candidate",
                "confirmed",
                0,
                "test_reviewer"
            ))

            conn.commit()

        finally:

            conn.close()

        # ----------------------------------------------------
        # 예측 직군 수정 및 확정
        # ----------------------------------------------------

        print("\n[3. 관리자 직군 수정 및 확정]")

        confirmed = confirm_classification(
            review_id,
            "JOB-02",
            "test_reviewer",
            "임시 DB 직군 수정 테스트",
            test_db
        )

        assert confirmed["corrected"] is True
        assert confirmed["confirmed_job_id"] == "JOB-02"

        print(confirmed)

        print("\n[4. 중복 확정 방지]")

        try:

            confirm_classification(
                review_id,
                "JOB-02",
                "test_reviewer",
                "중복 확정 테스트",
                test_db
            )

        except ValueError as error:

            print("차단 성공:", error)

        else:

            raise RuntimeError("중복 확정 차단 실패")

        # ----------------------------------------------------
        # 반려 테스트
        # ----------------------------------------------------

        print("\n[5. 직군 분류 반려]")

        rejected_row = {
            **base_row,
            "source_job_id": "MOCK-002",
            "raw_text": "직군 반려 기능 검증용 공고입니다."
        }

        rejected_posting = register_new_posting(
            rejected_row,
            test_data=False,
            db_path=test_db
        )

        pending = get_pending_classifications(test_db)

        rejected_review_id = next(
            row["review_id"]
            for row in pending
            if row["posting_id"] ==
            rejected_posting["posting_id"]
        )

        rejected = reject_classification(
            rejected_review_id,
            "test_reviewer",
            "임시 DB 반려 테스트",
            test_db
        )

        assert rejected["is_confirmed"] is False

        print(rejected)

        # ----------------------------------------------------
        # 최종 데이터 확인
        # ----------------------------------------------------

        print("\n[6. 직군 매핑 및 원본 데이터 확인]")

        conn = connect_db(test_db)

        try:

            mapping = conn.execute("""
                SELECT job_id
                FROM posting_job_matrix
                WHERE posting_id = ?
            """, (posting_id,)).fetchall()

            assert len(mapping) == 1
            assert mapping[0]["job_id"] == "JOB-02"

            original_count = conn.execute("""
                SELECT COUNT(*)
                FROM posting_source_records
                WHERE posting_id = ?
            """, (posting_id,)).fetchone()[0]

            assert original_count == 1

            print("확정 직군 매핑:", mapping[0]["job_id"])
            print("원본 데이터 저장:", original_count, "건")

            rejected_mapping = conn.execute("""
                SELECT COUNT(*)
                FROM posting_job_matrix
                WHERE posting_id = ?
            """, (
                rejected_posting["posting_id"],
            )).fetchone()[0]

            assert rejected_mapping == 0

            print("반려 공고 직군 매핑:", rejected_mapping)

            print("\n[7. DB 무결성 검사]")

            integrity = [
                row[0]
                for row in conn.execute(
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
        print(get_counts(test_db))

    after = get_counts(DB_PATH)

    assert before == after

    print("\n[실제 DB 최종 상태]")
    print(after)

    print("\n" + "=" * 60)
    print("직군 최종 확정 테스트 완료")
    print("임시 DB 자동 삭제 완료")
    print("Gemini API 호출 없음")
    print("실제 DB 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()