import sqlite3
from pathlib import Path
from datetime import datetime

from calculate_remaining_scores import (
    PROFILES,
    DIMENSIONS,
    validate_profiles,
    calculate_dimension_score,
)

# ============================================================
# KnowBoth V2
# 흥미 / 적성 / 가치관 기준 점수 DB 반영
#
# 기존 하드스킬, 소프트스킬, 경력 점수 유지
# 추천 준비 상태 recommendation_ready = 0 유지
# 평정 상태 PENDING 유지
# Gemini API 사용 없음
# 오류 발생 시 롤백
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "database" / "knowboth_v2.db"
BACKUP_DIR = BASE_DIR / "backup"

TABLE_NAME = "candidate_job_recommendation_profiles"

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")


# 1. DB 백업

def backup_database(conn):

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    backup_path = (
        BACKUP_DIR
        / f"knowboth_v2_before_remaining_scores_{TIMESTAMP}.db"
    )

    with sqlite3.connect(backup_path) as backup_conn:
        conn.backup(backup_conn)

    print("DB 백업 완료:", backup_path)

    return backup_path


# 2. 기존 점수 조회

def get_existing_scores(conn):

    rows = conn.execute(f"""
        SELECT
            job_id,
            interest_score,
            aptitude_score,
            work_values_score,
            hard_skill_score,
            soft_skill_score,
            career_score,
            recommendation_ready
        FROM {TABLE_NAME}
        ORDER BY job_id
    """).fetchall()

    return {
        row["job_id"]: dict(row)
        for row in rows
    }


# 3. DB 구조 확인

def validate_database(conn):

    obj = conn.execute("""
        SELECT type
        FROM sqlite_master
        WHERE name = ?
    """, (TABLE_NAME,)).fetchone()

    if obj is None:
        raise RuntimeError(
            f"대상 객체 없음: {TABLE_NAME}"
        )

    if obj["type"] != "table":
        raise RuntimeError(
            f"{TABLE_NAME}은 실제 테이블이 아닙니다. "
            "원본 저장 테이블 확인이 필요합니다."
        )

    columns = {
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({TABLE_NAME})"
        )
    }

    required_columns = {
        "job_id",
        "interest_score",
        "aptitude_score",
        "work_values_score",
        "hard_skill_score",
        "soft_skill_score",
        "career_score",
        "recommendation_ready",
    }

    missing = required_columns - columns

    if missing:
        raise RuntimeError(
            f"필수 컬럼 누락: {missing}"
        )

    print("DB 구조 확인: 정상")


# 4. 산정 근거 저장 테이블

def create_evidence_table(conn):

    conn.execute("""
        CREATE TABLE IF NOT EXISTS
        subjective_score_evidence (
            job_id TEXT NOT NULL,
            dimension_code TEXT NOT NULL,
            subdimension_code TEXT NOT NULL,
            reference_score REAL NOT NULL
                CHECK(reference_score BETWEEN 1 AND 5),
            weight REAL NOT NULL
                CHECK(weight > 0 AND weight <= 1),
            evidence TEXT NOT NULL,
            scoring_method TEXT NOT NULL,
            review_status TEXT NOT NULL,
            updated_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            PRIMARY KEY (
                job_id,
                dimension_code,
                subdimension_code
            ),

            FOREIGN KEY (job_id)
                REFERENCES jobs(job_id)
        )
    """)


# 5. 신규 3축 점수 반영

def apply_scores(conn):

    updated_count = 0

    for job_id, profile in PROFILES.items():

        interest = calculate_dimension_score(
            profile, "INTEREST"
        )

        aptitude = calculate_dimension_score(
            profile, "APTITUDE"
        )

        work_values = calculate_dimension_score(
            profile, "WORK_VALUES"
        )

        cursor = conn.execute(f"""
            UPDATE {TABLE_NAME}
            SET
                interest_score = ?,
                aptitude_score = ?,
                work_values_score = ?
            WHERE job_id = ?
        """, (
            round(interest, 6),
            round(aptitude, 6),
            round(work_values, 6),
            job_id,
        ))

        if cursor.rowcount != 1:
            raise RuntimeError(
                f"{job_id}: 수정 대상 행 개수 오류"
            )

        updated_count += 1

        print(
            f"[반영] {job_id} "
            f"{profile['job_name']} | "
            f"흥미={interest:.6f} | "
            f"적성={aptitude:.6f} | "
            f"가치관={work_values:.6f}"
        )

    return updated_count


# 6. 45개 산정 근거 저장

def save_evidence(conn):

    saved_count = 0

    for job_id, profile in PROFILES.items():

        for dimension, subdimensions in DIMENSIONS.items():

            for code in subdimensions:

                score, reason = profile[dimension][code]

                conn.execute("""
                    INSERT INTO subjective_score_evidence (
                        job_id,
                        dimension_code,
                        subdimension_code,
                        reference_score,
                        weight,
                        evidence,
                        scoring_method,
                        review_status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)

                    ON CONFLICT (
                        job_id,
                        dimension_code,
                        subdimension_code
                    )
                    DO UPDATE SET
                        reference_score =
                            excluded.reference_score,
                        weight = excluded.weight,
                        evidence = excluded.evidence,
                        scoring_method =
                            excluded.scoring_method,
                        review_status =
                            excluded.review_status,
                        updated_at = CURRENT_TIMESTAMP
                """, (
                    job_id,
                    dimension,
                    code,
                    score,
                    1 / 3,
                    reason,
                    "MANUAL_PROVISIONAL_RATING",
                    "PENDING",
                ))

                saved_count += 1

    return saved_count


# 7. 반영 결과 검증

def verify_results(conn, before):

    after = get_existing_scores(conn)

    if set(before) != set(after):
        raise RuntimeError("직군 구성 변경 발생")

    protected_columns = [
        "hard_skill_score",
        "soft_skill_score",
        "career_score",
        "recommendation_ready",
    ]

    for job_id, profile in PROFILES.items():

        if job_id not in after:
            raise RuntimeError(
                f"직군 누락: {job_id}"
            )

        for column in protected_columns:

            if before[job_id][column] != after[job_id][column]:
                raise RuntimeError(
                    f"{job_id}: 기존 {column} 변경 발생"
                )

        score_columns = {
            "interest_score": "INTEREST",
            "aptitude_score": "APTITUDE",
            "work_values_score": "WORK_VALUES",
        }

        for column, dimension in score_columns.items():

            expected = round(
                calculate_dimension_score(
                    profile, dimension
                ),
                6
            )

            actual = after[job_id][column]

            if actual is None or abs(actual - expected) > 0.000001:
                raise RuntimeError(
                    f"{job_id}: {column} 점수 불일치"
                )

        if after[job_id]["recommendation_ready"] != 0:
            raise RuntimeError(
                f"{job_id}: 추천 준비 상태 오류"
            )

    evidence_rows = conn.execute("""
        SELECT
            job_id,
            dimension_code,
            subdimension_code,
            reference_score,
            weight,
            evidence,
            review_status
        FROM subjective_score_evidence
    """).fetchall()

    evidence_map = {
        (
            row["job_id"],
            row["dimension_code"],
            row["subdimension_code"]
        ): row
        for row in evidence_rows
    }

    verified_count = 0

    for job_id, profile in PROFILES.items():

        for dimension, subdimensions in DIMENSIONS.items():

            for code in subdimensions:

                key = (job_id, dimension, code)

                if key not in evidence_map:
                    raise RuntimeError(
                        f"산정 근거 누락: {key}"
                    )

                row = evidence_map[key]
                score, reason = profile[dimension][code]

                if (
                    row["reference_score"] != score
                    or abs(row["weight"] - 1 / 3) > 0.000001
                    or row["evidence"] != reason
                    or row["review_status"] != "PENDING"
                ):
                    raise RuntimeError(
                        f"산정 근거 불일치: {key}"
                    )

                verified_count += 1

    if verified_count != 45:
        raise RuntimeError("산정 근거 개수 오류")

    integrity = conn.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    if any(row[0] != "ok" for row in integrity):
        raise RuntimeError("DB 무결성 검사 실패")

    fk_errors = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if fk_errors:
        raise RuntimeError(
            f"외래키 위반: {len(fk_errors)}건"
        )

    print("\n[반영 결과 검증]")
    print("신규 3축 점수: 정상")
    print("기존 3축 점수: 변경 없음")
    print("산정 근거:", verified_count, "건")
    print("평정 상태: PENDING")
    print("추천 준비 상태: 0 유지")
    print("DB 무결성: ok")
    print("외래키 위반: 0건")

    return after


# 8. 실행

def main():

    print("=" * 70)
    print("KnowBoth V2 신규 3축 기준 점수 DB 반영")
    print("=" * 70)

    if not DB_PATH.is_file():
        raise FileNotFoundError(
            f"DB 파일 없음: {DB_PATH}"
        )

    validate_profiles()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    try:

        validate_database(conn)

        backup_database(conn)

        conn.execute("BEGIN IMMEDIATE")

        before = get_existing_scores(conn)

        if set(before) != set(PROFILES):
            raise RuntimeError("기존 직군 ID 불일치")

        # 기존 확정 데이터의 덮어쓰기 방지
        for job_id, profile in PROFILES.items():

            for column, dimension in {
                "interest_score": "INTEREST",
                "aptitude_score": "APTITUDE",
                "work_values_score": "WORK_VALUES",
            }.items():

                current = before[job_id][column]

                expected = round(
                    calculate_dimension_score(
                        profile, dimension
                    ),
                    6
                )

                if (
                    current is not None
                    and abs(current - expected) > 0.000001
                ):
                    raise RuntimeError(
                        f"{job_id}: 기존 {column} "
                        "값이 다르므로 덮어쓰기를 중단합니다."
                    )

        create_evidence_table(conn)

        updated_count = apply_scores(conn)

        saved_count = save_evidence(conn)

        after = verify_results(conn, before)

        conn.commit()

        print("\n" + "=" * 70)
        print("최종 6축 기준 점수")
        print("=" * 70)

        for row in after.values():
            print(row)

        print("\n" + "=" * 70)
        print("DB 반영 완료")
        print("반영 직군:", updated_count)
        print("산정 근거:", saved_count)
        print("기존 3축 점수 변경 없음")
        print("평정 상태: PENDING")
        print("Gemini API 사용 없음")
        print("=" * 70)

    except Exception as error:

        conn.rollback()

        print("\n[ERROR]", error)
        print("작업 중단 및 롤백 완료")

        raise

    finally:

        conn.close()


if __name__ == "__main__":
    main()