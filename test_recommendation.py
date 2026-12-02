from recommend_jobs import recommend_jobs

test_users = {
    "ML 엔지니어": {
        "competency": [
            "모델 개발", "모델 최적화", "문제 해결"
        ],
        "skills": {
            "Python": 5,
            "Scikit-learn": 4,
            "XGBoost": 4,
            "Pandas": 4,
            "SQL": 3,
            "MLflow": 3
        },
        "interest": [
            "머신러닝", "예측 모델", "알고리즘"
        ],
        "aptitude": [
            "논리적 사고", "수학적 사고"
        ],
        "value": [
            "성능 개선", "정확성"
        ]
    },

    "딥러닝 엔지니어": {
        "competency": [
            "모델 설계", "모델 학습", "연구 능력"
        ],
        "skills": {
            "Python": 5,
            "PyTorch": 4,
            "TensorFlow": 4,
            "NumPy": 4,
            "CUDA": 3,
            "Transformer": 4
        },
        "interest": [
            "딥러닝", "이미지 인식", "자연어 처리"
        ],
        "aptitude": [
            "수학적 사고", "탐구심"
        ],
        "value": [
            "기술 혁신", "정확성"
        ]
    },

    "데이터 사이언티스트": {
        "competency": [
            "데이터 분석", "통계 분석", "데이터 시각화"
        ],
        "skills": {
            "Python": 5,
            "SQL": 4,
            "Pandas": 4,
            "Statistics": 4,
            "Scikit-learn": 4,
            "Data Visualization": 4
        },
        "interest": [
            "데이터 분석", "통계", "비즈니스 분석"
        ],
        "aptitude": [
            "분석적 사고", "수학적 사고"
        ],
        "value": [
            "근거 기반 의사결정", "정확성"
        ]
    },

    "데이터 엔지니어": {
        "competency": [
            "데이터 처리", "시스템 설계", "데이터베이스 관리"
        ],
        "skills": {
            "Python": 4,
            "SQL": 5,
            "Spark": 4,
            "Airflow": 4,
            "Kafka": 3,
            "Docker": 4,
            "Cloud": 4
        },
        "interest": [
            "데이터베이스", "데이터 파이프라인", "클라우드"
        ],
        "aptitude": [
            "구조적 사고", "논리적 사고"
        ],
        "value": [
            "안정성", "효율성"
        ]
    },

    "LLM 엔지니어": {
        "competency": [
            "AI 서비스 개발", "API 활용", "문제 해결"
        ],
        "skills": {
            "Python": 5,
            "Transformer": 4,
            "Hugging Face": 4,
            "RAG": 4,
            "Vector DB": 3,
            "LLM APIs": 4,
            "LangChain": 4
        },
        "interest": [
            "생성형 AI", "챗봇", "AI 에이전트"
        ],
        "aptitude": [
            "창의적 사고", "탐구심"
        ],
        "value": [
            "기술 혁신", "사용자 편의성"
        ]
    }
}

success = 0

for expected_job, user in test_users.items():

    result = recommend_jobs(user)

    predicted_job = result.iloc[0]["job_name"]
    score = result.iloc[0]["total_score"]

    passed = expected_job == predicted_job

    if passed:
        success += 1

    print("=" * 50)
    print("예상 직무:", expected_job)
    print("추천 직무:", predicted_job)
    print("적합도:", score)
    print("테스트:", "PASS" if passed else "FAIL")

    print("\n추천 TOP 3")
    print(result[[
        "rank",
        "job_name",
        "total_score"
    ]].head(3).to_string(index=False))

print("=" * 50)
print("===== 최종 테스트 결과 =====")
print(f"성공: {success}/{len(test_users)}")
print(f"통과율: {success / len(test_users) * 100:.1f}%")