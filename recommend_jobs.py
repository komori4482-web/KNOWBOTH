import sqlite3
import pandas as pd
from pathlib import Path

base_dir = Path(__file__).resolve().parent
db_path = base_dir / "knowboth.db"


def recommend_jobs(user):
        # 사용자 입력 검증
    required_keys = [
        "competency",
        "skills",
        "interest",
        "aptitude",
        "value"
    ]

    for key in required_keys:
        if key not in user:
            raise ValueError(f"필수 입력 항목 누락: {key}")

    # 기술 숙련도 검증
    for name, level in user["skills"].items():
        if type(level) is not int or not 0 <= level <= 5:
            raise ValueError(
                f"{name}: 숙련도는 0~5 사이의 정수여야 합니다."
            )

    # 빈 입력 검증
    has_keywords = any(
        user[key]
        for key in ["competency", "interest", "aptitude", "value"]
    )

    has_skills = any(
        level > 0
        for level in user["skills"].values()
    )

    if not has_keywords and not has_skills:
        raise ValueError("최소 한 개 이상의 정보를 입력하세요.")

    # DB 데이터 불러오기
    with sqlite3.connect(db_path) as conn:

        jobs = pd.read_sql_query(
            "SELECT * FROM jobs", conn
        )

        keywords = pd.read_sql_query("""
            SELECT
                m.job_id,
                k.keyword_name,
                k.keyword_category,
                m.weight
            FROM job_keyword_matrix m
            JOIN keywords k
            ON m.keyword_id = k.keyword_id
        """, conn)

        skills = pd.read_sql_query("""
            SELECT
                m.job_id,
                s.skill_name,
                m.importance_level
            FROM job_skill_matrix m
            JOIN skills s
            ON m.skill_id = s.skill_id
            WHERE m.data_period = 'project_definition'
        """, conn)

    # 키워드 적합도 계산
    def keyword_score(job_id, category, selected):

        target = keywords[
            (keywords["job_id"] == job_id)
            & (keywords["keyword_category"] == category)
        ]

        total_weight = target["weight"].sum()

        matched_weight = target[
            target["keyword_name"].isin(selected)
        ]["weight"].sum()

        if total_weight == 0:
            return 0

        return matched_weight / total_weight * 100

    results = []

    # 직무 5개 각각 평가
    for _, job in jobs.iterrows():

        job_id = job["job_id"]

        # 1. 역량 적합도
        competency_score = keyword_score(
            job_id,
            "competency",
            user["competency"]
        )

        # 2. 기술 적합도
        required = skills[
            skills["job_id"] == job_id
        ]

        skill_total = 0
        max_total = 0

        matched_skills = []
        gap_skills = []

        for _, skill in required.iterrows():

            name = skill["skill_name"]
            importance = skill["importance_level"]

            level = user["skills"].get(name, 0)

            skill_total += level * importance
            max_total += 5 * importance

            if level > 0:
                matched_skills.append(name)

            if level < 3:
                gap_skills.append(name)

        skill_score = (
            skill_total / max_total * 100
            if max_total > 0 else 0
        )

        # 3. 흥미 적합도
        interest_score = keyword_score(
            job_id,
            "interest",
            user["interest"]
        )

        # 4. 적성 및 가치관
        aptitude_score = keyword_score(
            job_id,
            "aptitude",
            user["aptitude"]
        )

        value_score = keyword_score(
            job_id,
            "value",
            user["value"]
        )

        aptitude_value_score = (
            aptitude_score + value_score
        ) / 2

        # 5. 최종 점수
        total_score = (
            competency_score * 0.40
            + skill_score * 0.25
            + interest_score * 0.20
            + aptitude_value_score * 0.15
        )

        results.append({
            "job_id": job_id,
            "job_name": job["job_name"],
            "competency_score": competency_score,
            "skill_score": skill_score,
            "interest_score": interest_score,
            "aptitude_value_score": aptitude_value_score,
            "total_score": total_score,
            "matched_skills": ", ".join(matched_skills),
            "gap_skills": ", ".join(gap_skills)
        })

    result = pd.DataFrame(results)

    result = result.sort_values(
        ["total_score", "job_id"],
        ascending=[False, True]
    ).reset_index(drop=True)

    result.insert(0, "rank", range(1, len(result) + 1))

    return result.round(2)


# 테스트 사용자
if __name__ == "__main__":

    user = {
        "competency": [
            "데이터 분석",
            "통계 분석",
            "문제 해결"
        ],

        "skills": {
            "Python": 4,
            "SQL": 3,
            "Pandas": 3,
            "Scikit-learn": 2
        },

        "interest": [
            "데이터 분석",
            "통계"
        ],

        "aptitude": [
            "분석적 사고",
            "논리적 사고"
        ],

        "value": [
            "정확성",
            "지속적인 학습"
        ]
    }

    result = recommend_jobs(user)

    print("===== 전체 직무 추천 결과 =====")
    print(result.to_string(index=False))

    print("\n===== 추천 직무 TOP 3 =====")
    print(result[[
        "rank",
        "job_name",
        "total_score",
        "gap_skills"
    ]].head(3).to_string(index=False))

    print("\n직무 추천 알고리즘 실행 완료!")