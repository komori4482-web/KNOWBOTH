import pandas as pd
from pathlib import Path

base_dir = Path(__file__).resolve().parent
save_dir = base_dir / "data" / "processed"

skills = pd.read_csv(save_dir / "skills.csv")

# 기술 카테고리 분류
categories = {
    "Programming": [
        "Python", "SQL", "C++"
    ],

    "Framework": [
        "PyTorch", "TensorFlow", "Scikit-learn",
        "LangChain", "Hugging Face", "OpenCV",
        "AutoGen", "ROS", "Pandas", "NumPy",
        "XGBoost", "Keras", "FastAPI"
    ],

    "AI/ML": [
        "Machine Learning", "ML Algorithms",
        "Deep Learning", "CNN", "BERT",
        "Transformer", "NLP", "LLM", "RAG",
        "Fine-tuning", "LLM Fine-tuning",
        "LLM Integration", "Prompt Engineering",
        "Embeddings", "Neural Networks",
        "Diffusion Models", "Computer Vision",
        "Image Processing", "Text Processing",
        "Vision-Language Models", "Planning Systems",
        "Tool Use", "RNN"
    ],

    "Data Engineering": [
        "Spark", "Airflow", "ETL", "dbt",
        "Feature Stores", "Vector DB",
        "Storage", "Search Systems", "Kafka"
    ],

    "Infrastructure": [
        "Cloud", "Docker", "Kubernetes",
        "Linux", "CUDA", "GPU Computing",
        "Networking", "Distributed Systems",
        "MLOps", "MLflow", "Deployment",
        "Monitoring", "CI/CD"
    ],

    "Math/Statistics": [
        "Mathematics", "Statistics",
        "Advanced Statistics", "Causal Inference"
    ],

    "Software Engineering": [
        "Git", "APIs", "LLM APIs",
        "GenAI APIs", "Testing",
        "System Design", "Enterprise Architecture"
    ],

    "Soft Skills": [
        "Leadership", "Communication",
        "Problem Solving", "Agile",
        "Research", "Documentation", "Publishing"
    ],

    "Domain Knowledge": [
        "Business Analysis", "Control Systems",
        "Simulation", "Data Visualization"
    ]
}

# 추천에 필요한 추가 기술
extra_skills = [
    "Pandas", "NumPy", "XGBoost",
    "Kafka", "Keras", "FastAPI", "RNN"
]

# 기존 기술의 출처
skills["source"] = "dataset"

# 기존 기술 ID 유지
next_id = max(
    skills["skill_id"].str.split("-").str[-1].astype(int)
) + 1

# 부족한 기술 추가
for name in extra_skills:
    if name not in skills["skill_name"].values:
        skills.loc[len(skills)] = {
            "skill_name": name,
            "skill_id": f"SKILL-{next_id:03d}",
            "source": "project_definition"
        }
        next_id += 1

# 카테고리 매핑
category_mapping = {}

for category, names in categories.items():
    for name in names:
        category_mapping[name] = category

skills["skill_category"] = (
    skills["skill_name"]
    .map(category_mapping)
    .fillna("Other")
)

# 기술 유사 명칭
aliases = {
    "Cloud": "Cloud (AWS/GCP/Azure)",
    "Machine Learning": "ML",
    "CNN": "CNNs",
    "LLM": "LLMs",
    "Vector DB": "Vector DBs",
    "Prompt Engineering": "Prompt Design",
    "Transformer": "Transformers"
}

skills["aliases"] = (
    skills["skill_name"].map(aliases).fillna("")
)

# CSV 저장
skills.to_csv(
    save_dir / "skills_categorized.csv",
    index=False,
    encoding="utf-8-sig"
)

# 결과 확인
print("===== 전체 기술 개수 =====")
print(len(skills))

print("\n===== 출처별 기술 개수 =====")
print(skills["source"].value_counts())

print("\n===== 카테고리별 기술 개수 =====")
print(skills["skill_category"].value_counts())

print("\n===== 추가 기술 =====")
print(skills[skills["source"] == "project_definition"])

print("\n===== 미분류 기술 =====")
print(skills[skills["skill_category"] == "Other"])

print("\n기술 데이터 구축 완료!")