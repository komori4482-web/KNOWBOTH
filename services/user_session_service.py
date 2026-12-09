import sqlite3
import secrets
import tempfile
import hashlib
from pathlib import Path


# ============================================================
# 1. 프로젝트 경로 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"

SERVICE_VERSION = "0.1.0"


# ============================================================
# 2. DB 연결
# ============================================================

def connect_db(db_path=DB_PATH):

    db_path = Path(db_path).resolve()

    if not db_path.is_file():
        raise FileNotFoundError(db_path)

    conn = sqlite3.connect(
        db_path.as_uri() + "?mode=rw",
        uri=True,
        timeout=30
    )

    conn.row_factory = sqlite3.Row

    # 연쇄 삭제 기능 활성화
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# ============================================================
# 3. 임시 사용자 생성
# ============================================================

def create_user_session(
    profile_name=None,
    *,
    db_path=DB_PATH
):

    # 예측하기 어려운 세션 식별자 생성
    session_id = secrets.token_urlsafe(32)

    if profile_name is not None:

        if not isinstance(profile_name, str):
            raise TypeError("사용자 이름은 문자열이어야 합니다.")

        profile_name = profile_name.strip() or None

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        cursor = conn.execute("""
            INSERT INTO users (
                session_id,
                profile_name
            )
            VALUES (?, ?)
        """, (
            session_id,
            profile_name
        ))

        user_id = cursor.lastrowid

        row = conn.execute("""
            SELECT *
            FROM users
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        conn.commit()

        return dict(row)

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ============================================================
# 4. 사용자 세션 조회
# ============================================================

def get_user_session(
    session_id,
    *,
    db_path=DB_PATH
):

    if not isinstance(session_id, str):
        return None

    if not session_id.strip():
        return None

    conn = connect_db(db_path)

    try:

        row = conn.execute("""
            SELECT
                user_id,
                session_id,
                profile_name,
                created_at
            FROM users
            WHERE session_id = ?
        """, (session_id,)).fetchone()

        return dict(row) if row else None

    finally:

        conn.close()


# ============================================================
# 5. 세션 유효성 검사
# ============================================================

def validate_user_session(
    session_id,
    *,
    db_path=DB_PATH
):

    user = get_user_session(
        session_id,
        db_path=db_path
    )

    return user is not None


# ============================================================
# 6. 임시 사용자 삭제
# ============================================================

def delete_user_session(
    session_id,
    *,
    db_path=DB_PATH
):

    if not isinstance(session_id, str):
        raise TypeError("잘못된 세션 ID입니다.")

    if not session_id.strip():
        raise ValueError("세션 ID가 비어 있습니다.")

    conn = connect_db(db_path)

    try:

        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute("""
            SELECT user_id
            FROM users
            WHERE session_id = ?
        """, (session_id,)).fetchone()

        if row is None:

            conn.rollback()

            return {
                "deleted": False,
                "reason": "session_not_found"
            }

        user_id = row["user_id"]

        # 관련 사용자 데이터도 함께 삭제된다.
        conn.execute("""
            DELETE FROM users
            WHERE user_id = ?
              AND session_id = ?
        """, (
            user_id,
            session_id
        ))

        conn.commit()

        return {
            "deleted": True,
            "user_id": user_id,
            "reason": "session_deleted"
        }

    except Exception:

        conn.rollback()
        raise

    finally:

        conn.close()


# ============================================================
# 7. 테스트용 DB 복사
# ============================================================

def copy_test_database(target_path):

    source = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        target = sqlite3.connect(target_path)

        try:

            source.backup(target)

        finally:

            target.close()

    finally:

        source.close()


# ============================================================
# 8. DB 파일 해시 검사
# ============================================================

def get_database_hash():

    sha256 = hashlib.sha256()

    with open(DB_PATH, "rb") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):

            sha256.update(chunk)

    return sha256.hexdigest()


# ============================================================
# 9. 임시 사용자 관리 테스트
# ============================================================

def run_tests():

    print("=" * 60)
    print("KnowBoth V2 임시 사용자 관리 테스트")
    print("=" * 60)

    before_hash = get_database_hash()

    with tempfile.TemporaryDirectory() as temp_dir:

        test_db = Path(temp_dir) / "test_session.db"

        copy_test_database(test_db)

        print("\n[1] 테스트 DB 복사 완료")

        # 사용자 2명 생성
        user1 = create_user_session(
            "테스트 사용자 1",
            db_path=test_db
        )

        user2 = create_user_session(
            "테스트 사용자 2",
            db_path=test_db
        )

        assert user1["user_id"] != user2["user_id"]

        assert user1["session_id"] != user2["session_id"]

        print("[2] 임시 사용자 생성 성공")

        # 사용자 조회
        found = get_user_session(
            user1["session_id"],
            db_path=test_db
        )

        assert found == user1

        print("[3] 사용자 조회 성공")

        # 세션 검증
        assert validate_user_session(
            user1["session_id"],
            db_path=test_db
        )

        assert not validate_user_session(
            "invalid_session",
            db_path=test_db
        )

        assert not validate_user_session(
            "",
            db_path=test_db
        )

        print("[4] 세션 유효성 검사 성공")

        # 사용자 1 삭제
        result = delete_user_session(
            user1["session_id"],
            db_path=test_db
        )

        assert result["deleted"] is True

        assert not validate_user_session(
            user1["session_id"],
            db_path=test_db
        )

        print("[5] 사용자 삭제 성공")

        # 다른 사용자에게 영향이 없는지 확인
        assert validate_user_session(
            user2["session_id"],
            db_path=test_db
        )

        print("[6] 다른 사용자 데이터 유지 확인")

        # 중복 삭제 검사
        result = delete_user_session(
            user1["session_id"],
            db_path=test_db
        )

        assert result["deleted"] is False

        print("[7] 중복 삭제 방지 성공")

        # 남은 테스트 사용자 삭제
        result = delete_user_session(
            user2["session_id"],
            db_path=test_db
        )

        assert result["deleted"] is True

        # DB 무결성 검사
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

            print("\n[8] DB 무결성 검사:", integrity)

            print(
                "[9] 외래키 위반:",
                len(foreign_keys)
            )

        finally:

            conn.close()

    after_hash = get_database_hash()

    assert before_hash == after_hash

    print("\n[10] 실제 DB 변경 없음")
    print("[11] 임시 테스트 DB 자동 삭제 완료")

    print("\n" + "=" * 60)
    print("임시 사용자 관리 테스트 전체 통과")
    print("=" * 60)


# ============================================================
# 10. 메인 실행
# ============================================================

if __name__ == "__main__":

    run_tests()