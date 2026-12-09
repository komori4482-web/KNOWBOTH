import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "database" / "knowboth_v2.db"

conn = sqlite3.connect(
    DB_PATH.resolve().as_uri() + "?mode=ro",
    uri=True
)
conn.row_factory = sqlite3.Row

def show(title, sql):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

    for row in conn.execute(sql):
        print(dict(row))


# 1. 직군별 주요 업무
show("직군별 주요 업무", """
    SELECT job_id, job_name, job_description, main_tasks
    FROM jobs
""")


# 2. 평가 영역
show("평가 영역", """
    SELECT *
    FROM competency_dimensions
""")


# 3. 실제 등록된 설문 문항
show("설문 문항", """
    SELECT item_id, dimension_id, subdimension_code,
           question_text, scoring_rule, is_active
    FROM assessment_items
    ORDER BY dimension_id, subdimension_code, item_id
""")


# 4. 직군별 주요 직무행동 TOP 15
show("직군별 주요 직무행동", """
    WITH task_counts AS (
        SELECT
            j.job_name,
            t.task_name,
            COUNT(DISTINCT t.posting_id) AS demand_count
        FROM candidate_job_tasks t
        JOIN posting_job_matrix p
            ON t.posting_id = p.posting_id
        JOIN jobs j
            ON p.job_id = j.job_id
        GROUP BY j.job_name, t.task_name
    ),
    ranked AS (
        SELECT *,
            ROW_NUMBER() OVER (
                PARTITION BY job_name
                ORDER BY demand_count DESC, task_name
            ) AS rn
        FROM task_counts
    )
    SELECT job_name, task_name, demand_count
    FROM ranked
    WHERE rn <= 15
    ORDER BY job_name, rn
""")


# 5. 직군별 공통역량 점수
show("직군별 공통역량", """
    SELECT
        job_name,
        competency_name,
        demand_count,
        demand_ratio,
        weighted_demand_ratio,
        profile_score
    FROM candidate_job_competency_profiles
    ORDER BY job_name, profile_score DESC
""")


# 6. 가치관 관련 원천 데이터 보유 현황
show("가치관 관련 데이터 보유 현황", """
    SELECT
        j.job_name,
        COUNT(*) AS total_records,
        SUM(
            CASE WHEN s.preferences IS NOT NULL
                AND TRIM(s.preferences)
                    NOT IN ('', '[]', '{}', 'null')
            THEN 1 ELSE 0 END
        ) AS preference_records,
        SUM(
            CASE WHEN s.culture_keywords IS NOT NULL
                AND TRIM(s.culture_keywords)
                    NOT IN ('', '[]', '{}', 'null')
            THEN 1 ELSE 0 END
        ) AS culture_records
    FROM posting_source_records s
    JOIN jobs j ON s.job_id = j.job_id
    GROUP BY j.job_name
""")


# 7. 가치관 관련 실제 데이터 표본
show("가치관 관련 데이터 표본", """
    WITH ranked AS (
        SELECT
            j.job_name,
            s.preferences,
            s.culture_keywords,
            ROW_NUMBER() OVER (
                PARTITION BY j.job_name
                ORDER BY s.record_id
            ) AS rn
        FROM posting_source_records s
        JOIN jobs j ON s.job_id = j.job_id
        WHERE (
            s.preferences IS NOT NULL
            AND TRIM(s.preferences)
                NOT IN ('', '[]', '{}', 'null')
        ) OR (
            s.culture_keywords IS NOT NULL
            AND TRIM(s.culture_keywords)
                NOT IN ('', '[]', '{}', 'null')
        )
    )
    SELECT job_name, preferences, culture_keywords
    FROM ranked
    WHERE rn <= 5
""")


# 8. 직군별 연봉 데이터 보유 현황
show("직군별 연봉 데이터", """
    SELECT
        j.job_name,
        p.currency,
        p.salary_period,
        COUNT(DISTINCT p.posting_id) AS posting_count,
        COUNT(DISTINCT CASE
            WHEN p.salary_min > 0 OR p.salary_max > 0
            THEN p.posting_id END
        ) AS valid_salary_count
    FROM job_postings p
    JOIN posting_job_matrix m
        ON p.posting_id = m.posting_id
    JOIN jobs j ON m.job_id = j.job_id
    GROUP BY j.job_name, p.currency, p.salary_period
""")


# 9. 기존 6축 기준 점수
show("기존 추천 기준 점수", """
    SELECT
        job_id,
        job_name,
        interest_score,
        aptitude_score,
        work_values_score,
        hard_skill_score,
        soft_skill_score,
        career_score,
        recommendation_ready
    FROM candidate_job_recommendation_profiles
""")

conn.close()

print("\n" + "=" * 70)
print("산정 근거 조회 완료")
print("DB 변경 없음")
print("Gemini API 사용 없음")
print("=" * 70)