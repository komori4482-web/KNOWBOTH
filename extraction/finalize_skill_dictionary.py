import csv
import json
import sqlite3
import re

from pathlib import Path
from datetime import datetime
from collections import Counter


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT = Path(__file__).resolve().parent.parent

DB = ROOT / "database" / "knowboth_v2.db"

DATA_DIR = ROOT / "data" / "processed" / "full_analysis"

INPUT = DATA_DIR / "posting_skills.csv"

OUTPUT = DATA_DIR / "posting_skills_normalized.csv"

BACKUP_DIR = ROOT / "database" / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

VERSION = "skill_dictionary_v3"

stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

BACKUP = BACKUP_DIR / f"before_skill_finalize_{stamp}.db"


# ============================================================
# 2. 기술명 정규화
# ============================================================

def normalize(value):

    return re.sub(
        r"\s+",
        " ",
        str(value or "").strip()
    ).casefold()


ALIASES = {
    "Google Cloud": "GCP",
    "K8s": "Kubernetes",
    "Vector Database": "Vector DB",
    "Vector DBs": "Vector DB",
    "Transformers": "Transformer",
    "LLMs": "LLM",
    "CNNs": "CNN",
    "Prompt Design": "Prompt Engineering",
    "ML": "Machine Learning",
    "MS SQL": "MSSQL"
}

ALIASES = {
    normalize(k): v
    for k, v in ALIASES.items()
}


# ============================================================
# 3. 기존 9개 기술 그룹
# ============================================================

GROUPS = {

    "sql_db": [
        "SQL", "MySQL", "PostgreSQL", "Oracle",
        "SQLite", "MongoDB", "Redis", "Vector DB",
        "FAISS", "Milvus", "Pinecone", "NoSQL",
        "RDBMS", "ChromaDB", "DynamoDB",
        "MSSQL", "MariaDB", "Cassandra",
        "Firestore"
    ],

    "data_pipeline_stream": [
        "Airflow", "Databricks", "ELT", "ETL",
        "Flink", "Hadoop", "Kafka", "Spark",
        "dbt", "RabbitMQ", "Feature Stores"
    ],

    "cloud_platform": [
        "AWS", "Azure", "GCP", "SageMaker",
        "Snowflake", "Cloud", "Serverless"
    ],

    "dl_framework": [
        "JAX", "Keras", "PyTorch", "TensorFlow"
    ],

    "llm_rag_agent": [
        "Claude", "Fine-tuning", "GPT",
        "Gemini", "Haystack", "LLM",
        "LangChain", "LangGraph", "Llama",
        "LlamaIndex", "OpenAI",
        "Prompt Engineering", "RAG",
        "AI Agent", "AutoGen", "Embeddings",
        "LLM APIs", "GenAI APIs",
        "LLM Integration", "LLM Fine-tuning",
        "Tool Use"
    ],

    "container_orchestration": [
        "Docker", "Kubernetes"
    ],

    "ml_data_lib": [
        "LightGBM", "NumPy", "Pandas",
        "SciPy", "Scikit-learn", "XGBoost"
    ],

    "web_serving": [
        "Django", "FastAPI", "Flask",
        "REST API", "gRPC", "Spring Boot",
        "Express", "Nginx", "ASP.NET",
        "Spring", "Node.js", "NestJS",
        "WebSocket", "GraphQL"
    ],

    "cv_nlp": [
        "BERT", "CNN", "Computer Vision",
        "Hugging Face", "NLP", "OpenCV",
        "RNN", "Transformer", "YOLO",
        "OCR", "Object Detection",
        "Segmentation", "Pose Estimation",
        "MediaPipe", "Image Processing",
        "Text Processing", "Vision-Language Models",
        "3D Object Detection"
    ]
}

GROUP_MAP = {}

for group, names in GROUPS.items():

    for name in names:

        GROUP_MAP[normalize(name)] = group


# ============================================================
# 4. 개별 기술로 유지할 항목
# ============================================================

PROGRAMMING = """
Python|JavaScript|Java|TypeScript|C|C++|C#|Go|
Kotlin|R|Scala|Rust|PHP|Shell|Swift|Bash|
Perl|Ruby|Lua|Dart
"""

FRAMEWORKS = """
React|Next.js|Vue.js|Flutter|JPA|.NET|
Angular|Redux|React Native|Zustand|
Tailwind CSS|MyBatis|Hibernate|Svelte|
Three.js|Recoil|Nuxt.js|Ruby on Rails|
Bootstrap|Ajax|WebGL|HTML|CSS
"""

TOOLS = """
GitHub|GitLab|Jenkins|Grafana|Prometheus|
Terraform|Kubeflow|ArgoCD|Datadog|ELK Stack|
Vite|Firebase|Ubuntu|Bitbucket|Yarn|
Postman|VS Code|Swagger|React Query|
GitHub Actions|IntelliJ|Jupyter Notebook|
Visual Studio|Eclipse|pnpm|Claude Code|
Jira|Slack|Notion|Figma|Android|iOS|
Salesforce|Excel|Google Sheets|
ONNX|TensorRT|ROS 2|DevOps
"""

AI_TECH = """
3D Backbone|Point Transformer|Sparse Convolution|
3D Point Cloud Semantic/Instance Segmentation|
Point Cloud Registration|LiDAR-based Lifelong SLAM|
Self-supervised Learning|
Unsupervised Representation Learning|
Neural Signed Distance Fields|
Point Cloud Retrieval|Online Map Updating|
Map Merging|Domain Adaptation|
Generalization for 3D Perception|
멀티모달 분석|BCI
"""

OTHER_TECH = """
Elasticsearch|CAD 콘텐츠 모델링|
데이터 플랫폼 구축|데이터 마트 설계|
데이터 레이크 설계|워크플로우 자동화
"""

SOFT_SKILLS = {
    normalize(name)
    for name in [
        "Leadership",
        "Communication",
        "Problem Solving",
        "Agile",
        "Documentation",
        "Research",
        "Publishing"
    ]
}

CATEGORY_MAP = {}

for values, category in [
    (PROGRAMMING, "Programming"),
    (FRAMEWORKS, "Framework"),
    (TOOLS, "Software Tools"),
    (AI_TECH, "AI/ML"),
    (OTHER_TECH, "Technical Skills")
]:

    for name in values.split("|"):

        name = name.strip()

        if name:

            CATEGORY_MAP[normalize(name)] = category


GROUP_CATEGORIES = {
    "sql_db": "Data Engineering",
    "data_pipeline_stream": "Data Engineering",
    "cloud_platform": "Infrastructure",
    "dl_framework": "Framework",
    "llm_rag_agent": "AI/ML",
    "container_orchestration": "Infrastructure",
    "ml_data_lib": "Framework",
    "web_serving": "Software Engineering",
    "cv_nlp": "AI/ML"
}


# ============================================================
# 5. 자동 등록하지 않을 모호한 항목
# ============================================================

REVIEW_NAMES = {
    normalize(name)
    for name in [
        "AI",
        "Apache",
        "CRM 시스템",
        "전자공학",
        "컴퓨터과학",
        "뇌과학",
        "OpenAI product capabilities",
        "SDKs",
        "technical account management",
        "solutions architecture",
        "enterprise SaaS adoption"
    ]
}


# ============================================================
# 6. 기존 분석 결과 읽기
# ============================================================

with INPUT.open(
    encoding="utf-8-sig",
    newline=""
) as f:

    reader = csv.DictReader(f)

    original_columns = list(reader.fieldnames)

    rows = list(reader)

print("=" * 70)
print("KnowBoth V2 전체 기술 사전 정리")
print("=" * 70)

print("원본 기술 연결 행:", len(rows))


# ============================================================
# 7. DB 연결 및 백업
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

master = {}
canonical_names = {}
categories = {}

numbers = []

for skill_id, name, category, aliases in conn.execute("""
    SELECT skill_id, skill_name, skill_category, aliases
    FROM skills
"""):

    master[normalize(name)] = skill_id

    canonical_names[skill_id] = name

    categories[skill_id] = category

    match = re.fullmatch(r"SKILL-(\d+)", skill_id)

    if match:
        numbers.append(int(match.group(1)))

    if aliases:

        try:

            parsed = json.loads(aliases)

            if not isinstance(parsed, list):
                parsed = [aliases]

        except (ValueError, TypeError):

            parsed = re.split(r"[,;|]", aliases)

        for alias in parsed:

            master.setdefault(
                normalize(alias),
                skill_id
            )

next_id = max(numbers, default=0) + 1

statistics = Counter()

added = []
review = Counter()

normalized_rows = []


# ============================================================
# 8. 기술 사전 연결 및 신규 등록
# ============================================================

try:

    conn.execute("BEGIN IMMEDIATE")

    for row in rows:

        original_name = row["skill_name"].strip()

        key = normalize(original_name)

        canonical = ALIASES.get(key, original_name)

        key = normalize(canonical)

        skill_id = master.get(key)

        group = GROUP_MAP.get(key)

        dictionary_status = "existing"

        if key in REVIEW_NAMES:

            dictionary_status = "review_required"

            review[original_name] += 1

            group = None

        elif skill_id is None:

            category = CATEGORY_MAP.get(key)

            if group:

                category = GROUP_CATEGORIES[group]

            if category is None:

                dictionary_status = "review_required"

                review[original_name] += 1

            else:

                skill_id = f"SKILL-{next_id:03d}"

                next_id += 1

                conn.execute("""
                    INSERT INTO skills (
                        skill_id,
                        skill_name,
                        skill_category,
                        aliases,
                        source
                    )
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    skill_id,
                    canonical,
                    category,
                    None,
                    VERSION
                ))

                master[key] = skill_id

                canonical_names[skill_id] = canonical

                categories[skill_id] = category

                added.append({
                    "skill_id": skill_id,
                    "skill_name": canonical,
                    "category": category,
                    "group": group
                })

                dictionary_status = "new_candidate"

        if skill_id:

            canonical = canonical_names[skill_id]

            key = normalize(canonical)

            if dictionary_status != "review_required":

                group = GROUP_MAP.get(key, group)

        category = categories.get(skill_id)

        if dictionary_status == "review_required":

            scope = "review_required"

        elif (
            key in SOFT_SKILLS
            or category == "Soft Skills"
        ):

            scope = "soft_skill"

            group = None

        elif group:

            scope = "recommendation_group"

        else:

            scope = "individual_skill"

        # 기존 분석 근거 및 원래 기술명 보존

        updated = dict(row)

        updated.update({
            "original_skill_name": original_name,
            "skill_name": canonical,
            "skill_id": skill_id or "",
            "group": group or "",
            "dictionary_matched": int(
                skill_id is not None
            ),
            "dictionary_status": dictionary_status,
            "skill_scope": scope,
            "review_status": "pending",
            "dictionary_version": VERSION
        })

        normalized_rows.append(updated)

        statistics[scope] += 1

        if not skill_id:

            statistics["unmatched_rows"] += 1

    # ========================================================
    # 9. DB 무결성 확인
    # ========================================================

    after_postings = conn.execute("""
        SELECT COUNT(*) FROM job_postings
    """).fetchone()[0]

    after_skills = conn.execute("""
        SELECT COUNT(*) FROM skills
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

        raise RuntimeError("채용공고 개수 변경")

    if integrity != ["ok"] or fk_errors:

        raise RuntimeError("DB 무결성 검사 실패")

    conn.commit()

except Exception:

    conn.rollback()

    print("오류 발생: DB 변경 롤백")

    raise

finally:

    conn.close()


# ============================================================
# 10. 동의어 통합 및 중복 제거
# ============================================================

def number(value):

    try:
        return float(value)

    except (ValueError, TypeError):
        return None


def max_known(a, b):

    values = [
        value
        for value in [number(a), number(b)]
        if value is not None
    ]

    return max(values) if values else ""


merged = {}

for row in normalized_rows:

    key = (
        row["posting_id"],
        row["job_id"],
        row["skill_id"]
        or normalize(row["skill_name"])
    )

    if key not in merged:

        merged[key] = row

        continue

    current = merged[key]

    statistics["merged_duplicate_rows"] += 1

    old_strength = number(current.get("strength"))

    new_strength = number(row.get("strength"))

    if new_strength is not None:

        if (
            old_strength is None
            or new_strength > old_strength
        ):

            for field in [
                "strength",
                "requirement_type",
                "requirement_score"
            ]:

                current[field] = row.get(field, "")

    # 동의어 중복 언급은 보수적으로 최대값 사용

    for field in ["mentions", "raw_mentions"]:

        current[field] = max_known(
            current.get(field),
            row.get(field)
        )

    for field in [
        "evidence",
        "evidence_source",
        "original_skill_name"
    ]:

        values = [
            current.get(field),
            row.get(field)
        ]

        current[field] = " | ".join(
            dict.fromkeys(
                str(v) for v in values if v
            )
        )

final_rows = list(merged.values())


# ============================================================
# 11. 정규화된 전체 기술 CSV 저장
# ============================================================

columns = list(dict.fromkeys(
    original_columns + [
        "original_skill_name",
        "dictionary_status",
        "skill_scope",
        "dictionary_version"
    ]
))

with OUTPUT.open(
    "w",
    encoding="utf-8-sig",
    newline=""
) as f:

    writer = csv.DictWriter(
        f,
        fieldnames=columns,
        extrasaction="ignore"
    )

    writer.writeheader()

    writer.writerows(final_rows)


# ============================================================
# 12. 최종 통계
# ============================================================

unique_skills = {}

for row in final_rows:

    key = (
        row["posting_id"],
        row["skill_id"]
        or normalize(row["skill_name"])
    )

    unique_skills[key] = row

final_statistics = Counter()

group_statistics = Counter()

unmatched_names = set()

for row in unique_skills.values():

    final_statistics[row["skill_scope"]] += 1

    if row["group"]:

        group_statistics[row["group"]] += 1

    if not row["skill_id"]:

        final_statistics["unmatched"] += 1

        unmatched_names.add(row["skill_name"])


# ============================================================
# 13. 처리 보고서 저장
# ============================================================

report = {

    "version": VERSION,

    "original_rows": len(rows),

    "normalized_rows": len(final_rows),

    "unique_posting_skill_rows": len(unique_skills),

    "skills_before": before_skills,

    "skills_after": after_skills,

    "new_skills": added,

    "statistics": dict(statistics),

    "final_statistics": dict(final_statistics),

    "group_statistics": dict(group_statistics),

    "review_required_names": dict(review),

    "unmatched_names": sorted(unmatched_names),

    "integrity": integrity,

    "foreign_key_errors": len(fk_errors),

    "gemini_api_calls": 0,

    "review_status": "pending"
}

report_path = DATA_DIR / "skill_dictionary_report.json"

report_path.write_text(
    json.dumps(
        report,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)


# ============================================================
# 14. 결과 출력
# ============================================================

print("\n[기술 사전 변경 결과]")

print("기존 기술 사전:", before_skills)

print("신규 등록:", len(added))

print("최종 기술 사전:", after_skills)

print("\n[전체 기술 연결 결과]")

print("기존 연결 행:", len(rows))

print("정규화 후 연결 행:", len(final_rows))

print("공고별 고유 기술 연결:", len(unique_skills))

print(
    "동의어 중복 통합:",
    statistics["merged_duplicate_rows"]
)

for key, value in final_statistics.items():

    print(f"{key}: {value}")

print("\n[9개 기술 그룹별 연결 결과]")

for group in GROUPS:

    print(
        group,
        group_statistics[group]
    )

print("\n[남은 검토 대상 기술명]")

for name, count in review.most_common():

    print(name, count)

print("\n미연결 고유 기술 수:", len(unmatched_names))

print("\n[최종 DB 상태]")

print("기존 공고:", before_postings)

print("처리 후 공고:", after_postings)

print("DB 무결성:", integrity)

print("외래키 오류:", len(fk_errors))

print("\n정규화 기술 CSV:", OUTPUT)

print("처리 보고서:", report_path)

print("DB 백업:", BACKUP)

print("\n전체 기술 사전 정리 완료")

print("기존 분석 CSV 보존")

print("기존 채용공고 삭제 없음")

print("Gemini API 사용 없음")