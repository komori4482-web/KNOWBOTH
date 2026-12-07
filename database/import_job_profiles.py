import csv
import json
import sqlite3

from pathlib import Path
from datetime import datetime


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT = Path(__file__).resolve().parent.parent

DB = ROOT / "database" / "knowboth_v2.db"

ANALYSIS_DIR = (
    ROOT / "data" / "processed" / "full_analysis"
)

PROFILE_DIR = (
    ROOT / "data" / "processed" / "job_profiles"
)

BACKUP_DIR = ROOT / "database" / "backups"

BACKUP_DIR.mkdir(parents=True, exist_ok=True)

VERSION = "job_profiles_v1.2_candidate"

stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

BACKUP = (
    BACKUP_DIR / f"before_profile_import_{stamp}.db"
)


# ============================================================
# 2. 반영할 파일 및 테이블 설정
# ============================================================

IMPORTS = [

    (
        ANALYSIS_DIR / "postings.csv",
        "candidate_postings",
        ["posting_id", "job_id"],
        3391
    ),

    (
        ANALYSIS_DIR / "job_task.csv",
        "candidate_job_tasks",
        ["task_id"],
        11195
    ),

    (
        ANALYSIS_DIR / "task_competency.csv",
        "candidate_task_competency",
        ["task_id", "competency_id"],
        22065
    ),

    (
        ANALYSIS_DIR / "posting_competencies.csv",
        "candidate_posting_competencies",
        ["posting_id", "job_id", "competency_id"],
        11151
    ),

    (
        ANALYSIS_DIR / "posting_skills_normalized.csv",
        "candidate_posting_skills",
        ["posting_id", "job_id", "skill_key"],
        30909
    ),

    (
        PROFILE_DIR / "job_competency_profiles.csv",
        "candidate_job_competency_profiles",
        ["job_id", "competency_id"],
        50
    ),

    (
        PROFILE_DIR / "job_soft_skill_profiles.csv",
        "candidate_job_soft_skill_profiles",
        ["job_id"],
        5
    ),

    (
        PROFILE_DIR / "job_skill_profiles.csv",
        "candidate_job_skill_profiles",
        ["job_id", "skill_id"],
        510
    ),

    (
        PROFILE_DIR / "job_skill_group_profiles.csv",
        "candidate_job_skill_group_profiles",
        ["job_id", "group"],
        45
    ),

    (
        PROFILE_DIR / "job_career_profiles.csv",
        "candidate_job_career_profiles",
        ["job_id"],
        5
    ),

    (
        PROFILE_DIR / "job_career_distribution.csv",
        "candidate_job_career_distribution",
        ["job_id", "career_category"],
        30
    ),

    (
        PROFILE_DIR / "job_recommendation_profiles.csv",
        "candidate_job_recommendation_profiles",
        ["job_id"],
        5
    ),

    (
        PROFILE_DIR / "job_analysis_coverage.csv",
        "candidate_job_analysis_coverage",
        ["job_id"],
        5
    )
]


# ============================================================
# 3. 컬럼 자료형 설정
# ============================================================

INTEGER_COLUMNS = {

    "competency_id",
    "demand_count",
    "total_postings",
    "valid_competencies",
    "mention_sample_count",
    "strength_sample_count",
    "requirement_sample_count",
    "eligible_skill_count",
    "total_skill_count",
    "valid_career_count",
    "missing_career_count",
    "common_group_count",
    "competency_analysis_postings",
    "competency_unavailable_postings",
    "skill_analysis_postings",
    "count",
    "graph_denominator",
    "has_text",
    "competency_analysis_available",
    "over_five_years",
    "dictionary_matched",
    "sample_warning",
    "missing_warning",
    "eligible_for_scoring",
    "available",
    "included_in_graph",
    "expert_rating_required",
    "recommendation_ready",
    "competency_sample_warning",
    "skill_sample_warning"
}

REAL_COLUMNS = {

    "connection_strength",
    "min_years",
    "career_score",
    "mentions",
    "raw_mentions",
    "strength",
    "requirement_score",
    "demand_ratio",
    "mean_connection_strength",
    "weighted_demand_ratio",
    "profile_score",
    "problem_solving_score",
    "systematic_score",
    "collaboration_score",
    "creativity_score",
    "soft_skill_score",
    "F",
    "M",
    "R",
    "I",
    "Req",
    "mention_coverage",
    "strength_coverage",
    "group_score",
    "importance_sum",
    "missing_ratio",
    "graph_ratio",
    "interest_score",
    "aptitude_score",
    "work_values_score",
    "hard_skill_score",
    "competency_coverage",
    "skill_coverage"
}


# ============================================================
# 4. 공통 함수
# ============================================================

def quote(name):

    return '"' + name.replace('"', '""') + '"'


def column_type(column):

    if column in INTEGER_COLUMNS:
        return "INTEGER"

    if column in REAL_COLUMNS:
        return "REAL"

    return "TEXT"


def convert_value(column, value):

    if value is None:
        return None

    value = str(value).strip()

    if value == "":
        return None

    if column in INTEGER_COLUMNS:

        if value.lower() == "true":
            return 1

        if value.lower() == "false":
            return 0

        number = float(value)

        if not number.is_integer():
            raise ValueError(
                f"정수가 아닌 값: {column}={value}"
            )

        return int(number)

    if column in REAL_COLUMNS:
        return float(value)

    return value


def read_csv(path):

    if not path.is_file():
        raise FileNotFoundError(path)

    with path.open(
        encoding="utf-8-sig",
        newline=""
    ) as f:

        reader = csv.DictReader(f)

        columns = list(reader.fieldnames or [])

        rows = list(reader)

    return columns, rows


# ============================================================
# 5. 입력 파일 사전 검사
# ============================================================

print("=" * 70)
print("KnowBoth V2 분석 결과 DB 반영")
print("=" * 70)

if not DB.is_file():
    raise FileNotFoundError(DB)

prepared = []

print("\n[입력 파일 검사]")

for path, table, keys, expected in IMPORTS:

    columns, rows = read_csv(path)

    if len(rows) != expected:

        raise RuntimeError(
            f"{path.name}: "
            f"예상 {expected}건, 실제 {len(rows)}건"
        )

    # 미연결 기술도 원본을 보존할 수 있도록
    # 기술 ID가 없으면 기술명을 식별자로 사용

    if table == "candidate_posting_skills":

        if "skill_key" not in columns:
            columns.append("skill_key")

        for row in rows:

            skill_id = row.get(
                "skill_id", ""
            ).strip()

            name = row.get(
                "skill_name", ""
            ).strip().casefold()

            row["skill_key"] = (

                skill_id

                if skill_id

                else f"UNMATCHED:{name}"
            )

    if "review_status" not in columns:

        columns.append("review_status")

    if "import_version" not in columns:

        columns.append("import_version")

    if "imported_at" not in columns:

        columns.append("imported_at")

    for row in rows:

        row["review_status"] = "pending"

        row["import_version"] = VERSION

        row["imported_at"] = stamp

    for key in keys:

        if key not in columns:

            raise RuntimeError(
                f"{table}: PK 컬럼 누락 {key}"
            )

    seen = set()

    converted = []

    for row in rows:

        values = {

            column: convert_value(
                column,
                row.get(column)
            )

            for column in columns
        }

        pk = tuple(
            values[key] for key in keys
        )

        if any(value is None for value in pk):

            raise RuntimeError(
                f"{table}: PK 결측 {pk}"
            )

        if pk in seen:

            raise RuntimeError(
                f"{table}: PK 중복 {pk}"
            )

        seen.add(pk)

        converted.append(values)

    prepared.append({

        "table": table,

        "columns": columns,

        "keys": keys,

        "rows": converted,

        "expected": expected
    })

    print(
        f"정상: {path.name} "
        f"({len(rows)}건)"
    )


# ============================================================
# 6. DB 연결 및 백업
# ============================================================

conn = sqlite3.connect(DB)

conn.execute("PRAGMA foreign_keys = ON")

with sqlite3.connect(BACKUP) as backup:

    conn.backup(backup)

before_postings = conn.execute("""
    SELECT COUNT(*) FROM job_postings
""").fetchone()[0]

before_skills = conn.execute("""
    SELECT COUNT(*) FROM skills
""").fetchone()[0]

before_tables = conn.execute("""
    SELECT COUNT(*)
    FROM sqlite_master
    WHERE type = 'table'
    AND name NOT LIKE 'sqlite_%'
""").fetchone()[0]

print("\n[변경 전 DB 상태]")

print("채용공고:", before_postings)

print("기술 사전:", before_skills)

print("테이블:", before_tables)

print("DB 백업:", BACKUP)


# ============================================================
# 7. 외래키 설정
# ============================================================

def foreign_keys(table, columns):

    constraints = []

    if "posting_id" in columns:

        constraints.append(
            'FOREIGN KEY ("posting_id") '
            'REFERENCES job_postings("posting_id")'
        )

    if "job_id" in columns:

        constraints.append(
            'FOREIGN KEY ("job_id") '
            'REFERENCES jobs("job_id")'
        )

    if "skill_id" in columns:

        constraints.append(
            'FOREIGN KEY ("skill_id") '
            'REFERENCES skills("skill_id")'
        )

    if "competency_id" in columns:

        constraints.append(
            'FOREIGN KEY ("competency_id") '
            'REFERENCES competencies("competency_id")'
        )

    if table == "candidate_task_competency":

        constraints.append(
            'FOREIGN KEY ("task_id") '
            'REFERENCES candidate_job_tasks("task_id")'
        )

    if table in {

        "candidate_posting_competencies",

        "candidate_posting_skills"

    }:

        constraints.append(
            'FOREIGN KEY ("posting_id", "job_id") '
            'REFERENCES candidate_postings'
            '("posting_id", "job_id")'
        )

    return constraints


# ============================================================
# 8. 분석 후보 테이블 생성 및 데이터 반영
# ============================================================

import_results = []

try:

    conn.execute("BEGIN IMMEDIATE")

    # 재실행 시 후보 테이블만 교체
    # 참조하는 테이블부터 역순 삭제

    for item in reversed(prepared):

        table = item["table"]

        if not table.startswith("candidate_"):

            raise RuntimeError(
                "기존 테이블 삭제 방지"
            )

        conn.execute(
            f"DROP TABLE IF EXISTS {quote(table)}"
        )

    print("\n[분석 후보 데이터 반영]")

    for item in prepared:

        table = item["table"]

        columns = item["columns"]

        keys = item["keys"]

        rows = item["rows"]

        definitions = []

        for column in columns:

            dtype = column_type(column)

            definition = (
                f"{quote(column)} {dtype}"
            )

            if column in keys:

                definition += " NOT NULL"

            definitions.append(definition)

        pk_columns = ", ".join(
            quote(key) for key in keys
        )

        definitions.append(
            f"PRIMARY KEY ({pk_columns})"
        )

        definitions.extend(
            foreign_keys(table, columns)
        )

        definition_sql = ",\n".join(
            definitions
        )

        conn.execute(f"""
            CREATE TABLE {quote(table)} (
                {definition_sql}
            )
        """)

        column_sql = ", ".join(

            quote(column)

            for column in columns
        )

        placeholders = ", ".join(

            "?" for _ in columns
        )

        values = [

            tuple(
                row[column]
                for column in columns
            )

            for row in rows
        ]

        conn.executemany(f"""
            INSERT INTO {quote(table)}
            ({column_sql})
            VALUES ({placeholders})
        """, values)

        actual = conn.execute(f"""
            SELECT COUNT(*)
            FROM {quote(table)}
        """).fetchone()[0]

        if actual != item["expected"]:

            raise RuntimeError(
                f"{table}: 반영 건수 불일치"
            )

        for column in [

            "posting_id",

            "job_id",

            "skill_id",

            "competency_id",

            "group"

        ]:

            if column in columns:

                index_name = (
                    f"idx_{table}_{column}"
                )

                conn.execute(f"""
                    CREATE INDEX
                    {quote(index_name)}
                    ON {quote(table)}
                    ({quote(column)})
                """)

        import_results.append({

            "table": table,

            "expected": item["expected"],

            "actual": actual,

            "review_status": "pending"
        })

        print(f"{table}: {actual}건")


    # ========================================================
    # 9. 최종 무결성 검사
    # ========================================================

    after_postings = conn.execute("""
        SELECT COUNT(*) FROM job_postings
    """).fetchone()[0]

    after_skills = conn.execute("""
        SELECT COUNT(*) FROM skills
    """).fetchone()[0]

    after_tables = conn.execute("""
        SELECT COUNT(*)
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%'
    """).fetchone()[0]

    integrity = [

        row[0]

        for row in conn.execute(
            "PRAGMA integrity_check"
        )
    ]

    fk_errors = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if before_postings != after_postings:

        raise RuntimeError(
            "기존 채용공고 개수 변경"
        )

    if before_skills != after_skills:

        raise RuntimeError(
            "기술 사전 개수 변경"
        )

    if integrity != ["ok"]:

        raise RuntimeError(
            f"무결성 오류: {integrity}"
        )

    if fk_errors:

        print(fk_errors[:20])

        raise RuntimeError(
            "외래키 오류 발생"
        )


    # ========================================================
    # 10. 팀원 연동 데이터 확인
    # ========================================================

    recommendation_rows = conn.execute("""
        SELECT
            job_id,
            job_name,
            hard_skill_score,
            soft_skill_score,
            career_score,
            common_group_count,
            review_status
        FROM candidate_job_recommendation_profiles
        ORDER BY job_id
    """).fetchall()

    career_rows = conn.execute("""
        SELECT
            job_id,
            total_postings,
            valid_career_count,
            missing_career_count,
            missing_ratio,
            missing_warning
        FROM candidate_job_career_profiles
        ORDER BY job_id
    """).fetchall()

    if len(recommendation_rows) != 5:

        raise RuntimeError(
            "추천 프로필 직군 수 오류"
        )

    conn.commit()

except Exception:

    conn.rollback()

    print("\n오류 발생")

    print("DB 변경 전체 롤백")

    raise

finally:

    conn.close()


# ============================================================
# 11. 반영 보고서 저장
# ============================================================

report = {

    "version": VERSION,

    "imported_at": stamp,

    "database": str(DB),

    "backup": str(BACKUP),

    "tables_before": before_tables,

    "tables_after": after_tables,

    "postings_before": before_postings,

    "postings_after": after_postings,

    "skills_before": before_skills,

    "skills_after": after_skills,

    "imported_tables": import_results,

    "total_imported_rows": sum(

        item["actual"]

        for item in import_results
    ),

    "integrity": integrity,

    "foreign_key_errors": len(fk_errors),

    "review_status": "pending",

    "gemini_api_calls": 0,

    "existing_analysis_json_preserved": True,

    "normalized_skill_table":
        "candidate_posting_skills",

    "career_missing_rates": [

        {

            "job_id": row[0],

            "total": row[1],

            "valid": row[2],

            "missing": row[3],

            "missing_ratio": row[4],

            "warning": row[5]
        }

        for row in career_rows
    ],

    "external_dependencies": [

        "흥미 기준 데이터: 팀원 담당",

        "적성 기준 데이터: 팀원 담당",

        "가치관 기준 데이터: 팀원 담당",

        "최종 추천 알고리즘 연동: 팀원 협업"
    ],

    "limitations": [

        "규칙 기반 분석 결과로 사람 검토 전 상태",

        "기존 확정 테이블 변경 없음",

        "기존 분석 JSON은 분석 이력으로 보존",

        "정규화 기술은 candidate_posting_skills 기준",

        "기존 분석 JSON과 정규화 후보 데이터 버전 구분",

        "하드스킬은 사용자 공통 그룹으로 재계산 필요",

        "흥미 적성 가치관 점수 임의 생성 없음",

        "LLM 직군 경력 결측률 50% 이상"
    ]
}

report_path = (

    PROFILE_DIR / "db_import_report.json"
)

report_path.write_text(

    json.dumps(

        report,

        ensure_ascii=False,

        indent=2
    ),

    encoding="utf-8"
)


# ============================================================
# 12. 최종 결과 출력
# ============================================================

print("\n" + "=" * 70)

print("KnowBoth V2 분석 후보 DB 반영 완료")

print("=" * 70)

print("\n[직군별 추천 기준 점수]")

for row in recommendation_rows:

    print("-" * 50)

    print(row[0], row[1])

    print("하드스킬:", row[2])

    print("소프트스킬:", row[3])

    print("경력:", row[4])

    print("공통 기술 그룹:", row[5])

    print("검토 상태:", row[6])

print("\n[경력 결측률]")

for row in career_rows:

    rate = (

        round(row[4] * 100, 2)

        if row[4] is not None

        else None
    )

    print(

        row[0],

        "전체:", row[1],

        "유효:", row[2],

        "결측:", row[3],

        "결측률:", rate,

        "경고:", row[5]
    )

print("\n[최종 DB 상태]")

print("기존 테이블:", before_tables)

print("최종 테이블:", after_tables)

print("반영 후보 테이블:", len(import_results))

print(
    "반영 데이터:",
    report["total_imported_rows"]
)

print("기존 공고:", before_postings)

print("처리 후 공고:", after_postings)

print("기술 사전:", after_skills)

print("DB 무결성:", integrity)

print("외래키 오류:", len(fk_errors))

print("\nDB 경로:", DB)

print("DB 백업:", BACKUP)

print("반영 보고서:", report_path)

print("\n기존 확정 테이블 보존")

print("기존 분석 JSON 보존")

print("사람 검토 상태: pending")

print("팀원 담당 알고리즘 변경 없음")

print("Gemini API 사용 없음")