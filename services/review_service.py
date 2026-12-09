import sys
import json
import tempfile
from pathlib import Path
from datetime import datetime

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from services.analysis_repository import (
    DB_PATH,
    connect_db,
    copy_database,
    get_posting,
    build_analysis_context,
    save_analysis
)

REVIEW_VERSION = "0.1.0"


# ============================================================
# 1. 미확정 분석 결과 조회
# ============================================================

def get_pending_analyses(db_path=DB_PATH):

    conn = connect_db(db_path)

    try:

        rows = conn.execute("""
            SELECT
                a.analysis_id,
                a.posting_id,
                p.title,
                a.validation_status,
                a.confirmation_status,
                a.created_at
            FROM posting_analysis_results AS a
            JOIN job_postings AS p
                ON a.posting_id = p.posting_id
            WHERE a.confirmation_status = 'pending'
            ORDER BY a.analysis_id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# ============================================================
# 2. 분석 결과 상세 조회
# ============================================================

def get_analysis_detail(analysis_id, db_path=DB_PATH):

    conn = connect_db(db_path)

    try:

        row = conn.execute("""
            SELECT *
            FROM posting_analysis_results
            WHERE analysis_id = ?
        """, (analysis_id,)).fetchone()

        if row is None:
            raise ValueError("존재하지 않는 분석 결과입니다.")

        result = dict(row)

        result["result"] = json.loads(
            result.pop("result_json")
        )

        reviews = conn.execute("""
            SELECT *
            FROM posting_analysis_reviews
            WHERE analysis_id = ?
            ORDER BY analysis_review_id
        """, (analysis_id,)).fetchall()

        result["reviews"] = [
            dict(item) for item in reviews
        ]

        return result

    finally:
        conn.close()


# ============================================================
# 3. 처리 이력 기록
# ============================================================

def write_log(
    conn,
    posting_id,
    process_type,
    process_status,
    previous_value,
    new_value,
    message
):

    posting = get_posting(conn, posting_id)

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
        process_type,
        process_status,
        previous_value,
        new_value,
        message
    ))


# ============================================================
# 4. 검토 항목 승인 및 반려
# ============================================================

def review_item(
    analysis_review_id,
    decision,
    reviewer,
    note="",
    db_path=DB_PATH
):

    if decision not in ["approved", "rejected"]:
        raise ValueError("잘못된 검토 상태입니다.")

    if not reviewer.strip():
        raise ValueError("검토자 이름이 필요합니다.")

    if not note.strip():
        raise ValueError("검토 근거를 입력해야 합니다.")

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute("""
            SELECT
                r.*,
                a.posting_id,
                a.confirmation_status
            FROM posting_analysis_reviews AS r
            JOIN posting_analysis_results AS a
                ON r.analysis_id = a.analysis_id
            WHERE r.analysis_review_id = ?
        """, (analysis_review_id,)).fetchone()

        if row is None:
            raise ValueError("검토 항목이 없습니다.")

        if row["confirmation_status"] != "pending":
            raise ValueError("이미 처리된 분석 결과입니다.")

        if row["review_status"] != "pending":
            raise ValueError("이미 처리된 검토 항목입니다.")

        conn.execute("""
            UPDATE posting_analysis_reviews
            SET
                review_status = ?,
                reviewer = ?,
                review_note = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE analysis_review_id = ?
        """, (
            decision,
            reviewer,
            note,
            analysis_review_id
        ))

        write_log(
            conn,
            row["posting_id"],
            "analysis_item_review",
            decision,
            "pending",
            decision,
            f"검토 ID: {analysis_review_id}, "
            f"검토자: {reviewer}, 근거: {note}"
        )

        conn.commit()

        return {
            "analysis_review_id": analysis_review_id,
            "review_status": decision,
            "reviewer": reviewer
        }

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ============================================================
# 5. 원문 근거 재검증
# ============================================================

def check_evidence(evidence, raw_text):

    return (
        isinstance(evidence, str)
        and bool(evidence.strip())
        and evidence.strip() in raw_text
    )


# ============================================================
# 6. 확정 대상 직무행동 선택
# ============================================================

def select_confirmed_tasks(result, reviews):

    decisions = {
        row["item_key"]: row["review_status"]
        for row in reviews
        if row["item_type"] == "task"
    }

    selected = list(
        result.get("auto_candidate_tasks", [])
    )

    for index, task in enumerate(
        result.get("review_tasks", [])
    ):

        key = f"review_tasks:{index}"

        if decisions.get(key) == "approved":
            selected.append(task)

    # 동일 행동·대상·근거 중복 방지
    unique_tasks = {}

    for task in selected:

        key = (
            task["action_verb"].strip().casefold(),
            task["target_object"].strip().casefold(),
            task["evidence"].strip()
        )

        if key not in unique_tasks:
            unique_tasks[key] = task

        elif unique_tasks[key] != task:
            raise ValueError(
                "중복 직무행동의 내용이 일치하지 않습니다."
            )

    return list(unique_tasks.values())


# ============================================================
# 7. 확정 직무행동 및 역량 DB 반영
# ============================================================

def confirm_analysis(
    analysis_id,
    reviewer,
    note,
    db_path=DB_PATH
):

    if not reviewer.strip():
        raise ValueError("검토자 이름이 필요합니다.")

    if not note.strip():
        raise ValueError("최종 승인 근거가 필요합니다.")

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        analysis = conn.execute("""
            SELECT *
            FROM posting_analysis_results
            WHERE analysis_id = ?
        """, (analysis_id,)).fetchone()

        if analysis is None:
            raise ValueError("분석 결과가 없습니다.")

        if analysis["confirmation_status"] != "pending":
            raise ValueError("이미 처리된 분석 결과입니다.")

        if analysis["test_data"] != 0:
            raise ValueError("테스트 데이터 확정 금지")

        posting_id = analysis["posting_id"]

        posting = get_posting(conn, posting_id)

        if posting["source"] == "pipeline_test":
            raise ValueError("테스트 공고 확정 금지")

        result = json.loads(analysis["result_json"])

        if result.get("test_data") is not False:
            raise ValueError("실제 데이터 여부 확인 실패")

        # 분석 이후 원문 및 분석 조건 변경 확인
        versions = {
            key: analysis[key]
            for key in [
                "model_version",
                "llm_model",
                "prompt_version",
                "extractor_version",
                "validator_version"
            ]
        }

        context = build_analysis_context(
            conn,
            posting_id,
            versions
        )

        if context["analysis_key"] != analysis["analysis_key"]:
            raise ValueError(
                "공고 또는 분석 조건이 변경되었습니다."
            )

        reviews = conn.execute("""
            SELECT *
            FROM posting_analysis_reviews
            WHERE analysis_id = ?
        """, (analysis_id,)).fetchall()

        pending = [
            row for row in reviews
            if row["review_status"] == "pending"
        ]

        if pending:
            raise ValueError(
                f"미처리 검토 항목 {len(pending)}건 존재"
            )

        # 분석 전체가 반려된 경우 확정 금지
        rejected_analysis = [
            row for row in reviews
            if row["item_type"] == "analysis"
            and row["review_status"] == "rejected"
        ]

        if rejected_analysis:
            raise ValueError(
                "분석 전체에 대한 반려 항목이 존재합니다."
            )

        # 기존 확정 데이터 보호
        existing_tasks = conn.execute("""
            SELECT COUNT(*)
            FROM job_tasks
            WHERE posting_id = ?
        """, (posting_id,)).fetchone()[0]

        if existing_tasks:
            raise ValueError(
                "기존 확정 직무행동이 존재합니다. "
                "자동 덮어쓰기를 금지합니다."
            )

        previous_confirmation = conn.execute("""
            SELECT COUNT(*)
            FROM posting_analysis_results
            WHERE posting_id = ?
              AND confirmation_status = 'confirmed'
        """, (posting_id,)).fetchone()[0]

        if previous_confirmation:
            raise ValueError(
                "기존 확정 분석 결과가 존재합니다."
            )

        tasks = select_confirmed_tasks(
            result,
            reviews
        )

        if not tasks:
            raise ValueError("확정할 직무행동이 없습니다.")

        valid_competencies = {
            row[0]
            for row in conn.execute("""
                SELECT competency_id
                FROM competencies
            """)
        }

        task_count = 0
        competency_count = 0

        for task in tasks:

            if not check_evidence(
                task.get("evidence"),
                posting["raw_text"]
            ):
                raise ValueError(
                    "직무행동 원문 근거 검증 실패"
                )

            cursor = conn.execute("""
                INSERT INTO job_tasks (
                    posting_id,
                    task_sentence,
                    action_verb,
                    target_object,
                    task_type,
                    evidence
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                posting_id,
                task["task_sentence"],
                task["action_verb"],
                task["target_object"],
                task.get("task_type"),
                task["evidence"]
            ))

            task_id = cursor.lastrowid
            task_count += 1

            for competency in task.get("competencies", []):

                competency_id = competency["competency_id"]

                if competency_id not in valid_competencies:
                    raise ValueError("존재하지 않는 역량 ID")

                if not check_evidence(
                    competency.get("evidence"),
                    posting["raw_text"]
                ):
                    raise ValueError(
                        "역량 연결 근거 검증 실패"
                    )

                conn.execute("""
                    INSERT INTO task_competency_matrix (
                        task_id,
                        competency_id,
                        connection_strength,
                        evidence
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    task_id,
                    competency_id,
                    None,
                    competency["evidence"]
                ))

                competency_count += 1

        conn.execute("""
            UPDATE posting_analysis_results
            SET
                confirmation_status = 'confirmed',
                confirmed_at = CURRENT_TIMESTAMP,
                confirmed_by = ?
            WHERE analysis_id = ?
        """, (
            reviewer,
            analysis_id
        ))

        write_log(
            conn,
            posting_id,
            "analysis_confirmation",
            "confirmed",
            "pending",
            "confirmed",
            f"분석 ID: {analysis_id}, "
            f"직무행동: {task_count}, "
            f"역량 연결: {competency_count}, "
            f"검토자: {reviewer}, 근거: {note}"
        )

        conn.commit()

        return {
            "analysis_id": analysis_id,
            "posting_id": posting_id,
            "confirmation_status": "confirmed",
            "saved_tasks": task_count,
            "saved_competency_links": competency_count
        }

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ============================================================
# 8. 분석 전체 반려
# ============================================================

def reject_analysis(
    analysis_id,
    reviewer,
    note,
    db_path=DB_PATH
):

    if not reviewer.strip() or not note.strip():
        raise ValueError("검토자와 반려 사유가 필요합니다.")

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute("""
            SELECT *
            FROM posting_analysis_results
            WHERE analysis_id = ?
        """, (analysis_id,)).fetchone()

        if row is None:
            raise ValueError("분석 결과가 없습니다.")

        if row["confirmation_status"] != "pending":
            raise ValueError("이미 처리된 분석 결과입니다.")

        conn.execute("""
            UPDATE posting_analysis_results
            SET
                confirmation_status = 'rejected',
                confirmed_at = CURRENT_TIMESTAMP,
                confirmed_by = ?
            WHERE analysis_id = ?
        """, (reviewer, analysis_id))

        conn.execute("""
            UPDATE posting_analysis_reviews
            SET
                review_status = 'rejected',
                reviewer = ?,
                review_note = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE analysis_id = ?
              AND review_status = 'pending'
        """, (
            reviewer,
            note,
            analysis_id
        ))

        write_log(
            conn,
            row["posting_id"],
            "analysis_confirmation",
            "rejected",
            "pending",
            "rejected",
            note
        )

        conn.commit()

        return {
            "analysis_id": analysis_id,
            "confirmation_status": "rejected"
        }

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ============================================================
# 9. DB 상태 확인
# ============================================================

def get_counts(db_path):

    conn = connect_db(db_path)

    try:

        tables = [
            "job_tasks",
            "task_competency_matrix",
            "posting_analysis_results",
            "posting_analysis_reviews",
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
# 10. 임시 DB 테스트
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 검토 승인 및 확정 테스트")
    print("=" * 60)

    before = get_counts(DB_PATH)

    print("\n[실제 DB 초기 상태]")
    print(before)

    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = Path(temp_dir) / "review_test.db"

        copy_database(test_db)

        print("\n임시 DB 복사 완료")

        conn = connect_db(test_db)

        try:

            row = conn.execute("""
                SELECT posting_id, raw_text
                FROM job_postings AS p
                WHERE raw_text IS NOT NULL
                  AND LENGTH(TRIM(raw_text)) > 0
                  AND source IN ('saramin', 'wanted')
                  AND NOT EXISTS (
                      SELECT 1
                      FROM job_tasks AS t
                      WHERE t.posting_id = p.posting_id
                  )
                  AND NOT EXISTS (
                      SELECT 1
                      FROM posting_analysis_results AS a
                      WHERE a.posting_id = p.posting_id
                        AND a.confirmation_status = 'confirmed'
                  )
                ORDER BY posting_id
                LIMIT 1
            """).fetchone()

            if row is None:
                raise ValueError("테스트 대상 공고 없음")

            posting_id = row["posting_id"]

            evidence = row["raw_text"].strip()[:100]

            competency = conn.execute("""
                SELECT competency_id, competency_name
                FROM competencies
                ORDER BY competency_id
                LIMIT 1
            """).fetchone()

            versions = {
                "model_version": "review_test",
                "llm_model": "review_test",
                "prompt_version": "review_test",
                "extractor_version": "review_test",
                "validator_version": "review_test"
            }

            context = build_analysis_context(
                conn,
                posting_id,
                versions
            )

        finally:
            conn.close()

        # 임시 DB 전용 가상 직무행동
        task = {
            "task_sentence": "저장 기능 검증용 직무행동",
            "action_verb": "검증",
            "target_object": "테스트 데이터",
            "task_type": "test",
            "evidence": evidence,
            "competencies": [
                {
                    "competency_id": competency["competency_id"],
                    "competency_name": competency["competency_name"],
                    "connection_strength": None,
                    "evidence": evidence
                }
            ],
            "review_reasons": ["수동 검토 테스트"]
        }

        result = {
            **versions,
            "posting_id": posting_id,
            "content_hash": context["content_hash"],
            "analysis_key": context["analysis_key"],
            "test_data": False,
            "skills": [],
            "job_tasks": [task],
            "auto_candidate_tasks": [],
            "review_tasks": [task],
            "review_skills": [],
            "rejected_skills": [],
            "rejected_tasks": [],
            "review_reasons": ["분석 전체 검토 테스트"],
            "validation_status": "review_required",
            "is_confirmed": False
        }

        saved = save_analysis(
            posting_id,
            result,
            versions,
            test_data=False,
            db_path=test_db
        )

        analysis_id = saved["analysis_id"]

        print("\n[1. 미확정 분석 저장]")
        print(saved)

        print("\n[2. 미처리 검토 상태 확정 차단]")

        try:

            confirm_analysis(
                analysis_id,
                "test_reviewer",
                "테스트 승인",
                db_path=test_db
            )

        except ValueError as error:
            print("차단 성공:", error)

        else:
            raise RuntimeError("확정 차단 실패")

        print("\n[3. 검토 항목 승인]")

        detail = get_analysis_detail(
            analysis_id,
            test_db
        )

        for review in detail["reviews"]:

            approved = review_item(
                review["analysis_review_id"],
                "approved",
                "test_reviewer",
                "임시 DB 승인 테스트",
                db_path=test_db
            )

            print(approved)

        print("\n[4. 최종 확정 및 DB 반영]")

        confirmed = confirm_analysis(
            analysis_id,
            "test_reviewer",
            "임시 DB 최종 승인 테스트",
            db_path=test_db
        )

        print(confirmed)

        assert confirmed["saved_tasks"] == 1
        assert confirmed["saved_competency_links"] == 1

        print("\n[5. 중복 확정 방지]")

        try:

            confirm_analysis(
                analysis_id,
                "test_reviewer",
                "중복 승인 테스트",
                db_path=test_db
            )

        except ValueError as error:
            print("차단 성공:", error)

        else:
            raise RuntimeError("중복 확정 차단 실패")

        print("\n[6. 분석 전체 반려 테스트]")

        rejected_versions = {
            **versions,
            "prompt_version": "review_rejection_test"
        }

        conn = connect_db(test_db)

        try:

            rejected_context = build_analysis_context(
                conn,
                posting_id,
                rejected_versions
            )

        finally:
            conn.close()

        rejected_result = {
            **result,
            **rejected_versions,
            "analysis_key": rejected_context["analysis_key"]
        }

        saved_rejection = save_analysis(
            posting_id,
            rejected_result,
            rejected_versions,
            test_data=False,
            db_path=test_db
        )

        rejected = reject_analysis(
            saved_rejection["analysis_id"],
            "test_reviewer",
            "임시 DB 반려 테스트",
            db_path=test_db
        )

        print(rejected)

        assert rejected["confirmation_status"] == "rejected"

        print("\n[7. DB 무결성 검사]")

        conn = connect_db(test_db)

        try:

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
    print("검토 승인 및 확정 테스트 완료")
    print("임시 DB 자동 삭제 완료")
    print("Gemini API 호출 없음")
    print("실제 DB 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()