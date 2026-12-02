import sqlite3
from recommend_jobs import recommend_jobs

conn = sqlite3.connect("knowboth.db")

user = {
    "competency": [],
    "skills": {},
    "interest": [],
    "aptitude": [],
    "value": []
}

# 모든 키워드 선택
rows = conn.execute("""
    SELECT keyword_name, keyword_category
    FROM keywords
""").fetchall()

for name, category in rows:
    user[category].append(name)

# 모든 기술 숙련도 5로 설정
rows = conn.execute("""
    SELECT skill_name FROM skills
""").fetchall()

for (name,) in rows:
    user["skills"][name] = 5

conn.close()

result = recommend_jobs(user)

print("===== 최대 점수 테스트 =====")

print(result[[
    "rank",
    "job_name",
    "total_score",
    "gap_skills"
]].to_string(index=False))

assert len(result) == 5
assert (result["total_score"] == 100).all()
assert (result["gap_skills"] == "").all()

print("\n최대 점수 테스트: PASS")

# 잘못된 숙련도 추가 검증
for level in [-1, 6, 2.5]:
    invalid_user = {
        **user,
        "skills": {"Python": level}
    }

    try:
        recommend_jobs(invalid_user)
    except ValueError:
        print(f"숙련도 {level} 차단: PASS")
    else:
        raise AssertionError("잘못된 숙련도 허용")

print("\n최종 추가 테스트 완료!")