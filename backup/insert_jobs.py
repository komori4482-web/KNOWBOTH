import sqlite3
from pathlib import Path

db_path = Path(__file__).resolve().parent / "knowboth.db"

conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys = ON")
cursor = conn.cursor()

jobs = [
    (
        "JOB-01",
        "ML 엔지니어",
        "머신러닝 모델 개발 및 최적화",
        "머신러닝 알고리즘 개발, 분류, 회귀, 군집화, 모델 학습 및 배포",
        None,
        "Python, Scikit-learn, XGBoost, Pandas, SQL, MLflow"
    ),
    (
        "JOB-02",
        "딥러닝 엔지니어",
        "딥러닝 모델 설계, 학습, 최적화 및 응용 서비스 개발",
        "자연어 처리, 텍스트 분류, 이미지 분류, 객체 탐지, 영상 분석",
        "NLP, CV",
        "Python, PyTorch, TensorFlow, NumPy, CUDA, Transformer"
    ),
    (
        "JOB-03",
        "데이터 사이언티스트",
        "데이터 분석, 통계 및 예측 모델링",
        "데이터 탐색, 통계 분석, 예측 모델 개발, 실험 설계, 인사이트 도출",
        None,
        "Python, SQL, Pandas, 통계학, Scikit-learn, 시각화 도구"
    ),
    (
        "JOB-04",
        "데이터 엔지니어",
        "데이터 수집, 처리 및 파이프라인 구축",
        "데이터 수집 및 통합, ETL/ELT, 데이터베이스 관리, 대용량 데이터 처리",
        None,
        "Python, SQL, Spark, Airflow, Kafka, Docker, Cloud"
    ),
    (
        "JOB-05",
        "LLM 엔지니어",
        "LLM 기반 응용 서비스 개발",
        "RAG 시스템 구축, AI 에이전트 개발, 프롬프트 최적화, LLM 평가",
        None,
        "Python, Transformer, Hugging Face, RAG, Vector DB, LLM API, LangChain"
    )
]

cursor.executemany("""
INSERT INTO jobs (
    job_id,
    job_name,
    job_description,
    main_tasks,
    sub_field,
    core_skills
)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT(job_id) DO UPDATE SET
    job_name = excluded.job_name,
    job_description = excluded.job_description,
    main_tasks = excluded.main_tasks,
    sub_field = excluded.sub_field,
    core_skills = excluded.core_skills
""", jobs)

conn.commit()
conn.close()

print("AI 직무 5개 기본 데이터 저장 완료!")