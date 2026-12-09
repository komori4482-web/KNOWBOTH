import sys
import json
import hashlib
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from services.analysis_repository import (
    DB_PATH,
    connect_db,
    copy_database
)

REPOSITORY_VERSION = "0.1.0"


# ============================================================
# 1. 공통 함수
# ============================================================

def clean(value):

    if value is None:
        return None

    value = str(value).strip()

    return value if value else None


def make_hash(text):

    return hashlib.sha256(
        text.strip().encode("utf-8")
    ).hexdigest()


def is_true(value):

    return str(value).strip().lower() in [
        "true", "1", "yes"
    ]


def to_json(value):

    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False
    )


# ============================================================
# 2. 원본 데이터 확인
# ============================================================

def get_original_data(row):

    original = row.get("original_data_json")

    if isinstance(original, dict):
        return original

    if not original:
        raise ValueError("원본 데이터 정보 누락")

    try:

        original = json.loads(original)

    except (ValueError, TypeError):

        raise ValueError("원본 JSON 형식 오류")

    if not isinstance(original, dict):
        raise ValueError("원본 데이터 형식 오류")

    return original


# ============================================================
# 3. 신규 공고 등록 전 검사
# ============================================================

def validate_posting(row, test_data):

    if test_data is not False:
        raise ValueError("테스트 데이터 저장 금지")

    if row.get("source") == "pipeline_test":
        raise ValueError("테스트 출처 저장 금지")

    if is_true(row.get("test_data")):
        raise ValueError("테스트 데이터 저장 금지")

    original = get_original_data(row)

    if is_true(original.get("test_data")):
        raise ValueError("원본 테스트 데이터 저장 금지")

    required_fields = [
        "source",
        "source_job_id",
        "raw_text",
        "source_file",
        "predicted_job_id",
        "prediction_confidence"
    ]

    for field in required_fields:

        if not clean(row.get(field)):
            raise ValueError(f"필수 정보 누락: {field}")

    if row.get("duplicate_status") != "new_posting":
        raise ValueError("신규 공고만 등록 가능")

    if row.get("batch_status") == "conflicting_content":
        raise ValueError("동일 ID 원문 충돌")

    if is_true(row.get("batch_cross_id_duplicate")):
        raise ValueError("다른 ID의 동일 원문 존재")

    if row.get("ai_relevance_status") != "ai_related":
        raise ValueError("AI 관련성 검토 필요")

    if row.get("classification_status") != "auto_candidate":
        raise ValueError("직군 분류 검토 필요")

    if row.get("prediction_error"):
        raise ValueError("직군 분류 오류 존재")

    confidence = float(row["prediction_confidence"])

    if not 0 <= confidence <= 1:
        raise ValueError("예측 확률 범위 오류")

    # 현재 잠정 자동 분류 기준
    if confidence < 0.65:
        raise ValueError("자동 분류 기준 미충족")

    return original


# ============================================================
# 4. 신규 공고 DB 등록
# ============================================================

def register_new_posting(
    row,
    *,
    test_data,
    db_path=DB_PATH
):

    original = validate_posting(row, test_data)

    source = clean(row["source"])
    source_job_id = clean(row["source_job_id"])

    posting_id = f"{source}:{source_job_id}"

    raw_text = clean(row["raw_text"])
    content_hash = make_hash(raw_text)

    predicted_job_id = clean(
        row["predicted_job_id"]
    )

    confidence = float(
        row["prediction_confidence"]
    )

    title = (
        clean(row.get("title"))
        or "[제목 미등록]"
    )

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        # ----------------------------------------------------
        # 직군 ID 확인
        # ----------------------------------------------------

        job = conn.execute("""
            SELECT job_id
            FROM jobs
            WHERE job_id = ?
              AND is_active = 1
        """, (predicted_job_id,)).fetchone()

        if job is None:
            raise ValueError("유효하지 않은 직군 ID")

        # ----------------------------------------------------
        # 기존 공고 ID 재검사
        # ----------------------------------------------------

        existing = conn.execute("""
            SELECT posting_id, content_hash
            FROM job_postings
            WHERE posting_id = ?
               OR (
                   source = ?
                   AND source_job_id = ?
               )
        """, (
            posting_id,
            source,
            source_job_id
        )).fetchone()

        if existing:

            if existing["content_hash"] == content_hash:

                conn.rollback()

                return {
                    "posting_id": existing["posting_id"],
                    "saved": False,
                    "status": "existing_duplicate"
                }

            raise ValueError(
                "기존 공고의 원문이 변경되었습니다."
            )

        # ----------------------------------------------------
        # 다른 ID의 동일 원문 확인
        # ----------------------------------------------------

        duplicate = conn.execute("""
            SELECT posting_id
            FROM job_postings
            WHERE content_hash = ?
            LIMIT 1
        """, (content_hash,)).fetchone()

        if duplicate:

            conn.rollback()

            return {
                "posting_id": posting_id,
                "saved": False,
                "status": "duplicate_candidate",
                "matched_posting_id": duplicate["posting_id"]
            }

        # ----------------------------------------------------
        # 신규 공고 등록
        #
        # job_id는 NULL 유지
        # predicted_job_id에 예측 결과만 저장
        # ----------------------------------------------------

        conn.execute("""
            INSERT INTO job_postings (
                posting_id,
                source_job_id,
                job_id,
                title,
                company,
                country,
                city,
                industry,
                job_description,
                experience_level,
                education_required,
                required_skills,
                posted_date,
                sub_field,
                source,
                raw_text,
                clean_text,
                content_hash,
                predicted_job_id,
                prediction_confidence,
                classification_status,
                classification_reason,
                processing_status
            )
            VALUES (
                ?, ?, NULL, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?
            )
        """, (
            posting_id,
            source_job_id,
            title,
            clean(row.get("company")),
            clean(row.get("country")),
            clean(row.get("city")),
            clean(row.get("industry")),
            raw_text,
            clean(row.get("experience_level")),
            clean(row.get("education_required")),
            clean(row.get("required_skills")),
            clean(row.get("posted_date")),
            clean(row.get("sub_field")),
            source,
            raw_text,
            raw_text,
            content_hash,
            predicted_job_id,
            confidence,
            "auto_candidate",
            clean(row.get("classification_reason")),
            "pending_analysis"
        ))

        # ----------------------------------------------------
        # 직군 분류 이력 저장
        # ----------------------------------------------------

        cursor = conn.execute("""
            INSERT INTO classification_history (
                posting_id,
                predicted_job_id,
                confidence,
                confirmed_job_id,
                classification_method,
                model_version
            )
            VALUES (?, ?, ?, NULL, ?, ?)
        """, (
            posting_id,
            predicted_job_id,
            confidence,
            "TF-IDF + Logistic Regression",
            clean(row.get("model_version"))
        ))

        classification_id = cursor.lastrowid

        # ----------------------------------------------------
        # 직군 최종 확인 대상 등록
        # ----------------------------------------------------

        conn.execute("""
            INSERT INTO review_queue (
                posting_id,
                classification_id,
                review_reason,
                review_status
            )
            VALUES (?, ?, ?, ?)
        """, (
            posting_id,
            classification_id,
            "자동 분류 후보의 최종 직군 확인",
            "pending"
        ))

        # ----------------------------------------------------
        # 원본 및 처리 이력 보존
        # ----------------------------------------------------

        log_data = {
            "source_file": row.get("source_file"),
            "source_sheet": row.get("source_sheet"),
            "source_row_number": row.get(
                "source_row_number"
            ),
            "original_data": original,
            "normalized_data": row,
            "predicted_job_id": predicted_job_id,
            "prediction_confidence": confidence,
            "repository_version": REPOSITORY_VERSION
        }

        conn.execute("""
            INSERT INTO processing_logs (
                posting_id,
                source,
                source_job_id,
                process_type,
                process_status,
                new_value,
                model_version,
                message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            posting_id,
            source,
            source_job_id,
            "new_posting_registration",
            "pending",
            to_json(log_data),
            clean(row.get("model_version")),
            "신규 공고 미확정 등록"
        ))

        conn.commit()

        return {
            "posting_id": posting_id,
            "classification_id": classification_id,
            "saved": True,
            "status": "pending_analysis",
            "predicted_job_id": predicted_job_id,
            "confirmed_job_id": None,
            "is_confirmed": False
        }

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ============================================================
# 5. 신규 공고 조회
# ============================================================

def get_pending_postings(db_path=DB_PATH):

    conn = connect_db(db_path)

    try:

        rows = conn.execute("""
            SELECT
                posting_id,
                title,
                company,
                source,
                predicted_job_id,
                prediction_confidence,
                classification_status,
                processing_status
            FROM job_postings
            WHERE processing_status = 'pending_analysis'
              AND job_id IS NULL
            ORDER BY created_at, posting_id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:

        conn.close()


# ============================================================
# 6. DB 행 수 확인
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
# 7. 임시 DB 테스트
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 신규 공고 DB 등록 테스트")
    print("=" * 60)

    before = get_counts(DB_PATH)

    print("\n[실제 DB 초기 상태]")
    print(before)

    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = (
            Path(temp_dir) / "posting_test.db"
        )

        copy_database(test_db)

        print("\n임시 DB 복사 완료")

        # 임시 DB에서만 사용하는 가상 공고
        row = {
            "source": "repository_mock",
            "source_job_id": "MOCK-001",
            "source_file": "repository_mock.csv",
            "title": "ML 엔지니어 테스트",
            "company": "테스트 기업",
            "raw_text": (
                "머신러닝 모델 개발 및 성능 평가. "
                "Python과 Scikit-learn 활용."
            ),
            "required_skills": "Python, Scikit-learn",
            "duplicate_status": "new_posting",
            "batch_status": "",
            "batch_cross_id_duplicate": False,
            "ai_relevance_status": "ai_related",
            "classification_status": "auto_candidate",
            "predicted_job_id": "JOB-01",
            "prediction_confidence": 0.95,
            "model_version": "repository_test",
            "test_data": True,
            "original_data_json": to_json({
                "test_data": True
            })
        }

        print("\n[1. 테스트 데이터 저장 차단]")

        try:

            register_new_posting(
                row,
                test_data=True,
                db_path=test_db
            )

        except ValueError as error:

            print("차단 성공:", error)

        else:

            raise RuntimeError("테스트 데이터 차단 실패")

        # 임시 DB에서만 실제 등록 조건 모의 실행
        row["test_data"] = False

        row["original_data_json"] = to_json({
            "test_data": False,
            "title": row["title"],
            "raw_text": row["raw_text"]
        })

        print("\n[2. 신규 공고 등록]")

        saved = register_new_posting(
            row,
            test_data=False,
            db_path=test_db
        )

        assert saved["saved"] is True
        assert saved["confirmed_job_id"] is None

        print(saved)

        print("\n[3. 동일 공고 중복 등록 방지]")

        duplicate = register_new_posting(
            row,
            test_data=False,
            db_path=test_db
        )

        assert duplicate["saved"] is False
        assert duplicate["status"] == "existing_duplicate"

        print(duplicate)

        print("\n[4. 다른 ID의 동일 원문 차단]")

        other_row = {
            **row,
            "source_job_id": "MOCK-002"
        }

        duplicate_content = register_new_posting(
            other_row,
            test_data=False,
            db_path=test_db
        )

        assert duplicate_content["saved"] is False

        assert duplicate_content["status"] == (
            "duplicate_candidate"
        )

        print(duplicate_content)

        print("\n[5. 변경 공고 자동 덮어쓰기 차단]")

        changed_row = {
            **row,
            "raw_text": (
                row["raw_text"] + " 변경된 업무 내용."
            )
        }

        try:

            register_new_posting(
                changed_row,
                test_data=False,
                db_path=test_db
            )

        except ValueError as error:

            print("차단 성공:", error)

        else:

            raise RuntimeError("변경 공고 차단 실패")

        print("\n[6. 미확정 공고 조회]")

        pending = get_pending_postings(test_db)

        assert any(
            item["posting_id"] == saved["posting_id"]
            for item in pending
        )

        print("미확정 공고:", len(pending), "건")

        print("\n[7. 확정 데이터 보호 및 무결성 검사]")

        conn = connect_db(test_db)

        try:

            posting = conn.execute("""
                SELECT job_id, predicted_job_id
                FROM job_postings
                WHERE posting_id = ?
            """, (
                saved["posting_id"],
            )).fetchone()

            assert posting["job_id"] is None
            assert posting["predicted_job_id"] == "JOB-01"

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

            print("확정 직군:", posting["job_id"])
            print("예측 직군:", posting["predicted_job_id"])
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
    print("신규 공고 DB 등록 테스트 완료")
    print("임시 DB 자동 삭제 완료")
    print("자동 직군 확정 없음")
    print("Gemini API 호출 없음")
    print("실제 DB 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()
    