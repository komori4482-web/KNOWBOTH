import sqlite3
import json
import hashlib
import tempfile
from pathlib import Path
from datetime import datetime


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"

REPOSITORY_VERSION = "0.1.0"


# ============================================================
# 2. 공통 함수
# ============================================================

def to_json(value):

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False
    )


def make_hash(value):

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def connect_db(db_path=DB_PATH):

    db_path = Path(db_path)

    if not db_path.exists():
        raise FileNotFoundError(db_path)

    conn = sqlite3.connect(
        db_path.as_uri() + "?mode=rw",
        uri=True,
        timeout=30
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# ============================================================
# 3. 기술 및 역량 사전 버전 생성
# ============================================================

def get_dictionary_version(conn):

    dictionary = {}

    for table in [
        "skills",
        "keywords",
        "competencies"
    ]:

        rows = conn.execute(
            f"SELECT * FROM {table} ORDER BY 1"
        ).fetchall()

        dictionary[table] = [
            dict(row) for row in rows
        ]

    # DB 사전 외에도 실제 분석 코드의 변경 감지
    code_files = [
        ROOT_DIR / "extraction" / "keyword_extractor.py",
        ROOT_DIR / "extraction" / "posting_extractor.py",
        ROOT_DIR / "extraction" / "result_validator.py"
    ]

    dictionary["code_hashes"] = {}

    for path in code_files:

        dictionary["code_hashes"][path.name] = (
            hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
        )

    return make_hash(to_json(dictionary))


# ============================================================
# 4. 분석 대상 공고 조회
# ============================================================

def get_posting(conn, posting_id):

    row = conn.execute("""
        SELECT
            posting_id,
            title,
            source,
            source_job_id,
            raw_text,
            content_hash
        FROM job_postings
        WHERE posting_id = ?
    """, (posting_id,)).fetchone()

    if row is None:

        raise ValueError(
            f"존재하지 않는 공고: {posting_id}"
        )

    posting = dict(row)

    if not posting["raw_text"]:

        raise ValueError(
            "공고 원문이 없습니다."
        )

    if not posting["raw_text"].strip():

        raise ValueError(
            "공고 원문이 비어 있습니다."
        )

    return posting


# ============================================================
# 5. 분석 조건 및 재사용 키 생성
# ============================================================

def build_analysis_context(
    conn,
    posting_id,
    versions
):

    posting = get_posting(conn, posting_id)

    required_versions = [
        "llm_model",
        "prompt_version",
        "extractor_version",
        "validator_version"
    ]

    for key in required_versions:

        if not versions.get(key):

            raise ValueError(
                f"분석 버전 누락: {key}"
            )

    context = {
        "posting_id": posting_id,
        "content_hash": make_hash(
            posting["raw_text"].strip()
        ),
        "title_hash": make_hash(
            posting["title"] or ""
        ),
        "model_version": versions.get(
            "model_version"
        ),
        "llm_model": versions["llm_model"],
        "prompt_version": versions["prompt_version"],
        "extractor_version": versions["extractor_version"],
        "validator_version": versions["validator_version"],
        "dictionary_version": get_dictionary_version(conn)
    }

    context["analysis_key"] = make_hash(
        to_json(context)
    )

    return context


# ============================================================
# 6. 기존 분석 결과 조회
# ============================================================

def find_existing_analysis(
    posting_id,
    versions,
    db_path=DB_PATH
):

    conn = connect_db(db_path)

    try:

        context = build_analysis_context(
            conn,
            posting_id,
            versions
        )

        row = conn.execute("""
            SELECT *
            FROM posting_analysis_results
            WHERE posting_id = ?
              AND analysis_key = ?
              AND confirmation_status != 'rejected'
        """, (
            posting_id,
            context["analysis_key"]
        )).fetchone()

        if row is None:

            return None

        result = dict(row)

        result["result"] = json.loads(
            result.pop("result_json")
        )

        result["reused"] = True

        return result

    finally:

        conn.close()


# ============================================================
# 7. 검토 항목 생성
# ============================================================

def build_review_items(result):

    items = []

    groups = [
        ("skill", "review_skills"),
        ("task", "review_tasks"),
        ("rejected", "rejected_skills"),
        ("rejected", "rejected_tasks")
    ]

    for item_type, field in groups:

        for index, item in enumerate(
            result.get(field, [])
        ):

            reasons = []

            if isinstance(item, dict):

                reasons = item.get(
                    "review_reasons", []
                )

            if not reasons:

                reasons = [
                    "추가 검토 필요"
                ]

            items.append({
                "item_type": item_type,
                "item_key": f"{field}:{index}",
                "item_json": to_json(item),
                "review_reason": " / ".join(
                    str(reason)
                    for reason in reasons
                )
            })

    for index, reason in enumerate(
        result.get("review_reasons", [])
    ):

        items.append({
            "item_type": "analysis",
            "item_key": f"analysis:{index}",
            "item_json": to_json({
                "reason": reason
            }),
            "review_reason": str(reason)
        })

    return items


# ============================================================
# 8. 저장 전 안전 검사
# ============================================================

def validate_save_request(
    posting,
    result,
    context,
    test_data
):

    # 명시적으로 실제 데이터임을 전달해야 저장 가능
    if test_data is not False:

        raise ValueError(
            "테스트 데이터는 저장할 수 없습니다."
        )

    if result.get("test_data") is not False:

        raise ValueError(
            "실제 분석 데이터 여부가 확인되지 않았습니다."
        )

    if posting["source"] == "pipeline_test":

        raise ValueError(
            "테스트 출처 공고 저장 금지"
        )

    if result.get("is_confirmed") is not False:

        raise ValueError(
            "미확정 분석 결과만 저장할 수 있습니다."
        )

    if result.get("validation_status") not in [
        "auto_candidate",
        "review_required"
    ]:

        raise ValueError(
            "분석 상태가 올바르지 않습니다."
        )

    for field in ["skills", "job_tasks"]:

        if not isinstance(
            result.get(field), list
        ):

            raise ValueError(
                f"분석 결과 형식 오류: {field}"
            )

    # 분석 대상과 실제 저장 대상이 같은지 확인
    if result.get("posting_id") != posting["posting_id"]:

        raise ValueError(
            "분석 대상 공고 ID 불일치"
        )

    if result.get("content_hash") != context["content_hash"]:

        raise ValueError(
            "공고 원문 해시 불일치"
        )

    if result.get("analysis_key") != context["analysis_key"]:

        raise ValueError(
            "분석 조건 변경 또는 버전 불일치"
        )

    for field in [
        "llm_model",
        "prompt_version",
        "extractor_version",
        "validator_version"
    ]:

        if result.get(field) != context[field]:

            raise ValueError(
                f"분석 버전 불일치: {field}"
            )


# ============================================================
# 9. 분석 결과 및 검토 항목 저장
# ============================================================

def save_analysis(
    posting_id,
    result,
    versions,
    *,
    test_data,
    db_path=DB_PATH
):

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        posting = get_posting(
            conn,
            posting_id
        )

        context = build_analysis_context(
            conn,
            posting_id,
            versions
        )

        validate_save_request(
            posting,
            result,
            context,
            test_data
        )

        existing = conn.execute("""
            SELECT
                analysis_id,
                confirmation_status
            FROM posting_analysis_results
            WHERE posting_id = ?
              AND analysis_key = ?
        """, (
            posting_id,
            context["analysis_key"]
        )).fetchone()

        # 기존 결과를 덮어쓰지 않음
        if existing:

            if existing["confirmation_status"] == "rejected":

                raise ValueError(
                    "기존 반려 결과가 존재합니다. "
                    "재검토 또는 분석 버전 변경이 필요합니다."
                )

            conn.commit()

            return {
                "analysis_id": existing["analysis_id"],
                "saved": False,
                "reused": True
            }

        cursor = conn.execute("""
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
                test_data
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, 'pending', 0
            )
        """, (
            posting_id,
            context["content_hash"],
            context["analysis_key"],
            context["model_version"],
            context["llm_model"],
            context["prompt_version"],
            context["extractor_version"],
            context["validator_version"],
            context["dictionary_version"],
            to_json(result),
            result["validation_status"]
        ))

        analysis_id = cursor.lastrowid

        review_items = build_review_items(result)

        for item in review_items:

            conn.execute("""
                INSERT INTO posting_analysis_reviews (
                    analysis_id,
                    item_type,
                    item_key,
                    item_json,
                    review_reason
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                analysis_id,
                item["item_type"],
                item["item_key"],
                item["item_json"],
                item["review_reason"]
            ))

        conn.execute("""
            INSERT INTO processing_logs (
                posting_id,
                source,
                source_job_id,
                process_type,
                process_status,
                new_value,
                model_version,
                prompt_version,
                message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            posting_id,
            posting["source"],
            posting["source_job_id"],
            "posting_analysis",
            "pending",
            str(analysis_id),
            context["model_version"],
            context["prompt_version"],
            "분석 결과 및 검토 항목 저장"
        ))

        conn.commit()

        return {
            "analysis_id": analysis_id,
            "saved": True,
            "reused": False,
            "review_count": len(review_items),
            "confirmation_status": "pending"
        }

    except Exception:

        conn.rollback()

        raise

    finally:

        conn.close()


# ============================================================
# 10. 미처리 검토 항목 조회
# ============================================================

def get_pending_reviews(db_path=DB_PATH):

    conn = connect_db(db_path)

    try:

        rows = conn.execute("""
            SELECT
                r.analysis_review_id,
                r.analysis_id,
                a.posting_id,
                p.title,
                r.item_type,
                r.item_json,
                r.review_reason,
                r.review_status,
                r.created_at
            FROM posting_analysis_reviews AS r

            JOIN posting_analysis_results AS a
                ON r.analysis_id = a.analysis_id

            JOIN job_postings AS p
                ON a.posting_id = p.posting_id

            WHERE r.review_status = 'pending'
              AND a.confirmation_status = 'pending'

            ORDER BY r.analysis_review_id
        """).fetchall()

        return [
            dict(row) for row in rows
        ]

    finally:

        conn.close()


# ============================================================
# 11. 분석 결과 개수 확인
# ============================================================

def get_counts(db_path):

    conn = connect_db(db_path)

    try:

        return {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            for table in [
                "posting_analysis_results",
                "posting_analysis_reviews",
                "processing_logs"
            ]
        }

    finally:

        conn.close()


# ============================================================
# 12. 임시 DB 복사본 생성
# ============================================================

def copy_database(target_path):

    source = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    target = sqlite3.connect(target_path)

    try:

        source.backup(target)

    finally:

        target.close()
        source.close()


# ============================================================
# 13. 저장 및 재사용 테스트
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 분석 결과 저장 및 재사용 테스트")
    print("=" * 60)

    original_counts = get_counts(DB_PATH)

    print("\n[실제 DB 초기 상태]")
    print(original_counts)

    # 실제 DB가 아닌 임시 복사본에서만 테스트
    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = (
            Path(temp_dir) / "repository_test.db"
        )

        copy_database(test_db)

        print("\n임시 DB 복사 완료")

        conn = connect_db(test_db)

        try:

            posting = conn.execute("""
                SELECT posting_id
                FROM job_postings
                WHERE raw_text IS NOT NULL
                  AND LENGTH(TRIM(raw_text)) > 0
                  AND source != 'pipeline_test'
                LIMIT 1
            """).fetchone()

            if posting is None:

                raise RuntimeError(
                    "테스트 가능한 공고가 없습니다."
                )

            posting_id = posting["posting_id"]

            versions = {
                "model_version": "repository_test",
                "llm_model": "repository_test",
                "prompt_version": "repository_test",
                "extractor_version": "repository_test",
                "validator_version": "repository_test"
            }

            context = build_analysis_context(
                conn,
                posting_id,
                versions
            )

        finally:

            conn.close()

        # 저장 기능 검증용 가상 결과
        # 실제 DB에는 전달하지 않음
        result = {
            **versions,
            "posting_id": posting_id,
            "content_hash": context["content_hash"],
            "analysis_key": context["analysis_key"],
            "test_data": True,
            "skills": [],
            "job_tasks": [],
            "review_skills": [],
            "review_tasks": [],
            "rejected_skills": [],
            "rejected_tasks": [],
            "review_reasons": [
                "저장 기능 테스트"
            ],
            "validation_status": "review_required",
            "is_confirmed": False
        }

        print("\n[1. 테스트 데이터 저장 차단]")

        try:

            save_analysis(
                posting_id,
                result,
                versions,
                test_data=True,
                db_path=test_db
            )

        except ValueError as error:

            print("성공:", error)

        else:

            raise RuntimeError(
                "테스트 데이터 차단 실패"
            )

        # 임시 복사본에서만 정상 저장 조건을 모의 실행
        result["test_data"] = False

        print("\n[2. 분석 결과 저장]")

        saved = save_analysis(
            posting_id,
            result,
            versions,
            test_data=False,
            db_path=test_db
        )

        assert saved["saved"] is True

        print(saved)

        print("\n[3. 중복 저장 방지]")

        duplicate = save_analysis(
            posting_id,
            result,
            versions,
            test_data=False,
            db_path=test_db
        )

        assert duplicate["saved"] is False
        assert duplicate["reused"] is True
        assert duplicate["analysis_id"] == saved["analysis_id"]

        print(duplicate)

        print("\n[4. 기존 분석 결과 재사용]")

        reused = find_existing_analysis(
            posting_id,
            versions,
            db_path=test_db
        )

        assert reused is not None
        assert reused["analysis_id"] == saved["analysis_id"]

        print("재사용 성공:", reused["analysis_id"])

        print("\n[5. 분석 버전 변경 감지]")

        changed_versions = {
            **versions,
            "prompt_version": "repository_test_v2"
        }

        changed = find_existing_analysis(
            posting_id,
            changed_versions,
            db_path=test_db
        )

        assert changed is None

        print("재분석 필요: 정상 감지")

        print("\n[6. 공고 원문 변경 감지]")

        conn = connect_db(test_db)

        try:

            conn.execute("""
                UPDATE job_postings
                SET raw_text = raw_text || ?
                WHERE posting_id = ?
            """, (
                "\n원문 변경 감지 테스트",
                posting_id
            ))

            conn.commit()

        finally:

            conn.close()

        changed_content = find_existing_analysis(
            posting_id,
            versions,
            db_path=test_db
        )

        assert changed_content is None

        print("원문 변경 감지: 성공")

        print("\n[7. 검토 대상 조회]")

        reviews = get_pending_reviews(test_db)

        assert any(
            row["analysis_id"] == saved["analysis_id"]
            for row in reviews
        )

        print("검토 대상:", len(reviews), "건")

        print("\n[8. 임시 DB 무결성 검사]")

        conn = connect_db(test_db)

        try:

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
        print(get_counts(test_db))

    print("\n임시 DB 자동 삭제 완료")

    final_counts = get_counts(DB_PATH)

    assert original_counts == final_counts

    print("\n[실제 DB 최종 상태]")
    print(final_counts)

    print("\n" + "=" * 60)
    print("분석 결과 저장 및 재사용 테스트 완료")
    print("Gemini API 호출 없음")
    print("실제 DB 분석 데이터 추가 없음")
    print("기존 확정 데이터 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()