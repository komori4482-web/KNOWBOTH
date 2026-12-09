import sys
import json
import hashlib
from pathlib import Path

# ============================================================
# 1. 프로젝트 경로 및 기존 모듈 연결
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT_DIR))

from services.user_session_service import (
    DB_PATH,
    connect_db,
    create_user_session,
    copy_test_database,
    get_database_hash
)

REPOSITORY_VERSION = "0.1.0"


# ============================================================
# 2. 공통 함수
# ============================================================

def to_json(value):

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False
    )


def normalize_skill_type(value):

    value = str(value or "").strip().lower()

    if value in ("hard", "hard_skill", "하드스킬"):
        return "hard"

    if value in ("soft", "soft_skill", "소프트스킬"):
        return "soft"

    return "unknown"


def normalize_requirement(value):

    if value in (
        "required",
        "preferred",
        "mentioned",
        "unknown"
    ):
        return value

    return "unknown"


def evidence_text(value):

    if isinstance(value, list):

        return "\n".join(
            str(item) for item in value
        )

    return str(value or "")


def get_user(conn, session_id):

    row = conn.execute("""
        SELECT user_id
        FROM users
        WHERE session_id = ?
    """, (session_id,)).fetchone()

    if row is None:
        raise ValueError("유효하지 않은 사용자 세션입니다.")

    return row["user_id"]


# ============================================================
# 3. 저장 요청 검증
# ============================================================

def validate_result(result):

    if not isinstance(result, dict):
        raise TypeError("분석 결과는 딕셔너리여야 합니다.")

    if result.get("analysis_type") != "user_posting":
        raise ValueError("사용자 분석 결과만 저장할 수 있습니다.")

    if result.get("market_statistics_included") is not False:
        raise ValueError("채용시장 통계 반영은 허용되지 않습니다.")

    raw_text = result.get("raw_text")

    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("공고 원문이 없습니다.")

    content_hash = hashlib.sha256(
        raw_text.strip().encode("utf-8")
    ).hexdigest()

    if content_hash != result.get("content_hash"):
        raise ValueError("공고 본문 해시가 일치하지 않습니다.")

    allowed_statuses = (
        "completed",
        "completed_with_warnings",
        "detail_analysis_failed",
        "llm_waiting",
        "non_ai_candidate",
        "review_required"
    )

    if result.get("analysis_status") not in allowed_statuses:
        raise ValueError("저장할 수 없는 분석 상태입니다.")

    for key in ("skills", "job_tasks", "competencies"):

        if not isinstance(result.get(key), list):
            raise ValueError(f"잘못된 분석 데이터: {key}")

    if result["analysis_status"] in (
        "completed",
        "completed_with_warnings"
    ):

        if result.get("llm_completed") is not True:
            raise ValueError("상세 분석이 완료되지 않았습니다.")

    return True


# ============================================================
# 4. 사용자 입력 공고 저장
# ============================================================

def save_user_posting(conn, user_id, result):

    existing = conn.execute("""
        SELECT user_posting_id
        FROM user_job_postings
        WHERE user_id = ?
          AND content_hash = ?
    """, (
        user_id,
        result["content_hash"]
    )).fetchone()

    # 동일 사용자의 동일 본문은 재사용

    if existing:

        return existing["user_posting_id"], True

    cursor = conn.execute("""
        INSERT INTO user_job_postings (
            user_id,
            title,
            company,
            raw_text,
            clean_text,
            content_hash,
            input_type
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        result.get("title"),
        result.get("company"),
        result["raw_text"],
        result.get("clean_text"),
        result["content_hash"],
        "text"
    ))

    return cursor.lastrowid, False


# ============================================================
# 5. 분석 결과 저장
# ============================================================

def save_analysis_record(
    conn,
    user_posting_id,
    result,
    result_json
):

    classification = result.get("classification") or {}

    detail = result.get("detail_analysis") or {}

    relevance = result.get("ai_relevance") or {}

    # 사용자에게 제공하는 분석은 참고용으로 유지

    review_required = 1

    cursor = conn.execute("""
        INSERT INTO user_posting_analysis (
            user_posting_id,
            predicted_job_id,
            prediction_confidence,
            second_job_id,
            second_confidence,
            ai_relevance_status,
            classification_status,
            llm_result_json,
            analysis_status,
            review_required,
            model_version,
            llm_provider,
            llm_model,
            prompt_version,
            error_message
        )
        VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?
        )
    """, (
        user_posting_id,

        classification.get("predicted_job_id"),
        classification.get("confidence"),

        classification.get("second_job_id"),
        classification.get("second_confidence"),

        relevance.get("ai_relevance_status"),

        classification.get("classification_status"),

        result_json,

        result["analysis_status"],

        review_required,

        classification.get("model_version"),

        detail.get("llm_provider"),
        detail.get("llm_model"),
        detail.get("prompt_version"),

        result.get("error_type")
    ))

    return cursor.lastrowid


# ============================================================
# 6. 추출 기술 저장
# ============================================================

def save_skills(conn, analysis_id, skills):

    count = 0

    seen = set()

    for skill in skills:

        skill_name = str(
            skill.get("skill_name") or ""
        ).strip()

        if not skill_name:
            continue

        skill_id = skill.get("skill_id")

        skill_type = normalize_skill_type(
            skill.get("skill_type")
        )

        requirement = normalize_requirement(
            skill.get("requirement_type")
        )

        key = (
            skill_name.casefold(),
            skill_type,
            requirement
        )

        if key in seen:
            continue

        seen.add(key)

        # 기존 기술 사전 등록 여부 확인

        dictionary_matched = 0

        if skill_id:

            exists = conn.execute("""
                SELECT skill_id
                FROM skills
                WHERE skill_id = ?
            """, (skill_id,)).fetchone()

            if exists:
                dictionary_matched = 1

            else:
                skill_id = None

        conn.execute("""
            INSERT INTO user_posting_skills (
                analysis_id,
                skill_id,
                extracted_skill_name,
                skill_type,
                requirement_type,
                evidence,
                dictionary_matched,
                review_required
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            analysis_id,
            skill_id,
            skill_name,
            skill_type,
            requirement,
            evidence_text(skill.get("evidence")),
            dictionary_matched,
            int(bool(
                skill.get("review_required", True)
            ))
        ))

        count += 1

    return count


# ============================================================
# 7. 직무행동 및 공통 역량 저장
# ============================================================

def save_tasks(conn, analysis_id, tasks):

    task_count = 0

    competency_count = 0

    for task in tasks:

        sentence = str(
            task.get("task_sentence") or ""
        ).strip()

        if not sentence:
            continue

        cursor = conn.execute("""
            INSERT INTO user_posting_tasks (
                analysis_id,
                task_sentence,
                action_verb,
                target_object,
                task_type,
                evidence,
                review_required
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            analysis_id,
            sentence,
            task.get("action_verb"),
            task.get("target_object"),
            task.get("task_type"),
            evidence_text(task.get("evidence")),
            int(bool(
                task.get("review_required", True)
            ))
        ))

        user_task_id = cursor.lastrowid

        task_count += 1

        seen = set()

        for competency in task.get("competencies", []):

            competency_id = competency.get(
                "competency_id"
            )

            if competency_id is None:
                continue

            if competency_id in seen:
                continue

            exists = conn.execute("""
                SELECT competency_id
                FROM competencies
                WHERE competency_id = ?
            """, (competency_id,)).fetchone()

            if not exists:

                raise ValueError(
                    f"존재하지 않는 역량 ID: {competency_id}"
                )

            seen.add(competency_id)

            conn.execute("""
                INSERT INTO user_posting_competencies (
                    user_task_id,
                    competency_id,
                    connection_strength,
                    evidence,
                    mapping_method,
                    mapping_version,
                    review_required
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                user_task_id,
                competency_id,

                # 역량 점수 산정 전까지 NULL 유지
                None,

                evidence_text(
                    competency.get("evidence")
                ),

                "gemini",

                REPOSITORY_VERSION,

                int(bool(
                    competency.get(
                        "review_required",
                        True
                    )
                ))
            ))

            competency_count += 1

    return task_count, competency_count


# ============================================================
# 8. 사용자 분석 결과 통합 저장
# ============================================================

def save_user_analysis(
    session_id,
    result,
    *,
    db_path=DB_PATH
):

    validate_result(result)

    # 저장 상태를 원본 분석 결과와 구분
    payload = dict(result)

    payload["database_saved"] = True

    payload["repository_version"] = REPOSITORY_VERSION

    result_json = to_json(payload)

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        user_id = get_user(
            conn,
            session_id
        )

        user_posting_id, posting_reused = save_user_posting(
            conn,
            user_id,
            result
        )

        # 완전히 동일한 분석 결과의 중복 저장 방지

        existing = conn.execute("""
            SELECT analysis_id
            FROM user_posting_analysis
            WHERE user_posting_id = ?
              AND llm_result_json = ?
        """, (
            user_posting_id,
            result_json
        )).fetchone()

        if existing:

            conn.commit()

            return {
                "saved": False,
                "reused": True,
                "user_posting_id": user_posting_id,
                "analysis_id": existing["analysis_id"],
                "database_saved": True
            }

        analysis_id = save_analysis_record(
            conn,
            user_posting_id,
            result,
            result_json
        )

        skill_count = save_skills(
            conn,
            analysis_id,
            result["skills"]
        )

        task_count, competency_count = save_tasks(
            conn,
            analysis_id,
            result["job_tasks"]
        )

        conn.commit()

        return {
            "saved": True,
            "reused": False,
            "posting_reused": posting_reused,

            "user_id": user_id,
            "user_posting_id": user_posting_id,
            "analysis_id": analysis_id,

            "saved_skills": skill_count,
            "saved_tasks": task_count,
            "saved_competency_links": competency_count,

            "database_saved": True,
            "market_statistics_included": False
        }

    except Exception:

        conn.rollback()

        raise

    finally:

        conn.close()


# ============================================================
# 9. 사용자 분석 목록 조회
# ============================================================

def get_user_analyses(
    session_id,
    *,
    db_path=DB_PATH
):

    conn = connect_db(db_path)

    try:

        user_id = get_user(
            conn,
            session_id
        )

        rows = conn.execute("""
            SELECT
                a.analysis_id,
                p.user_posting_id,
                p.title,
                a.predicted_job_id,
                j.job_name AS predicted_job_name,
                a.prediction_confidence,
                a.analysis_status,
                a.created_at

            FROM user_posting_analysis a

            JOIN user_job_postings p
                ON a.user_posting_id = p.user_posting_id

            LEFT JOIN jobs j
                ON a.predicted_job_id = j.job_id

            WHERE p.user_id = ?

            ORDER BY a.analysis_id DESC
        """, (user_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:

        conn.close()


# ============================================================
# 10. 사용자 개별 분석 상세 조회
# ============================================================

def get_user_analysis(
    session_id,
    analysis_id,
    *,
    db_path=DB_PATH
):

    conn = connect_db(db_path)

    try:

        user_id = get_user(
            conn,
            session_id
        )

        row = conn.execute("""
            SELECT
                a.analysis_id,
                a.llm_result_json

            FROM user_posting_analysis a

            JOIN user_job_postings p
                ON a.user_posting_id = p.user_posting_id

            WHERE p.user_id = ?
              AND a.analysis_id = ?
        """, (
            user_id,
            analysis_id
        )).fetchone()

        if row is None:
            return None

        result = json.loads(
            row["llm_result_json"]
        )

        result["analysis_id"] = row["analysis_id"]

        return result

    finally:

        conn.close()


# ============================================================
# 11. 테스트 데이터 생성
# ============================================================

def create_mock_result(conn):

    skill = conn.execute("""
        SELECT skill_id, skill_name
        FROM skills
        WHERE lower(skill_name) = 'python'
        LIMIT 1
    """).fetchone()

    competency = conn.execute("""
        SELECT competency_id, competency_name
        FROM competencies
        WHERE competency_name = '문제 해결'
        LIMIT 1
    """).fetchone()

    if not skill or not competency:
        raise ValueError("테스트용 기준 데이터가 없습니다.")

    raw_text = (
        "Python을 활용하여 머신러닝 모델을 개발하고 "
        "모델 성능 문제를 분석하고 해결합니다."
    )

    evidence = "모델 성능 문제를 분석하고 해결합니다."

    return {
        "analysis_type": "user_posting",
        "title": "테스트 ML 엔지니어",
        "raw_text": raw_text,
        "clean_text": raw_text,

        "content_hash": hashlib.sha256(
            raw_text.strip().encode("utf-8")
        ).hexdigest(),

        "ai_relevance": {
            "ai_relevance_status": "ai_related"
        },

        "classification": {
            "predicted_job_id": "JOB-01",
            "confidence": 0.85,
            "classification_status": "auto_candidate",
            "model_version": "mock_test"
        },

        "detail_analysis": {
            "llm_provider": "mock",
            "llm_model": "mock_test",
            "prompt_version": "mock_test"
        },

        "skills": [
            {
                "skill_id": skill["skill_id"],
                "skill_name": skill["skill_name"],
                "skill_type": "hard",
                "requirement_type": "mentioned",
                "evidence": ["Python을 활용하여"],
                "review_required": True
            }
        ],

        "job_tasks": [
            {
                "task_sentence": "모델 성능 문제 해결",
                "action_verb": "해결",
                "target_object": "모델 성능 문제",
                "task_type": "문제 해결",
                "evidence": evidence,
                "review_required": True,

                "competencies": [
                    {
                        "competency_id": competency[
                            "competency_id"
                        ],
                        "competency_name": competency[
                            "competency_name"
                        ],
                        "connection_strength": None,
                        "evidence": evidence
                    }
                ]
            }
        ],

        "competencies": [
            {
                "competency_id": competency[
                    "competency_id"
                ],
                "competency_name": competency[
                    "competency_name"
                ]
            }
        ],

        "llm_completed": True,
        "analysis_status": "completed_with_warnings",
        "database_saved": False,
        "market_statistics_included": False,
        "is_confirmed": False,
        "test_data": True
    }


# ============================================================
# 12. DB 저장 및 조회 테스트
# ============================================================

def run_tests():

    import tempfile

    print("=" * 60)
    print("KnowBoth V2 사용자 분석 저장 테스트")
    print("=" * 60)

    before_hash = get_database_hash()

    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = Path(temp_dir) / "test_analysis.db"

        copy_test_database(test_db)

        print("\n[1] 임시 테스트 DB 생성 완료")

        user1 = create_user_session(
            "테스트 사용자 1",
            db_path=test_db
        )

        user2 = create_user_session(
            "테스트 사용자 2",
            db_path=test_db
        )

        conn = connect_db(test_db)

        try:

            result = create_mock_result(conn)

            market_count_before = conn.execute("""
                SELECT COUNT(*) FROM job_postings
            """).fetchone()[0]

        finally:

            conn.close()

        print("[2] 사용자 및 테스트 분석 데이터 생성 완료")

        saved = save_user_analysis(
            user1["session_id"],
            result,
            db_path=test_db
        )

        assert saved["saved"] is True

        assert saved["saved_skills"] == 1

        assert saved["saved_tasks"] == 1

        assert saved["saved_competency_links"] == 1

        print("[3] 사용자 분석 결과 저장 성공")

        print(json.dumps(
            saved,
            ensure_ascii=False,
            indent=2
        ))

        # 동일 분석 결과 중복 저장 검사

        duplicate = save_user_analysis(
            user1["session_id"],
            result,
            db_path=test_db
        )

        assert duplicate["reused"] is True

        assert duplicate["analysis_id"] == saved["analysis_id"]

        print("\n[4] 동일 분석 중복 저장 방지 성공")

        # 사용자 분석 목록 조회

        analyses = get_user_analyses(
            user1["session_id"],
            db_path=test_db
        )

        assert len(analyses) == 1

        print("[5] 사용자 분석 목록 조회 성공")

        # 사용자 상세 분석 조회

        detail = get_user_analysis(
            user1["session_id"],
            saved["analysis_id"],
            db_path=test_db
        )

        assert detail is not None

        assert detail["database_saved"] is True

        assert detail["raw_text"] == result["raw_text"]

        print("[6] 사용자 분석 상세 조회 성공")

        # 다른 사용자의 데이터 접근 방지

        other_detail = get_user_analysis(
            user2["session_id"],
            saved["analysis_id"],
            db_path=test_db
        )

        assert other_detail is None

        assert get_user_analyses(
            user2["session_id"],
            db_path=test_db
        ) == []

        print("[7] 다른 사용자 분석 데이터 접근 차단 성공")

        # 잘못된 세션의 저장 요청 차단

        try:

            save_user_analysis(
                "invalid_session",
                result,
                db_path=test_db
            )

        except ValueError:

            print("[8] 잘못된 세션 저장 요청 차단 성공")

        else:

            raise AssertionError("잘못된 세션 차단 실패")

        # 트랜잭션 롤백 검증

        invalid_result = json.loads(
            to_json(result)
        )

        invalid_result["job_tasks"][0]["competencies"][0][
            "competency_id"
        ] = -999

        try:

            save_user_analysis(
                user1["session_id"],
                invalid_result,
                db_path=test_db
            )

        except ValueError:

            print("[9] 잘못된 역량 ID 저장 차단 성공")

        else:

            raise AssertionError("잘못된 역량 저장 차단 실패")

        assert len(get_user_analyses(
            user1["session_id"],
            db_path=test_db
        )) == 1

        print("[10] 저장 실패 시 Rollback 확인")

        # DB 저장 현황 확인

        conn = connect_db(test_db)

        try:

            print("\n[사용자 분석 테이블 저장 현황]")

            tables = (
                "user_job_postings",
                "user_posting_analysis",
                "user_posting_skills",
                "user_posting_tasks",
                "user_posting_competencies"
            )

            for table in tables:

                count = conn.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]

                print(f"{table}: {count}건")

            market_count_after = conn.execute("""
                SELECT COUNT(*) FROM job_postings
            """).fetchone()[0]

            assert market_count_before == market_count_after

            print("\n[11] 기존 채용공고 데이터 수 유지")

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

            print("[12] DB 무결성 검사:", integrity)

            print("[13] 외래키 위반:", len(foreign_keys))

        finally:

            conn.close()

    after_hash = get_database_hash()

    assert before_hash == after_hash

    print("\n[14] 실제 DB 변경 없음")
    print("[15] 임시 테스트 DB 자동 삭제 완료")
    print("[16] Gemini API 호출 없음")

    print("\n" + "=" * 60)
    print("사용자 분석 저장 및 조회 테스트 전체 통과")
    print("=" * 60)


# ============================================================
# 13. 메인 실행
# ============================================================

if __name__ == "__main__":

    run_tests()