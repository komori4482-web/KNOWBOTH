import pandas as pd
from pathlib import Path

base_dir = Path(__file__).resolve().parent
save_dir = base_dir / "data" / "processed"

# 직무별 추천 키워드
job_keywords = {
    "JOB-01": {
        "competency": ["모델 개발", "모델 최적화", "문제 해결"],
        "interest": ["머신러닝", "예측 모델", "알고리즘"],
        "aptitude": ["논리적 사고", "수학적 사고", "분석적 사고"],
        "value": ["성능 개선", "정확성", "지속적인 학습"]
    },

    "JOB-02": {
        "competency": ["모델 설계", "모델 학습", "연구 능력"],
        "interest": ["딥러닝", "이미지 인식", "자연어 처리"],
        "aptitude": ["수학적 사고", "탐구심", "논리적 사고"],
        "value": ["기술 혁신", "정확성", "지속적인 학습"]
    },

    "JOB-03": {
        "competency": ["데이터 분석", "통계 분석", "데이터 시각화"],
        "interest": ["데이터 분석", "통계", "비즈니스 분석"],
        "aptitude": ["분석적 사고", "수학적 사고", "의사소통"],
        "value": ["근거 기반 의사결정", "정확성", "비즈니스 가치"]
    },

    "JOB-04": {
        "competency": ["데이터 처리", "시스템 설계", "데이터베이스 관리"],
        "interest": ["데이터베이스", "데이터 파이프라인", "클라우드"],
        "aptitude": ["구조적 사고", "논리적 사고", "문제 해결"],
        "value": ["안정성", "효율성", "확장성"]
    },

    "JOB-05": {
        "competency": ["AI 서비스 개발", "API 활용", "문제 해결"],
        "interest": ["생성형 AI", "챗봇", "AI 에이전트"],
        "aptitude": ["창의적 사고", "탐구심", "논리적 사고"],
        "value": ["기술 혁신", "사용자 편의성", "지속적인 학습"]
    }
}

keyword_rows = []
matrix_rows = []
keyword_ids = {}

# 키워드와 직무별 가중치 생성
for job_id, categories in job_keywords.items():

    for category, names in categories.items():

        for name, weight in zip(names, [1.0, 0.8, 0.6]):

            key = (name, category)

            if key not in keyword_ids:

                keyword_id = f"KW-{len(keyword_ids) + 1:03d}"
                keyword_ids[key] = keyword_id

                keyword_rows.append({
                    "keyword_id": keyword_id,
                    "keyword_name": name,
                    "keyword_category": category,
                    "description": f"{category}: {name}"
                })

            matrix_rows.append({
                "job_id": job_id,
                "keyword_id": keyword_ids[key],
                "weight": weight
            })

# 데이터프레임 생성
keywords = pd.DataFrame(keyword_rows)
matrix = pd.DataFrame(matrix_rows)

# CSV 저장
keywords.to_csv(
    save_dir / "keywords.csv",
    index=False,
    encoding="utf-8-sig"
)

matrix.to_csv(
    save_dir / "job_keyword_matrix.csv",
    index=False,
    encoding="utf-8-sig"
)

# 결과 확인
print("===== 전체 추천 키워드 =====")
print(keywords.shape)

print("\n===== 카테고리별 키워드 개수 =====")
print(keywords["keyword_category"].value_counts())

print("\n===== 직무별 키워드 매트릭스 =====")
print(matrix.shape)

print("\n===== 직무별 키워드 개수 =====")
print(matrix["job_id"].value_counts())

print("\n추천 데이터 구축 완료!")