import pandas as pd
from pathlib import Path

base_dir = Path(__file__).resolve().parent
save_dir = base_dir / "data" / "processed"

df = pd.read_csv(save_dir / "knowboth_classified_jobs.csv")

# 기술명 표준화 기준
skill_mapping = {
    "Cloud (AWS/GCP/Azure)": "Cloud",
    "ML": "Machine Learning",
    "CNNs": "CNN",
    "LLMs": "LLM",
    "Vector DBs": "Vector DB",
    "Prompt Design": "Prompt Engineering",
    "Transformers": "Transformer"
}

# 기술 분리
skills = df[[
    "job_id",
    "knowboth_job_id",
    "knowboth_job_name",
    "required_skills"
]].copy()

skills["skill_name"] = skills["required_skills"].str.split("|")
skills = skills.explode("skill_name")

# 공백 및 결측치 제거
skills["skill_name"] = skills["skill_name"].str.strip()
skills = skills.dropna(subset=["skill_name"])
skills = skills[skills["skill_name"] != ""]

# 기술명 표준화
skills["skill_name"] = skills["skill_name"].replace(skill_mapping)

# 동일 공고 내 중복 기술 제거
skills = skills.drop_duplicates(
    subset=["job_id", "skill_name"]
)

# 직무별 전체 공고 수
job_counts = df.groupby("knowboth_job_id").size()

# 직무별 기술 등장 횟수
matrix = skills.groupby([
    "knowboth_job_id",
    "knowboth_job_name",
    "skill_name"
]).size().reset_index(name="demand_count")

# 직무별 전체 공고 수 연결
matrix["total_postings"] = matrix["knowboth_job_id"].map(job_counts)

# 기술 요구 비율 계산 (0~1)
matrix["demand_ratio"] = (
    matrix["demand_count"] / matrix["total_postings"]
).round(4)

# 직무별 등장 횟수 기준 정렬
matrix = matrix.sort_values(
    ["knowboth_job_id", "demand_count"],
    ascending=[True, False]
)

# 전체 기술 목록 생성
skill_list = pd.DataFrame({
    "skill_name": sorted(skills["skill_name"].unique())
})

skill_list["skill_id"] = [
    f"SKILL-{i:03d}"
    for i in range(1, len(skill_list) + 1)
]

# 기술 ID 연결
matrix = matrix.merge(skill_list, on="skill_name")

# CSV 저장
skill_list.to_csv(
    save_dir / "skills.csv",
    index=False,
    encoding="utf-8-sig"
)

matrix.to_csv(
    save_dir / "job_skill_matrix.csv",
    index=False,
    encoding="utf-8-sig"
)

# 결과 확인
print("===== 표준화된 기술 개수 =====")
print(len(skill_list))

print("\n===== 직무별 기술 매트릭스 =====")
print(matrix.shape)

print("\n===== 직무별 기술 TOP 10 =====")

for job, group in matrix.groupby("knowboth_job_name"):
    print(f"\n[{job}]")
    print(group[[
        "skill_name",
        "demand_count",
        "demand_ratio"
    ]].head(10).to_string(index=False))

print("\n기술 데이터 CSV 저장 완료!")