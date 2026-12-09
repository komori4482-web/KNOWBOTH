import sqlite3
from pathlib import Path

# ==================================================
# 1. 파일 경로 설정
# ==================================================

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent

OLD_DB = ROOT_DIR / "backup" / "knowboth.db"
NEW_DB = BASE_DIR / "knowboth_v2.db"

if not OLD_DB.exists():
    raise FileNotFoundError(f"기존 DB 없음: {OLD_DB}")

if not NEW_DB.exists():
    raise FileNotFoundError(f"신규 DB 없음: {NEW_DB}")


# ==================================================
# 2. 기존 DB 및 신규 DB 연결
# ==================================================

old_conn = sqlite3.connect(
    OLD_DB.as_uri() + "?mode=ro",
    uri=True
)

new_conn = sqlite3.connect(NEW_DB)

new_conn.execute("PRAGMA foreign_keys = ON")


# ==================================================
# 3. 기존 마스터 데이터 복사 함수
# ==================================================

def copy_table(table_name, columns, pk):

    column_text = ", ".join(columns)
    placeholders = ", ".join(["?"] * len(columns))

    rows = old_conn.execute(
        f"SELECT {column_text} FROM {table_name}"
    ).fetchall()

    new_conn.executemany(
        f"""
        INSERT INTO {table_name} ({column_text})
        VALUES ({placeholders})
        ON CONFLICT ({pk}) DO NOTHING
        """,
        rows
    )

    print(f"{table_name}: 원본 {len(rows)}건 확인")


try:

    # ==================================================
    # 4. 직군 마스터 등록
    # ==================================================

    copy_table(
        "jobs",
        [
            "job_id",
            "job_name",
            "job_description",
            "main_tasks",
            "sub_field",
            "core_skills"
        ],
        "job_id"
    )

    # ==================================================
    # 5. 기술 사전 등록
    # ==================================================

    copy_table(
        "skills",
        [
            "skill_id",
            "skill_name",
            "skill_category",
            "aliases",
            "source"
        ],
        "skill_id"
    )

    # ==================================================
    # 6. 키워드 사전 등록
    # ==================================================

    copy_table(
        "keywords",
        [
            "keyword_id",
            "keyword_name",
            "keyword_category",
            "description"
        ],
        "keyword_id"
    )

    # ==================================================
    # 7. 진단 영역 6개 등록
    # ==================================================

    dimensions = [
        (
            1, "SOFT_SKILL", "소프트스킬",
            "의사소통, 협업, 문제해결, 자기관리",
            1
        ),
        (
            2, "HARD_SKILL", "하드스킬",
            "직무 관련 기술 및 전문 지식의 숙련도",
            2
        ),
        (
            3, "INTEREST", "흥미",
            "탐구형, 현실형, 관습형 업무 선호",
            3
        ),
        (
            4, "WORK_VALUES", "직업가치관",
            "성장, 성취, 보상, 안정성 및 협업 선호",
            4
        ),
        (
            5, "APTITUDE", "적성",
            "수리, 자료해석, 논리추리 및 응용력",
            5
        ),
        (
            6, "CAREER", "경력사항",
            "직무 관련 실무 경험 및 경력 기간",
            6
        )
    ]

    new_conn.executemany(
        """
        INSERT INTO competency_dimensions (
            dimension_id,
            dimension_code,
            dimension_name,
            description,
            display_order
        )
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (dimension_id) DO NOTHING
        """,
        dimensions
    )

    print("competency_dimensions: 6개 등록 대상")


    # ==================================================
    # 8. 공통 역량 10개 등록
    # ==================================================
    # 역량 명칭은 추가 기획 자료 기반
    # 설명 및 분류는 초기 개발용 정의

    competencies = [
        (
            1, "논리적 사고", "APTITUDE",
            "정보와 문제를 논리적인 순서로 분석하는 능력"
        ),
        (
            2, "분석적 사고", "APTITUDE",
            "자료를 비교하고 의미 있는 관계를 파악하는 능력"
        ),
        (
            3, "수학적 사고", "APTITUDE",
            "수학적 개념과 정량적 정보를 활용하는 능력"
        ),
        (
            4, "시스템 사고", "APTITUDE",
            "전체 시스템의 구성 요소와 관계를 파악하는 능력"
        ),
        (
            5, "문제 해결", "APTITUDE",
            "문제의 원인을 파악하고 해결 방법을 찾는 능력"
        ),
        (
            6, "탐구성", "INTEREST",
            "새로운 지식과 기술의 원리를 탐구하는 성향"
        ),
        (
            7, "실험 선호", "INTEREST",
            "다양한 방법을 시험하고 결과를 비교하는 성향"
        ),
        (
            8, "창의성", "INTEREST",
            "새로운 아이디어와 해결 방법을 탐색하는 성향"
        ),
        (
            9, "체계성", "APTITUDE",
            "업무를 구조화하고 단계적으로 관리하는 능력"
        ),
        (
            10, "협업 선호", "WORK_VALUES",
            "다른 사람과 협력하여 업무를 수행하는 성향"
        )
    ]

    new_conn.executemany(
        """
        INSERT INTO competencies (
            competency_id,
            competency_name,
            competency_category,
            description
        )
        VALUES (?, ?, ?, ?)
        ON CONFLICT (competency_id) DO NOTHING
        """,
        competencies
    )

    print("competencies: 10개 등록 대상")


    # ==================================================
    # 9. 데이터 검증
    # ==================================================

    print("\n" + "=" * 60)
    print("KnowBoth V2 기본 데이터 등록 결과")
    print("=" * 60)

    expected_counts = {
        "jobs": 5,
        "skills": 83,
        "keywords": 47,
        "competency_dimensions": 6,
        "competencies": 10
    }

    total = 0

    for table, expected in expected_counts.items():

        count = new_conn.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        total += count

        print(f"{table}: {count}건")

        if count != expected:
            raise ValueError(
                f"{table} 데이터 수 불일치: "
                f"예상 {expected}, 실제 {count}"
            )

    print(f"\n전체 기본 데이터: {total}건")


    # ==================================================
    # 10. 직군 정보 확인
    # ==================================================

    print("\n[등록된 직군]")

    jobs = new_conn.execute(
        """
        SELECT job_id, job_name
        FROM jobs
        ORDER BY job_id
        """
    ).fetchall()

    for job_id, job_name in jobs:
        print(f"{job_id}: {job_name}")


    # ==================================================
    # 11. 무결성 검사
    # ==================================================

    integrity = new_conn.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    fk_check = new_conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    print("\n[DB 무결성 검사]")
    print(integrity)

    print("\n[외래키 위반 검사]")
    print(fk_check)

    if integrity != [("ok",)] or fk_check:
        raise RuntimeError("DB 무결성 검사 실패")

    new_conn.commit()

    print("\n기본 데이터 등록 완료")


except Exception as e:

    new_conn.rollback()

    print(f"\n데이터 등록 실패: {e}")

    raise


finally:

    old_conn.close()
    new_conn.close()