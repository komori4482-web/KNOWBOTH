
import argparse
import sqlite3
from pathlib import Path
from datetime import datetime
from statistics import mean

# ============================================================
# KnowBoth V2
# 흥미 / 적성 / 직업가치관 잠정 기준 점수 관리
#
# 기본 실행: 읽기 전용 미리보기
# --apply-draft: 잠정 점수 DB 반영
#
# 최종 팀원 평정 전에는 recommendation_ready = 0 유지
# Gemini API 사용 없음
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "database" / "knowboth_v2.db"
BACKUP_DIR = BASE_DIR / "backup"

TABLE_NAME = "candidate_job_recommendation_profiles"
EVIDENCE_TABLE = "subjective_score_evidence"

JOBS = {
    "JOB-01": "ML 엔지니어",
    "JOB-02": "딥러닝 엔지니어",
    "JOB-03": "데이터 사이언티스트",
    "JOB-04": "데이터 엔지니어",
    "JOB-05": "LLM 엔지니어",
}

DIMENSIONS = {
    "INTEREST": ["I", "R", "C"],
    "APTITUDE": ["MATH", "LOGIC", "APPLICATION"],
    "WORK_VALUES": ["GROWTH", "ACHIEVEMENT", "STABILITY"],
}

SCORE_COLUMNS = {
    "INTEREST": "interest_score",
    "APTITUDE": "aptitude_score",
    "WORK_VALUES": "work_values_score",
}

PROTECTED_COLUMNS = [
    "hard_skill_score",
    "soft_skill_score",
    "career_score",
    "recommendation_ready",
]

# ============================================================
# 1. 잠정 점수
# 공고 기반 환산값 25개 + 수동 평정 초안 20개
# 최종 확정 점수가 아님
# ============================================================

SCORES = {
    "JOB-01": [
        4.543478, 4.978261, 3.576087,
        3.506738, 4.730460, 4.0,
        5.0, 4.0, 4.0,
    ],
    "JOB-02": [
        4.501022, 4.893661, 2.832311,
        3.218750, 4.464844, 4.0,
        5.0, 4.0, 3.0,
    ],
    "JOB-03": [
        4.821561, 4.464684, 3.111524,
        4.072992, 4.408760, 4.0,
        4.0, 4.0, 4.0,
    ],
    "JOB-04": [
        4.172131, 4.786885, 4.442623,
        3.370222, 3.470826, 4.0,
        4.0, 4.0, 5.0,
    ],
    "JOB-05": [
        3.876950, 4.958406, 3.350087,
        2.839590, 4.631398, 5.0,
        5.0, 4.0, 3.0,
    ],
}

JOB_EVIDENCE = {
    "JOB-01": {
        "APPLICATION": "모델 개발 및 개선, 알고리즘 응용",
        "GROWTH": "모델 연구, 실험 및 기술 학습",
        "STABILITY": "모델 운영, 검증 및 팀 협업",
    },
    "JOB-02": {
        "APPLICATION": "신경망 설계, 모델 최적화 및 기술 연구",
        "GROWTH": "딥러닝 기술 변화 및 지속적인 연구",
        "STABILITY": "실험 중심 업무와 모델 운영",
    },
    "JOB-03": {
        "APPLICATION": "가설 검증, 실험 설계 및 분석 방법 응용",
        "GROWTH": "통계 분석 및 분석 방법론 학습",
        "STABILITY": "분석 결과 공유 및 협업",
    },
    "JOB-04": {
        "APPLICATION": "파이프라인 설계, 자동화 및 시스템 개선",
        "GROWTH": "데이터 처리 및 인프라 기술 학습",
        "STABILITY": "시스템 운영, 정합성 검증 및 협업",
    },
    "JOB-05": {
        "APPLICATION": "프롬프트 응용, RAG 및 에이전트 개발",
        "GROWTH": "생성형 AI 기술 변화 및 신규 기술 학습",
        "STABILITY": "변화가 빠른 서비스 개발 및 운영",
    },
}

PROXY_EVIDENCE = {
    "I": "탐구형 관련 직무행동 및 공통역량 환산",
    "R": "구현 및 실행 관련 직무행동 환산",
    "C": "체계적 처리 및 관리 관련 직무행동 환산",
    "MATH": "수학적 사고 및 분석적 사고 관련 환산",
    "LOGIC": "논리적 사고 및 문제해결 관련 환산",
}


# ============================================================
# 2. 점수 및 근거 구성
# ============================================================

def build_profiles():

    profiles = {}

    for job_id, values in SCORES.items():

        if len(values) != 9:
            raise RuntimeError(f"{job_id}: 하위 점수 개수 오류")

        profile = {}
        index = 0

        for dimension, codes in DIMENSIONS.items():

            profile[dimension] = {}

            for code in codes:

                score = float(values[index])
                index += 1

                if not 1 <= score <= 5:
                    raise RuntimeError(
                        f"{job_id}/{code}: 점수 범위 오류"
                    )

                if code in PROXY_EVIDENCE:

                    method = "POSTING_PROXY_PROVISIONAL"

                    reason = (
                        PROXY_EVIDENCE[code]
                        + " / 2026-12-08 재산정 결과"
                        + " / 팀원 독립 평정 미완료"
                    )

                else:

                    method = "MANUAL_PROVISIONAL_RATING"

                    if code == "ACHIEVEMENT":

                        reason = (
                            "전문성과 도전적 업무 특성 참고. "
                            "경제적 보상 비교 근거 부족으로 "
                            "공통 잠정값 사용."
                        )

                    else:

                        reason = JOB_EVIDENCE[job_id][code]

                    reason += " / 팀원 독립 평정 미완료"

                profile[dimension][code] = {
                    "score": score,
                    "reason": reason,
                    "method": method,
                }

        profiles[job_id] = profile

    if set(profiles) != set(JOBS):
        raise RuntimeError("직군 구성 불일치")

    return profiles


def calculate_dimension_score(profile, dimension):

    return round(
        mean(
            item["score"]
            for item in profile[dimension].values()
        ),
        6,
    )


# ============================================================
# 3. DB 연결 및 구조 검사
# ============================================================

def connect_database(read_only=True):

    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)

    mode = "ro" if read_only else "rw"

    conn = sqlite3.connect(
        DB_PATH.as_uri() + f"?mode={mode}",
        uri=True,
        timeout=30,
    )

    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


def validate_database(conn):

    obj = conn.execute(
        """
        SELECT type
        FROM sqlite_master
        WHERE name = ?
        """,
        (TABLE_NAME,),
    ).fetchone()

    if obj is None or obj["type"] != "table":
        raise RuntimeError("대상 저장 테이블 확인 필요")

    columns = {
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({TABLE_NAME})"
        )
    }

    required = (
        {"job_id"}
        | set(SCORE_COLUMNS.values())
        | set(PROTECTED_COLUMNS)
    )

    if required - columns:
        raise RuntimeError(
            f"필수 컬럼 누락: {required - columns}"
        )


def get_existing_scores(conn):

    rows = conn.execute(
        f"""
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
        """
    ).fetchall()

    result = {
        row["job_id"]: dict(row)
        for row in rows
    }

    if len(rows) != 5 or set(result) != set(JOBS):
        raise RuntimeError("직군 구성 오류")

    return result


def validate_pending_state(conn, before):

    for job_id, row in before.items():

        if row["recommendation_ready"] != 0:
            raise RuntimeError(
                f"{job_id}: 추천 활성화 상태이므로 수정 중단"
            )

    exists = conn.execute(
        """
        SELECT 1
        FROM sqlite_master
        WHERE name = ?
        """,
        (EVIDENCE_TABLE,),
    ).fetchone()

    if exists:

        rows = conn.execute(
            f"""
            SELECT job_id, review_status
            FROM {EVIDENCE_TABLE}
            """
        ).fetchall()

        for row in rows:

            if (
                row["job_id"] in JOBS
                and row["review_status"] != "PENDING"
            ):
                raise RuntimeError(
                    "검토 완료된 산정 근거가 있어 수정 중단"
                )


# ============================================================
# 4. 변경 예정 점수 출력
# ============================================================

def preview_scores(before, profiles):

    print("\n[기존 점수 → 신규 잠정 점수]")

    for job_id, profile in profiles.items():

        print(f"\n{job_id} / {JOBS[job_id]}")

        for dimension, column in SCORE_COLUMNS.items():

            new_score = calculate_dimension_score(
                profile, dimension
            )

            print(
                f"  {column}: "
                f"{before[job_id][column]} "
                f"→ {new_score:.6f}"
            )

        print(
            "  하드스킬:",
            before[job_id]["hard_skill_score"]
        )
        print(
            "  소프트스킬:",
            before[job_id]["soft_skill_score"]
        )
        print(
            "  경력:",
            before[job_id]["career_score"]
        )

    print("\n[산정 근거]")
    print("공고 기반 잠정 환산값: 25개")
    print("수동 평정 초안: 20개")
    print("전체 하위 점수: 45개")
    print("전체 영역 점수: 15개")
    print("검토 상태: PENDING")
    print("추천 준비 상태: 0 유지")


# ============================================================
# 5. DB 백업
# ============================================================

def backup_database():

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    path = (
        BACKUP_DIR
        / f"knowboth_v2_before_remaining_scores_{timestamp}.db"
    )

    source = connect_database(read_only=True)

    try:

        with sqlite3.connect(path) as target:

            source.backup(target)

            result = target.execute(
                "PRAGMA integrity_check"
            ).fetchall()

            if result != [("ok",)]:
                raise RuntimeError("백업 DB 무결성 검사 실패")

    finally:

        source.close()

    print("DB 백업 완료:", path)

    return path


# ============================================================
# 6. 기존 산정 근거 테이블 유지
# ============================================================

def create_evidence_table(conn):

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS subjective_score_evidence (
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
        """
    )


# ============================================================
# 7. 잠정 점수 반영
# ============================================================

def apply_scores(conn, profiles):

    for job_id, profile in profiles.items():

        interest = calculate_dimension_score(
            profile, "INTEREST"
        )

        aptitude = calculate_dimension_score(
            profile, "APTITUDE"
        )

        values = calculate_dimension_score(
            profile, "WORK_VALUES"
        )

        cursor = conn.execute(
            f"""
            UPDATE {TABLE_NAME}
            SET
                interest_score = ?,
                aptitude_score = ?,
                work_values_score = ?
            WHERE job_id = ?
              AND recommendation_ready = 0
            """,
            (interest, aptitude, values, job_id),
        )

        if cursor.rowcount != 1:
            raise RuntimeError(
                f"{job_id}: 수정 대상 행 개수 오류"
            )


def save_evidence(conn, profiles):

    count = 0

    for job_id, profile in profiles.items():

        for dimension, items in profile.items():

            for code, item in items.items():

                conn.execute(
                    """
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
                    """,
                    (
                        job_id,
                        dimension,
                        code,
                        item["score"],
                        1 / 3,
                        item["reason"],
                        item["method"],
                        "PENDING",
                    ),
                )

                count += 1

    if count != 45:
        raise RuntimeError("산정 근거 저장 개수 오류")


# ============================================================
# 8. 반영 결과 검증
# ============================================================

def verify_results(conn, before, profiles):

    after = get_existing_scores(conn)

    for job_id, profile in profiles.items():

        for column in PROTECTED_COLUMNS:

            if before[job_id][column] != after[job_id][column]:
                raise RuntimeError(
                    f"{job_id}: 보호 컬럼 변경 - {column}"
                )

        for dimension, column in SCORE_COLUMNS.items():

            expected = calculate_dimension_score(
                profile, dimension
            )

            actual = after[job_id][column]

            if actual is None or abs(actual - expected) > 1e-6:
                raise RuntimeError(
                    f"{job_id}: {column} 점수 불일치"
                )

    count = 0

    for job_id, profile in profiles.items():

        for dimension, items in profile.items():

            for code, item in items.items():

                row = conn.execute(
                    """
                    SELECT *
                    FROM subjective_score_evidence
                    WHERE job_id = ?
                      AND dimension_code = ?
                      AND subdimension_code = ?
                    """,
                    (job_id, dimension, code),
                ).fetchone()

                if row is None:
                    raise RuntimeError("산정 근거 누락")

                if (
                    abs(row["reference_score"] - item["score"]) > 1e-6
                    or abs(row["weight"] - 1 / 3) > 1e-6
                    or row["evidence"] != item["reason"]
                    or row["scoring_method"] != item["method"]
                    or row["review_status"] != "PENDING"
                ):
                    raise RuntimeError("산정 근거 불일치")

                count += 1

    if count != 45:
        raise RuntimeError("산정 근거 검증 개수 오류")

    integrity = conn.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    if any(row[0] != "ok" for row in integrity):
        raise RuntimeError("DB 무결성 검사 실패")

    if conn.execute("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("외래키 위반 발생")

    print("\n[검증 결과]")
    print("신규 3축 점수: 정상")
    print("산정 근거: 45개 정상")
    print("기존 하드스킬·소프트스킬·경력: 변경 없음")
    print("추천 준비 상태: 0 유지")
    print("DB 무결성: ok")
    print("외래키 위반: 0건")


# ============================================================
# 9. 실행
# ============================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply-draft",
        action="store_true",
        help="검토 전 잠정 점수를 DB에 반영",
    )

    args = parser.parse_args()

    profiles = build_profiles()

    print("=" * 70)
    print("KnowBoth V2 흥미 / 적성 / 가치관 점수 관리")
    print("=" * 70)

    conn = connect_database(read_only=True)

    try:

        validate_database(conn)

        before = get_existing_scores(conn)

        validate_pending_state(conn, before)

        preview_scores(before, profiles)

    finally:

        conn.close()

    if not args.apply_draft:

        print("\n[미리보기 완료]")
        print("DB 변경 없음")
        print("Gemini API 사용 없음")

        return

    print("\n주의: 최종 확정이 아닌 잠정 점수 반영입니다.")

    confirmation = input(
        "잠정 반영을 진행하려면 APPLY-DRAFT 입력: "
    ).strip()

    if confirmation != "APPLY-DRAFT":

        print("반영 취소 / DB 변경 없음")

        return

    conn = connect_database(read_only=False)

    try:

        conn.execute("BEGIN IMMEDIATE")

        validate_database(conn)

        current = get_existing_scores(conn)

        if current != before:
            raise RuntimeError(
                "미리보기 이후 점수 변경 발생"
            )

        validate_pending_state(conn, current)

        backup_database()

        create_evidence_table(conn)

        apply_scores(conn, profiles)

        save_evidence(conn, profiles)

        verify_results(conn, current, profiles)

        conn.commit()

        print("\n잠정 점수 DB 반영 완료")
        print("팀원 평정 미완료 / PENDING")
        print("Gemini API 사용 없음")

    except Exception as error:

        conn.rollback()

        print("\n[ERROR]", error)
        print("작업 중단 및 롤백 완료")

        raise

    finally:

        conn.close()


if __name__ == "__main__":
    main()
