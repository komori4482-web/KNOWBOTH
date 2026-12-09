"""
KnowBoth V2 설문 추천 세션 연동 서비스

- 기존 사용자 세션 서비스 재사용
- 기존 설문 및 추천 서비스 재사용
- 설문 및 추천 결과는 세션 메모리에 보관
- 사용자별 결과 분리
- 명시적인 세션 종료 시 사용자 삭제
- DB 스키마 변경 없음
- Gemini API 사용 없음
"""

import sys
import tempfile

from pathlib import Path
from copy import deepcopy


ROOT_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT_DIR))


from services.user_session_service import (
    DB_PATH,
    connect_db,
    create_user_session,
    get_user_session,
    delete_user_session,
    copy_test_database,
    get_database_hash,
)

from services.assessment_service import (
    recommend_from_user_input,
    get_test_answers,
    get_test_skill_groups,
)


SERVICE_VERSION = "assessment_session_v1.0_draft"

SESSION_KEY = "knowboth_assessment_session"


# ==================================================
# 1. 세션 시작
# ==================================================

def start_assessment_session(
    session_state,
    profile_name=None,
    *,
    db_path=DB_PATH
):

    existing = session_state.get(SESSION_KEY)

    if existing is not None:

        session_id = existing["session_id"]

        user = get_user_session(
            session_id,
            db_path=db_path
        )

        if user is not None:
            return deepcopy(user)

        session_state.pop(SESSION_KEY, None)

    user = create_user_session(
        profile_name,
        db_path=db_path
    )

    session_state[SESSION_KEY] = {
        "session_id": user["session_id"],
        "user_id": user["user_id"],
        "answers": None,
        "skill_groups": None,
        "related_years": None,
        "result": None,
    }

    return deepcopy(user)


# ==================================================
# 2. 사용자 세션 확인
# ==================================================

def require_session(
    session_state,
    *,
    db_path=DB_PATH
):

    session = session_state.get(SESSION_KEY)

    if session is None:

        raise ValueError(
            "시작된 사용자 세션이 없습니다."
        )

    user = get_user_session(
        session["session_id"],
        db_path=db_path
    )

    if user is None:

        session_state.pop(SESSION_KEY, None)

        raise ValueError(
            "유효하지 않은 사용자 세션입니다."
        )

    if user["user_id"] != session["user_id"]:

        session_state.pop(SESSION_KEY, None)

        raise ValueError(
            "사용자 세션 정보가 일치하지 않습니다."
        )

    return session


# ==================================================
# 3. 사용자 설문 및 직무 추천 실행
# ==================================================

def submit_assessment(
    session_state,
    answers,
    skill_groups,
    related_years,
    *,
    draft_mode=False,
    db_path=DB_PATH
):

    session = require_session(
        session_state,
        db_path=db_path
    )

    # 입력값 복사
    answers = deepcopy(answers)

    skill_groups = deepcopy(skill_groups)

    # 기존 추천 서비스 실행
    result = recommend_from_user_input(
        answers=answers,
        skill_groups=skill_groups,
        related_years=related_years,
        draft_mode=draft_mode
    )

    # 계산 도중 세션이 삭제됐는지 재확인
    current = require_session(
        session_state,
        db_path=db_path
    )

    if current is not session:

        raise ValueError(
            "분석 도중 사용자 세션이 변경됐습니다."
        )

    # 정상 계산된 결과만 세션에 저장
    session["answers"] = answers

    session["skill_groups"] = skill_groups

    session["related_years"] = float(
        related_years
    )

    session["result"] = deepcopy(result)

    return deepcopy(result)


# ==================================================
# 4. 기존 설문 응답 조회
# ==================================================

def get_assessment_inputs(
    session_state,
    *,
    db_path=DB_PATH
):

    session = require_session(
        session_state,
        db_path=db_path
    )

    return deepcopy({
        "answers": session["answers"],
        "skill_groups": session["skill_groups"],
        "related_years": session["related_years"],
    })


# ==================================================
# 5. 기존 추천 결과 조회
# ==================================================

def get_assessment_result(
    session_state,
    *,
    db_path=DB_PATH
):

    session = require_session(
        session_state,
        db_path=db_path
    )

    return deepcopy(
        session["result"]
    )


# ==================================================
# 6. 설문 재시작
# ==================================================

def reset_assessment(
    session_state,
    *,
    db_path=DB_PATH
):

    session = require_session(
        session_state,
        db_path=db_path
    )

    session["answers"] = None

    session["skill_groups"] = None

    session["related_years"] = None

    session["result"] = None

    return {
        "reset": True,
        "session_preserved": True,
    }


# ==================================================
# 7. 사용자 세션 종료
# ==================================================

def end_assessment_session(
    session_state,
    *,
    db_path=DB_PATH
):

    session = session_state.get(SESSION_KEY)

    if session is None:

        return {
            "deleted": False,
            "reason": "no_active_session",
        }

    # 기존 사용자 삭제 기능 재사용
    result = delete_user_session(
        session["session_id"],
        db_path=db_path
    )

    # DB 삭제가 완료되거나 이미 삭제된 경우
    # 세션 메모리에서도 제거
    if (
        result["deleted"]
        or result.get("reason")
        == "session_not_found"
    ):

        session_state.pop(
            SESSION_KEY,
            None
        )

    return result


# ==================================================
# 8. 테스트용 DB 검사
# ==================================================

def validate_database(db_path):

    conn = connect_db(db_path)

    try:

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        foreign_keys = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        assert integrity == "ok"

        assert not foreign_keys

    finally:

        conn.close()

    print("[PASS] DB 무결성: ok")

    print("[PASS] 외래키 위반: 0건")


# ==================================================
# 9. 통합 테스트
# ==================================================

def run_tests():

    print("=" * 70)

    print("KnowBoth V2 설문 추천 세션 통합 테스트")

    print("=" * 70)

    before_hash = get_database_hash()

    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = (
            Path(temp_dir)
            / "test_assessment_session.db"
        )

        copy_test_database(test_db)

        print("[PASS] 테스트 DB 복사 완료")

        # 서로 다른 브라우저 세션을 가정
        state1 = {}

        state2 = {}

        # ------------------------------------------
        # 사용자 생성
        # ------------------------------------------

        user1 = start_assessment_session(
            state1,
            "테스트 사용자 1",
            db_path=test_db
        )

        user2 = start_assessment_session(
            state2,
            "테스트 사용자 2",
            db_path=test_db
        )

        assert (
            user1["session_id"]
            != user2["session_id"]
        )

        assert (
            user1["user_id"]
            != user2["user_id"]
        )

        print("[PASS] 사용자별 독립 세션 생성")

        # ------------------------------------------
        # 중복 사용자 생성 방지
        # ------------------------------------------

        reused = start_assessment_session(
            state1,
            db_path=test_db
        )

        assert (
            reused["user_id"]
            == user1["user_id"]
        )

        print("[PASS] 기존 세션 재사용")

        # ------------------------------------------
        # 사용자 1 추천 실행
        # ------------------------------------------

        answers = get_test_answers()

        skill_groups = get_test_skill_groups()

        result1 = submit_assessment(
            session_state=state1,
            answers=answers,
            skill_groups=skill_groups,
            related_years=0,
            draft_mode=True,
            db_path=test_db
        )

        assert len(
            result1["recommendation"]["top3"]
        ) == 3

        assert len(
            result1["recommendation"]["user_vector"]
        ) == 6

        print("[PASS] 사용자 1 설문 추천 완료")

        # ------------------------------------------
        # 사용자 2 결과 분리 확인
        # ------------------------------------------

        assert get_assessment_result(
            state2,
            db_path=test_db
        ) is None

        print("[PASS] 사용자별 추천 결과 분리")

        result2 = submit_assessment(
            session_state=state2,
            answers=answers,
            skill_groups=skill_groups,
            related_years=3,
            draft_mode=True,
            db_path=test_db
        )

        assert (
            result1["career"]["career_score"]
            == 1.0
        )

        assert (
            result2["career"]["career_score"]
            == 4.0
        )

        print("[PASS] 사용자 2 독립 추천 완료")

        # ------------------------------------------
        # 사용자별 결과 출력
        # ------------------------------------------

        for name, result in [
            ("사용자 1", result1),
            ("사용자 2", result2),
        ]:

            print(f"\n[{name} 추천 결과]")

            print(
                "경력:",
                result["career"]["related_years"]
            )

            for item in result[
                "recommendation"
            ]["top3"]:

                print(
                    f"{item['rank']}위 | "
                    f"{item['job_name']} | "
                    f"{item['match_score']:.4f}"
                )

        # ------------------------------------------
        # 세션 결과 재조회
        # ------------------------------------------

        stored = get_assessment_result(
            state1,
            db_path=test_db
        )

        assert stored == result1

        inputs = get_assessment_inputs(
            state1,
            db_path=test_db
        )

        assert inputs["answers"] == answers

        assert (
            inputs["skill_groups"]
            == skill_groups
        )

        print("\n[PASS] 기존 설문 응답 재조회")

        print("[PASS] 기존 추천 결과 재조회")

        # ------------------------------------------
        # 외부 결과 수정 영향 차단
        # ------------------------------------------

        stored["career"]["career_score"] = 999

        assert get_assessment_result(
            state1,
            db_path=test_db
        )["career"]["career_score"] == 1.0

        print("[PASS] 외부 결과 변경 영향 차단")

        # ------------------------------------------
        # 잘못된 설문 입력 차단
        # ------------------------------------------

        invalid_answers = answers.copy()

        invalid_answers.pop(1)

        try:

            submit_assessment(
                session_state=state1,
                answers=invalid_answers,
                skill_groups=skill_groups,
                related_years=0,
                draft_mode=True,
                db_path=test_db
            )

        except ValueError as error:

            print(
                f"[PASS] 잘못된 응답 차단: "
                f"{error}"
            )

        else:

            raise AssertionError(
                "잘못된 응답 차단 실패"
            )

        assert get_assessment_result(
            state1,
            db_path=test_db
        ) == result1

        print("[PASS] 분석 실패 시 기존 결과 유지")

        # ------------------------------------------
        # 설문 재시작
        # ------------------------------------------

        reset = reset_assessment(
            state1,
            db_path=test_db
        )

        assert reset["reset"]

        assert get_assessment_result(
            state1,
            db_path=test_db
        ) is None

        assert get_user_session(
            user1["session_id"],
            db_path=test_db
        ) is not None

        print("[PASS] 설문 초기화 및 세션 유지")

        # ------------------------------------------
        # 사용자 1 종료
        # ------------------------------------------

        deleted = end_assessment_session(
            state1,
            db_path=test_db
        )

        assert deleted["deleted"]

        assert SESSION_KEY not in state1

        assert get_user_session(
            user1["session_id"],
            db_path=test_db
        ) is None

        print("[PASS] 사용자 1 DB 세션 삭제")

        print("[PASS] 사용자 1 메모리 삭제")

        # ------------------------------------------
        # 종료된 사용자 접근 차단
        # ------------------------------------------

        try:

            get_assessment_result(
                state1,
                db_path=test_db
            )

        except ValueError:

            print("[PASS] 종료된 세션 접근 차단")

        else:

            raise AssertionError(
                "종료된 세션 접근 차단 실패"
            )

        # ------------------------------------------
        # 다른 사용자 유지 확인
        # ------------------------------------------

        assert get_assessment_result(
            state2,
            db_path=test_db
        ) == result2

        assert get_user_session(
            user2["session_id"],
            db_path=test_db
        ) is not None

        print("[PASS] 사용자 2 데이터 정상 유지")

        # ------------------------------------------
        # 사용자 2 종료
        # ------------------------------------------

        deleted = end_assessment_session(
            state2,
            db_path=test_db
        )

        assert deleted["deleted"]

        assert SESSION_KEY not in state2

        print("[PASS] 사용자 2 세션 삭제")

        # ------------------------------------------
        # 중복 종료 방지
        # ------------------------------------------

        duplicate = end_assessment_session(
            state2,
            db_path=test_db
        )

        assert not duplicate["deleted"]

        print("[PASS] 중복 세션 종료 처리")

        # ------------------------------------------
        # 테스트 사용자 잔여 기록 확인
        # ------------------------------------------

        conn = connect_db(test_db)

        try:

            count = conn.execute("""
                SELECT COUNT(*)
                FROM users
                WHERE session_id IN (?, ?)
            """, (
                user1["session_id"],
                user2["session_id"],
            )).fetchone()[0]

            assert count == 0

        finally:

            conn.close()

        print("[PASS] 테스트 사용자 잔여 기록 0건")

        validate_database(test_db)

    after_hash = get_database_hash()

    assert before_hash == after_hash

    print("\n" + "=" * 70)

    print("최종 검증")

    print("=" * 70)

    print("[PASS] 설문 추천 세션 통합")

    print("[PASS] 사용자별 데이터 분리")

    print("[PASS] 설문 및 추천 결과 유지")

    print("[PASS] 명시적 사용자 세션 종료")

    print("[PASS] 실제 DB 파일 해시 변경 없음")

    print("[PASS] 임시 테스트 DB 삭제 완료")

    print("기존 DB 스키마 변경 없음")

    print("기존 추천 알고리즘 변경 없음")

    print("Gemini API 사용 없음")

    print("브라우저 자동 종료 감지는 웹 연동 필요")

    print("잠정 점수 기반 분석")

    print("=" * 70)


if __name__ == "__main__":

    run_tests()