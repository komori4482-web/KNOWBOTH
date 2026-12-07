
import sqlite3
from pathlib import Path
from datetime import datetime


# ============================================================
# 1. 프로젝트 경로 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"
BACKUP_DIR = ROOT_DIR / "backup"

BACKUP_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# 2. 추가할 테이블 목록
# ============================================================

NEW_TABLES = [
    "user_job_postings",
    "user_posting_analysis",
    "user_posting_skills",
    "user_posting_tasks",
    "user_posting_competencies",
    "user_posting_comparisons"
]


# ============================================================
# 3. 사용자 채용공고 분석용 SQL
# ============================================================

SCHEMA_SQL = """

-- 1. 사용자가 입력한 채용공고

CREATE TABLE IF NOT EXISTS user_job_postings (

    user_posting_id INTEGER PRIMARY KEY,

    user_id INTEGER NOT NULL,

    title TEXT,

    company TEXT,

    raw_text TEXT NOT NULL
        CHECK (length(trim(raw_text)) > 0),

    clean_text TEXT,

    content_hash TEXT NOT NULL,

    input_type TEXT NOT NULL DEFAULT 'text',

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (user_id, content_hash),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE CASCADE
);


-- 2. 머신러닝 및 LLM 분석 결과

CREATE TABLE IF NOT EXISTS user_posting_analysis (

    analysis_id INTEGER PRIMARY KEY,

    user_posting_id INTEGER NOT NULL,

    predicted_job_id TEXT,

    prediction_confidence REAL
        CHECK (
            prediction_confidence >= 0
            AND prediction_confidence <= 1
        ),

    second_job_id TEXT,

    second_confidence REAL
        CHECK (
            second_confidence >= 0
            AND second_confidence <= 1
        ),

    ai_relevance_status TEXT,

    classification_status TEXT,

    experience_level TEXT,

    required_years_min REAL
        CHECK (required_years_min >= 0),

    required_years_max REAL
        CHECK (required_years_max >= 0),

    job_summary TEXT,

    llm_result_json TEXT,

    analysis_status TEXT NOT NULL DEFAULT 'pending',

    review_required INTEGER NOT NULL DEFAULT 1
        CHECK (review_required IN (0, 1)),

    model_version TEXT,

    llm_provider TEXT,

    llm_model TEXT,

    prompt_version TEXT,

    error_message TEXT,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    CHECK (
        required_years_max IS NULL
        OR required_years_min IS NULL
        OR required_years_max >= required_years_min
    ),

    FOREIGN KEY (user_posting_id)
        REFERENCES user_job_postings(user_posting_id)
        ON DELETE CASCADE,

    FOREIGN KEY (predicted_job_id)
        REFERENCES jobs(job_id),

    FOREIGN KEY (second_job_id)
        REFERENCES jobs(job_id)
);


-- 3. 채용공고 요구 기술

CREATE TABLE IF NOT EXISTS user_posting_skills (

    posting_skill_id INTEGER PRIMARY KEY,

    analysis_id INTEGER NOT NULL,

    skill_id TEXT,

    extracted_skill_name TEXT NOT NULL,

    skill_type TEXT NOT NULL
        CHECK (
            skill_type IN ('hard', 'soft', 'unknown')
        ),

    requirement_type TEXT
        CHECK (
            requirement_type IN (
                'required',
                'preferred',
                'mentioned',
                'unknown'
            )
        ),

    evidence TEXT,

    dictionary_matched INTEGER DEFAULT 0
        CHECK (dictionary_matched IN (0, 1)),

    review_required INTEGER DEFAULT 1
        CHECK (review_required IN (0, 1)),

    UNIQUE (
        analysis_id,
        extracted_skill_name,
        skill_type,
        requirement_type
    ),

    FOREIGN KEY (analysis_id)
        REFERENCES user_posting_analysis(analysis_id)
        ON DELETE CASCADE,

    FOREIGN KEY (skill_id)
        REFERENCES skills(skill_id)
);


-- 4. 채용공고 직무행동

CREATE TABLE IF NOT EXISTS user_posting_tasks (

    user_task_id INTEGER PRIMARY KEY,

    analysis_id INTEGER NOT NULL,

    task_sentence TEXT NOT NULL,

    action_verb TEXT,

    target_object TEXT,

    task_type TEXT,

    evidence TEXT,

    review_required INTEGER DEFAULT 1
        CHECK (review_required IN (0, 1)),

    FOREIGN KEY (analysis_id)
        REFERENCES user_posting_analysis(analysis_id)
        ON DELETE CASCADE
);


-- 5. 직무행동과 공통 역량 연결

CREATE TABLE IF NOT EXISTS user_posting_competencies (

    user_task_id INTEGER NOT NULL,

    competency_id INTEGER NOT NULL,

    connection_strength REAL
        CHECK (
            connection_strength >= 0
            AND connection_strength <= 1
        ),

    evidence TEXT,

    mapping_method TEXT,

    mapping_version TEXT,

    review_required INTEGER DEFAULT 1
        CHECK (review_required IN (0, 1)),

    PRIMARY KEY (
        user_task_id,
        competency_id
    ),

    FOREIGN KEY (user_task_id)
        REFERENCES user_posting_tasks(user_task_id)
        ON DELETE CASCADE,

    FOREIGN KEY (competency_id)
        REFERENCES competencies(competency_id)
);


-- 6. 사용자 역량과 채용공고 요구 역량 비교

CREATE TABLE IF NOT EXISTS user_posting_comparisons (

    analysis_id INTEGER NOT NULL,

    competency_id INTEGER NOT NULL,

    user_score REAL
        CHECK (user_score >= 0 AND user_score <= 1),

    required_score REAL
        CHECK (
            required_score >= 0
            AND required_score <= 1
        ),

    gap_score REAL
        CHECK (gap_score >= -1 AND gap_score <= 1),

    comparison_status TEXT,

    recommendation TEXT,

    algorithm_version TEXT,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (
        analysis_id,
        competency_id
    ),

    FOREIGN KEY (analysis_id)
        REFERENCES user_posting_analysis(analysis_id)
        ON DELETE CASCADE,

    FOREIGN KEY (competency_id)
        REFERENCES competencies(competency_id)
);


-- 조회 속도 개선용 인덱스

CREATE INDEX IF NOT EXISTS idx_user_postings_user
ON user_job_postings(user_id);

CREATE INDEX IF NOT EXISTS idx_user_postings_hash
ON user_job_postings(content_hash);

CREATE INDEX IF NOT EXISTS idx_user_analysis_posting
ON user_posting_analysis(user_posting_id);

CREATE INDEX IF NOT EXISTS idx_user_posting_skills_analysis
ON user_posting_skills(analysis_id);

CREATE INDEX IF NOT EXISTS idx_user_posting_tasks_analysis
ON user_posting_tasks(analysis_id);

CREATE INDEX IF NOT EXISTS idx_user_posting_competency_id
ON user_posting_competencies(competency_id);

"""


# ============================================================
# 4. DB 연결
# ============================================================

def connect_db():

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"기존 DB를 찾을 수 없습니다: {DB_PATH}"
        )

    conn = sqlite3.connect(DB_PATH)

    conn.execute("PRAGMA foreign_keys = ON")

    return conn


# ============================================================
# 5. 기존 테이블 조회
# ============================================================

def get_tables(conn):

    rows = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """).fetchall()

    return [row[0] for row in rows]


# ============================================================
# 6. 기존 테이블 데이터 개수 확인
# ============================================================

def get_table_counts(conn, tables):

    counts = {}

    for table in tables:

        safe_name = table.replace('"', '""')

        count = conn.execute(
            f'SELECT COUNT(*) FROM "{safe_name}"'
        ).fetchone()[0]

        counts[table] = count

    return counts


# ============================================================
# 7. 기존 DB 백업
# ============================================================

def backup_database(conn):

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_path = (
        BACKUP_DIR
        / f"knowboth_v2_before_user_analysis_{timestamp}.db"
    )

    backup_conn = sqlite3.connect(backup_path)

    try:
        conn.backup(backup_conn)
    finally:
        backup_conn.close()

    return backup_path


# ============================================================
# 8. 자동 삭제 기능 테스트
# ============================================================

def test_cascade_delete(conn):

    # 테스트 데이터는 실제 DB에 남기지 않는다.
    conn.execute("SAVEPOINT cascade_test")

    try:

        session_id = (
            "CASCADE_TEST_"
            + datetime.now().strftime("%Y%m%d%H%M%S%f")
        )

        # 임시 사용자 생성

        cursor = conn.execute("""
            INSERT INTO users (
                session_id,
                profile_name
            )
            VALUES (?, ?)
        """, (
            session_id,
            "삭제 기능 테스트"
        ))

        user_id = cursor.lastrowid

        # 사용자 채용공고 생성

        cursor = conn.execute("""
            INSERT INTO user_job_postings (
                user_id,
                title,
                raw_text,
                content_hash
            )
            VALUES (?, ?, ?, ?)
        """, (
            user_id,
            "테스트 채용공고",
            "Python을 활용한 모델 개발",
            session_id
        ))

        user_posting_id = cursor.lastrowid

        # 분석 결과 생성

        cursor = conn.execute("""
            INSERT INTO user_posting_analysis (
                user_posting_id,
                predicted_job_id,
                prediction_confidence,
                analysis_status
            )
            VALUES (?, ?, ?, ?)
        """, (
            user_posting_id,
            "JOB-01",
            0.90,
            "test"
        ))

        analysis_id = cursor.lastrowid

        # 기술 생성

        cursor = conn.execute("""
            INSERT INTO user_posting_skills (
                analysis_id,
                extracted_skill_name,
                skill_type,
                requirement_type
            )
            VALUES (?, ?, ?, ?)
        """, (
            analysis_id,
            "Python",
            "hard",
            "required"
        ))

        posting_skill_id = cursor.lastrowid

        # 직무행동 생성

        cursor = conn.execute("""
            INSERT INTO user_posting_tasks (
                analysis_id,
                task_sentence,
                action_verb,
                target_object
            )
            VALUES (?, ?, ?, ?)
        """, (
            analysis_id,
            "머신러닝 모델 개발",
            "개발",
            "머신러닝 모델"
        ))

        user_task_id = cursor.lastrowid

        # 공통 역량 연결

        conn.execute("""
            INSERT INTO user_posting_competencies (
                user_task_id,
                competency_id,
                connection_strength,
                evidence
            )
            VALUES (?, ?, ?, ?)
        """, (
            user_task_id,
            1,
            0.8,
            "테스트용 근거"
        ))

        # 역량 비교 결과 생성

        conn.execute("""
            INSERT INTO user_posting_comparisons (
                analysis_id,
                competency_id,
                user_score,
                required_score,
                gap_score
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            analysis_id,
            1,
            0.6,
            0.8,
            0.2
        ))

        print("\n[임시 데이터 자동 삭제 테스트]")

        # 사용자 삭제
        # 연결된 모든 임시 데이터가 자동 삭제되어야 한다.

        conn.execute("""
            DELETE FROM users
            WHERE user_id = ?
        """, (user_id,))

        checks = [
            ("users", "user_id", user_id),
            (
                "user_job_postings",
                "user_posting_id",
                user_posting_id
            ),
            (
                "user_posting_analysis",
                "analysis_id",
                analysis_id
            ),
            (
                "user_posting_skills",
                "posting_skill_id",
                posting_skill_id
            ),
            (
                "user_posting_tasks",
                "user_task_id",
                user_task_id
            ),
            (
                "user_posting_competencies",
                "user_task_id",
                user_task_id
            ),
            (
                "user_posting_comparisons",
                "analysis_id",
                analysis_id
            )
        ]

        for table, column, value in checks:

            count = conn.execute(
                f"""
                SELECT COUNT(*)
                FROM {table}
                WHERE {column} = ?
                """,
                (value,)
            ).fetchone()[0]

            if count != 0:

                raise RuntimeError(
                    f"{table}: 자동 삭제 실패"
                )

            print(f"{table}: 삭제 성공")

        print("전체 임시 데이터 자동 삭제 검증 성공")

    finally:

        # 테스트 중 발생한 변경 사항을 모두 취소

        conn.execute("ROLLBACK TO cascade_test")
        conn.execute("RELEASE cascade_test")


# ============================================================
# 9. 메인 실행
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 사용자 채용공고 분석 DB 확장")
    print("=" * 60)

    conn = connect_db()

    try:

        # 기존 테이블 확인

        before_tables = get_tables(conn)

        before_counts = get_table_counts(
            conn,
            before_tables
        )

        print(f"기존 테이블 수: {len(before_tables)}개")

        # 필수 참조 테이블 확인

        required_tables = {
            "users",
            "jobs",
            "skills",
            "competencies"
        }

        missing_tables = (
            required_tables - set(before_tables)
        )

        if missing_tables:

            raise RuntimeError(
                f"필수 테이블 누락: {missing_tables}"
            )

        # DB 백업

        backup_path = backup_database(conn)

        print(f"백업 완료: {backup_path}")

        # 테이블 생성
        # 검증이 끝날 때까지 트랜잭션 유지

        conn.executescript(
            "BEGIN IMMEDIATE;\n" + SCHEMA_SQL
        )

        after_tables = get_tables(conn)

        print("\n[사용자 분석 테이블 생성 결과]")

        for table in NEW_TABLES:

            if table not in after_tables:

                raise RuntimeError(
                    f"테이블 생성 실패: {table}"
                )

            if table in before_tables:
                print(f"{table}: 기존 테이블 유지")
            else:
                print(f"{table}: 생성 완료")

        # 임시 데이터 연쇄 삭제 검증

        test_cascade_delete(conn)

        # 기존 데이터 개수 비교

        after_counts = get_table_counts(
            conn,
            before_tables
        )

        if before_counts != after_counts:

            raise RuntimeError(
                "기존 테이블의 데이터 개수가 변경되었습니다."
            )

        print("\n[기존 데이터 검증]")
        print("기존 테이블 데이터 개수 변경 없음")

        # DB 무결성 검사

        integrity_result = conn.execute(
            "PRAGMA integrity_check"
        ).fetchall()

        foreign_key_result = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        print("\n[데이터베이스 무결성 검사]")
        print("Integrity Check:", integrity_result)
        print("Foreign Key Check:", foreign_key_result)

        if integrity_result != [("ok",)]:

            raise RuntimeError(
                "데이터베이스 무결성 검사 실패"
            )

        if foreign_key_result:

            raise RuntimeError(
                "외래키 무결성 검사 실패"
            )

        # 모든 검사 성공 후 확정

        conn.commit()

        print("\n" + "=" * 60)
        print("DB 확장 완료")
        print("=" * 60)

        print(f"기존 테이블: {len(before_tables)}개")

        print(
            f"추가 테이블: "
            f"{len(after_tables) - len(before_tables)}개"
        )

        print(f"전체 테이블: {len(after_tables)}개")
        print("기존 데이터 개수 유지")
        print("테스트 데이터 저장 없음")
        print("임시 데이터 연쇄 삭제 검증 완료")

    except Exception as e:

        conn.rollback()

        print("\nDB 확장 실패")
        print("오류:", e)
        print("트랜잭션 변경 사항 취소")

        raise

    finally:

        conn.close()


if __name__ == "__main__":

    main()
