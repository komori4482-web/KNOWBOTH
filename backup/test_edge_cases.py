from recommend_jobs import recommend_jobs

test_cases = {
    "빈 입력": {
        "competency": [],
        "skills": {},
        "interest": [],
        "aptitude": [],
        "value": []
    },

    "Python만 보유": {
        "competency": [],
        "skills": {"Python": 3},
        "interest": [],
        "aptitude": [],
        "value": []
    },

    "복합 관심 분야": {
        "competency": ["데이터 분석", "AI 서비스 개발"],
        "skills": {
            "Python": 4,
            "SQL": 3,
            "RAG": 2
        },
        "interest": ["데이터 분석", "생성형 AI"],
        "aptitude": ["분석적 사고", "창의적 사고"],
        "value": ["정확성", "기술 혁신"]
    },

    "잘못된 숙련도": {
        "competency": [],
        "skills": {"Python": 6},
        "interest": [],
        "aptitude": [],
        "value": []
    }
}

for name, user in test_cases.items():

    print("=" * 50)
    print("테스트:", name)

    expected_error = name in ["빈 입력", "잘못된 숙련도"]

    try:
        result = recommend_jobs(user)

        valid = (
            len(result) == 5
            and result["total_score"].between(0, 100).all()
        )

        print(result[[
            "rank",
            "job_name",
            "total_score"
        ]].head(3).to_string(index=False))

        print("테스트:", "PASS" if valid and not expected_error else "FAIL")

    except ValueError as e:
        print("입력 검증:", e)
        print("테스트:", "PASS" if expected_error else "FAIL")

    except Exception as e:
        print("테스트: FAIL")
        print(e)