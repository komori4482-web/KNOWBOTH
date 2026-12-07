import sqlite3
import re
import csv
import json
import hashlib

from pathlib import Path
from datetime import datetime
from collections import Counter


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT = Path(__file__).resolve().parent.parent

DB_PATH = ROOT / "database" / "knowboth_v2.db"
OUTPUT_DIR = ROOT / "data" / "processed" / "analysis_sample"
BACKUP_DIR = ROOT / "database" / "backups"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

TARGET_JOB = "JOB-05"
SAMPLE_SIZE = 30
VERSION = "rule_sample_v2"

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

BACKUP_PATH = (
    BACKUP_DIR / f"before_analysis_sample_{TIMESTAMP}.db"
)


# ============================================================
# 2. 직무행동 및 공통역량 연결 사전
# 연결 강도는 검토 전 잠정값
# ============================================================

TASK_RULES = [

    (
        "데이터 분석",
        "분석",
        "데이터",
        r"데이터.{0,15}분석|통계.{0,10}분석",
        {
            "분석적 사고": 1.0,
            "수리적 사고": 0.75
        }
    ),

    (
        "모델 개발",
        "개발",
        "AI 모델",
        r"(?:AI|ML|LLM|딥러닝|머신러닝|인공지능|모델)"
        r".{0,25}(?:개발|구현)",
        {
            "논리적 사고": 0.75,
            "문제해결": 0.75
        }
    ),

    (
        "모델 학습",
        "학습",
        "AI 모델",
        r"모델.{0,15}(?:학습|훈련)|파인튜닝|fine.tuning",
        {
            "실험 선호": 0.75,
            "체계성": 0.5
        }
    ),

    (
        "모델 성능 개선",
        "개선",
        "모델 성능",
        r"(?:모델|추론|성능).{0,20}(?:최적화|개선|향상)",
        {
            "문제해결": 1.0,
            "분석적 사고": 0.75
        }
    ),

    (
        "실험 및 검증",
        "검증",
        "모델 및 가설",
        r"가설.{0,15}검증|실험.{0,15}(?:설계|수행)|"
        r"성능.{0,15}(?:평가|검증)|A/B\s*테스트",
        {
            "실험 선호": 1.0,
            "논리적 사고": 0.75,
            "분석적 사고": 0.75
        }
    ),

    (
        "데이터 파이프라인 구축",
        "구축",
        "데이터 파이프라인",
        r"(?:데이터\s*파이프라인|ETL|ELT)"
        r".{0,20}(?:설계|구축|개발|운영)",
        {
            "시스템 사고": 1.0,
            "체계성": 0.75
        }
    ),

    (
        "RAG 시스템 개발",
        "개발",
        "RAG 시스템",
        r"RAG.{0,25}(?:개발|설계|구축|구현)",
        {
            "시스템 사고": 0.75,
            "문제해결": 0.75
        }
    ),

    (
        "AI 에이전트 개발",
        "개발",
        "AI 에이전트",
        r"(?:에이전트|agent).{0,25}"
        r"(?:개발|설계|구축|구현)",
        {
            "시스템 사고": 0.75,
            "논리적 사고": 0.75
        }
    ),

    (
        "서비스 배포 및 운영",
        "운영",
        "AI 서비스",
        r"(?:모델|서비스|시스템).{0,20}(?:배포|운영)",
        {
            "시스템 사고": 0.75,
            "체계성": 0.75
        }
    ),

    (
        "문제 원인 분석 및 해결",
        "해결",
        "기술적 문제",
        r"문제.{0,15}(?:해결|분석)|"
        r"장애.{0,15}(?:해결|대응|분석)|트러블슈팅",
        {
            "문제해결": 1.0,
            "분석적 사고": 0.75
        }
    ),

    (
        "기술 연구",
        "연구",
        "신기술",
        r"(?:최신\s*기술|논문|연구\s*동향)"
        r".{0,20}(?:조사|분석|연구|파악)",
        {
            "탐구성": 1.0
        }
    ),

    (
        "신규 솔루션 설계",
        "설계",
        "신규 솔루션",
        r"(?:새로운|신규|혁신적인)"
        r".{0,25}(?:솔루션|서비스|알고리즘)"
        r".{0,15}(?:설계|개발|제안)",
        {
            "창의성": 0.75,
            "문제해결": 0.5
        }
    ),

    (
        "팀 협업",
        "협업",
        "팀 및 유관 부서",
        r"(?:팀|부서|개발자|기획자|디자이너)"
        r".{0,25}(?:협업|협력|소통)",
        {
            "협업": 1.0
        }
    ),

    (
        "기술 문서화",
        "작성",
        "기술 문서",
        r"문서화|기술\s*문서.{0,15}작성|"
        r"개발\s*문서.{0,15}관리",
        {
            "체계성": 1.0
        }
    )
]


# ============================================================
# 3. v1.2 기술 그룹
# 샘플용 잠정 기술 분류 사전
# ============================================================

SKILL_GROUPS = {

    "sql_db": [
        "SQL", "MySQL", "PostgreSQL",
        "SQLite", "MongoDB", "Redis",
        "Oracle", "Vector Database",
        "Pinecone", "Milvus", "FAISS"
    ],

    "data_pipeline_stream": [
        "ETL", "ELT", "Spark", "Kafka",
        "Airflow", "dbt", "Hadoop",
        "Flink", "Databricks"
    ],

    "cloud_platform": [
        "AWS", "Azure", "GCP",
        "Google Cloud", "SageMaker",
        "Snowflake"
    ],

    "dl_framework": [
        "PyTorch", "TensorFlow",
        "Keras", "JAX"
    ],

    "llm_rag_agent": [
        "LLM", "RAG", "LangChain",
        "LangGraph", "LlamaIndex",
        "OpenAI", "GPT", "Gemini",
        "Claude", "Llama", "Haystack",
        "Prompt Engineering", "Fine-tuning"
    ],

    "container_orchestration": [
        "Docker", "Kubernetes", "K8s"
    ],

    "ml_data_lib": [
        "Pandas", "NumPy",
        "scikit-learn", "XGBoost",
        "LightGBM", "SciPy"
    ],

    "web_serving": [
        "FastAPI", "Flask", "Django",
        "REST API", "gRPC", "Uvicorn"
    ],

    "cv_nlp": [
        "OpenCV", "NLP", "Computer Vision",
        "Hugging Face", "Transformers",
        "BERT", "YOLO", "CNN", "RNN"
    ]
}


# ============================================================
# 4. 공통 함수
# ============================================================

def normalize_name(value):

    return re.sub(
        r"[\s·_\-]+",
        "",
        str(value).strip().casefold()
    )


def stable_hash(value):

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def write_csv(filename, rows, columns):

    path = OUTPUT_DIR / filename

    with open(
        path,
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=columns,
            extrasaction="ignore"
        )

        writer.writeheader()
        writer.writerows(rows)

    print("CSV 저장:", path.name)


def split_sentences(text):

    parts = re.split(
        r"\n+|[•●▪■◆▶]|(?<=[.!?])\s+",
        text
    )

    return [
        part.strip()
        for part in parts
        if len(part.strip()) >= 3
    ]


# ============================================================
# 5. 직무행동 추출
# ============================================================

def extract_tasks(text):

    results = []
    seen = set()

    for sentence in split_sentences(text):

        for name, verb, obj, pattern, mapping in TASK_RULES:

            if not re.search(
                pattern,
                sentence,
                flags=re.IGNORECASE
            ):
                continue

            key = (name, sentence)

            if key in seen:
                continue

            seen.add(key)

            results.append({
                "task_name": name,
                "action_verb": verb,
                "target_object": obj,
                "evidence": sentence,
                "competency_mapping": mapping,
                "review_status": "pending"
            })

    return results


# ============================================================
# 6. 기술 요구 조건 구분
# ============================================================

SECTION_PATTERN = re.compile(
    r"(?P<required>"
    r"자격\s*요건|지원\s*자격|필수\s*요건|"
    r"필수\s*사항|Requirements)"
    r"|(?P<preferred>"
    r"우대\s*사항|우대\s*조건|우대\s*요건|"
    r"Preferred\s*Qualifications)"
    r"|(?P<mentioned>"
    r"주요\s*업무|담당\s*업무|기술\s*스택)"
    r"|(?P<excluded>"
    r"복지\s*및\s*혜택|근무\s*조건|채용\s*절차|"
    r"회사\s*소개)",
    re.IGNORECASE
)


def get_sections(text):

    matches = list(SECTION_PATTERN.finditer(text))

    if not matches:
        return [("unknown", text)]

    sections = []

    if matches[0].start() > 0:

        sections.append((
            "unknown",
            text[:matches[0].start()]
        ))

    for i, match in enumerate(matches):

        end = (
            matches[i + 1].start()
            if i + 1 < len(matches)
            else len(text)
        )

        sections.append((
            match.lastgroup,
            text[match.end():end]
        ))

    return sections


def extract_skills(text, skill_master):

    results = []

    strength_values = {
        "required": 1.0,
        "preferred": 0.5,
        "mentioned": 0.25
    }

    requirement_scores = {
        "required": 4,
        "preferred": 3,
        "mentioned": 2
    }

    sections = get_sections(text)

    for group, names in SKILL_GROUPS.items():

        for name in names:

            pattern = (
                r"(?<![A-Za-z0-9_])"
                + re.escape(name)
                + r"(?![A-Za-z0-9_])"
            )

            total_mentions = 0
            detected_types = set()
            evidence = []

            for section_type, section in sections:

                if section_type == "excluded":
                    continue

                matches = re.findall(
                    pattern,
                    section,
                    flags=re.IGNORECASE
                )

                if not matches:
                    continue

                total_mentions += len(matches)
                detected_types.add(section_type)

                for sentence in split_sentences(section):

                    if re.search(
                        pattern,
                        sentence,
                        flags=re.IGNORECASE
                    ):

                        evidence.append(sentence)

            if total_mentions == 0:
                continue

            known_types = [
                kind
                for kind in detected_types
                if kind in strength_values
            ]

            if known_types:

                requirement_type = max(
                    known_types,
                    key=lambda kind: strength_values[kind]
                )

            else:

                requirement_type = "unknown"

            canonical_name = {
                "Vector Database": "Vector DB",
                "Transformers": "Transformer",
                "K8s": "Kubernetes"
            }.get(name, name)

            skill_id = skill_master.get(
                normalize_name(canonical_name)
            )

            results.append({
                "skill_id": skill_id,
                "skill_name": name,
                "group": group,
                "mentions": min(total_mentions, 3),
                "raw_mentions": total_mentions,
                "requirement_type": requirement_type,
                "strength": strength_values.get(
                    requirement_type
                ),
                "requirement_score": requirement_scores.get(
                    requirement_type
                ),
                "dictionary_matched": int(
                    skill_id is not None
                ),
                "evidence": " | ".join(
                    dict.fromkeys(evidence)
                ),
                "review_status": "pending"
            })

    return results


# ============================================================
# 7. v1.2 경력 변환
# ============================================================

def career_score(years):

    if years is None:
        return None

    if years == 0:
        return 1.0

    if years < 1:
        return 1.5

    if years < 2:
        return 2.0

    if years < 3:
        return 3.0

    if years < 5:
        return 4.0

    return 5.0


def normalize_career(row):

    kind = row["experience_type"]
    status = row["validation_status"]

    if status != "valid":

        return {
            "career_type": "unspecified",
            "min_years": None,
            "career_score": None,
            "career_status": status
        }

    if kind in {"entry", "any_experience"}:

        years = 0.0

    elif kind in {
        "minimum_required",
        "experience_range"
    }:

        years = row["required_years_min"]

    else:

        years = None

    return {
        "career_type": kind,
        "min_years": years,
        "career_score": career_score(years),
        "career_status": status
    }


# ============================================================
# 8. DB 연결 및 기존 사전 불러오기
# ============================================================

if not DB_PATH.is_file():
    raise FileNotFoundError(DB_PATH)

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

conn.execute("PRAGMA foreign_keys = ON")

competencies = conn.execute(
    "SELECT * FROM competencies"
).fetchall()

competency_master = {}

# 기존 역량 ID를 사용하고 새 ID를 임의 생성하지 않음

competency_aliases = {

    "논리적 사고": [
        "논리적 사고", "논리적 사고력"
    ],

    "분석적 사고": [
        "분석적 사고", "분석적 사고력"
    ],

    "수리적 사고": [
        "수리적 사고", "수리적 사고력", "수학적 사고"
    ],

    "시스템 사고": [
        "시스템 사고", "시스템 사고력"
    ],

    "문제해결": [
        "문제해결", "문제해결력",
        "문제해결능력", "문제해결 능력"
    ],

    "탐구성": [
        "탐구성", "탐구심"
    ],

    "실험 선호": [
        "실험 선호", "실험선호도"
    ],

    "창의성": [
        "창의성", "창의적 사고"
    ],

    "체계성": [
        "체계성", "체계적 사고"
    ],

    "협업": [
        "협업", "협업 능력", "협업능력", "협업 선호"
    ]
}

for row in competencies:

    values = {
        normalize_name(value)
        for value in row
        if value is not None
    }

    for name, aliases in competency_aliases.items():

        if any(
            normalize_name(alias) in values
            for alias in aliases
        ):

            competency_master[name] = row["competency_id"]


skill_master = {}

for row in conn.execute("""
    SELECT skill_id, skill_name
    FROM skills
"""):

    skill_master[
        normalize_name(row["skill_name"])
    ] = row["skill_id"]


print("=" * 70)
print("KnowBoth V2 실제 분석 샘플 구축")
print("=" * 70)

print("기존 역량 사전:", len(competencies))
print("연결된 역량:", len(competency_master))
print("기존 기술 사전:", len(skill_master))

unmatched_competencies = sorted(
    set(competency_aliases) - set(competency_master)
)

print("미연결 역량:", unmatched_competencies)


# ============================================================
# 9. LLM 직군 샘플 선택
# 동일 원문 중복 제외
# ============================================================

candidates = conn.execute("""
    SELECT DISTINCT
        p.posting_id,
        p.title,
        p.source,
        p.clean_text,
        e.experience_type,
        e.required_years_min,
        e.validation_status

    FROM job_postings p

    JOIN posting_job_matrix m
        ON p.posting_id = m.posting_id

    LEFT JOIN posting_experience e
        ON p.posting_id = e.posting_id

    WHERE m.job_id = ?
      AND p.clean_text IS NOT NULL
      AND TRIM(p.clean_text) != ''

    ORDER BY p.posting_id
""", (TARGET_JOB,)).fetchall()


selected = []
seen_hashes = set()
source_counts = Counter()

# 출처 편중을 줄이기 위해 사람인/원티드 각각 15건

for source in ["saramin", "wanted"]:

    for row in candidates:

        if row["source"] != source:
            continue

        if source_counts[source] >= SAMPLE_SIZE // 2:
            break

        content_hash = stable_hash(row["clean_text"])

        if content_hash in seen_hashes:
            continue

        selected.append(row)
        seen_hashes.add(content_hash)
        source_counts[source] += 1


# 한 출처의 공고가 부족하면 나머지에서 충원

for row in candidates:

    if len(selected) >= SAMPLE_SIZE:
        break

    content_hash = stable_hash(row["clean_text"])

    if content_hash in seen_hashes:
        continue

    selected.append(row)
    seen_hashes.add(content_hash)
    source_counts[row["source"]] += 1


print("\n분석 가능 공고:", len(candidates))
print("선택 공고:", len(selected))
print("출처별 샘플:", dict(source_counts))


# ============================================================
# 10. DB 백업
# ============================================================

with sqlite3.connect(BACKUP_PATH) as backup:

    conn.backup(backup)


# ============================================================
# 11. 실제 분석
# ============================================================

posting_rows = []
task_rows = []
mapping_rows = []
competency_rows = []
skill_rows = []
analysis_rows = []

statistics = Counter()

try:

    conn.execute("BEGIN IMMEDIATE")

    for index, row in enumerate(selected, start=1):

        posting_id = row["posting_id"]
        text = row["clean_text"]

        tasks = extract_tasks(text)

        skills = extract_skills(
            text,
            skill_master
        )

        career = normalize_career(row)

        posting_rows.append({
            "posting_id": posting_id,
            "job_id": TARGET_JOB,
            "title": row["title"],
            "source": row["source"],
            **career
        })

        posting_competencies = {}

        for task_index, task in enumerate(tasks, start=1):

            task_key = (
                f"{posting_id}:task:{task_index}"
            )

            task_rows.append({
                "task_id": task_key,
                "posting_id": posting_id,
                "job_id": TARGET_JOB,
                "task_name": task["task_name"],
                "action_verb": task["action_verb"],
                "target_object": task["target_object"],
                "evidence": task["evidence"],
                "review_status": "pending"
            })

            for name, strength in (
                task["competency_mapping"].items()
            ):

                competency_id = competency_master.get(name)

                if competency_id is None:

                    statistics[
                        "unmatched_competency_links"
                    ] += 1

                    continue

                mapping_rows.append({
                    "task_id": task_key,
                    "posting_id": posting_id,
                    "competency_id": competency_id,
                    "competency_name": name,
                    "connection_strength": strength,
                    "evidence": task["evidence"],
                    "review_status": "pending"
                })

                if competency_id not in posting_competencies:

                    posting_competencies[competency_id] = {
                        "posting_id": posting_id,
                        "job_id": TARGET_JOB,
                        "competency_id": competency_id,
                        "competency_name": name,
                        "connection_strength": strength,
                        "evidence": [task["evidence"]],
                        "review_status": "pending"
                    }

                else:

                    item = posting_competencies[competency_id]

                    item["connection_strength"] = max(
                        item["connection_strength"],
                        strength
                    )

                    item["evidence"].append(
                        task["evidence"]
                    )

        current_competencies = []

        for item in posting_competencies.values():

            item["evidence"] = " | ".join(
                dict.fromkeys(item["evidence"])
            )

            competency_rows.append(item)
            current_competencies.append(item)

        current_skills = []

        for skill in skills:

            item = {
                "posting_id": posting_id,
                "job_id": TARGET_JOB,
                **skill
            }

            skill_rows.append(item)
            current_skills.append(item)

        result = {
            "posting_id": posting_id,
            "job_id": TARGET_JOB,
            "tasks": tasks,
            "competencies": current_competencies,
            "skills": current_skills,
            "career": career,
            "analysis_method": "rule_based",
            "confirmation_status": "pending",
            "review_required": True
        }

        content_hash = stable_hash(text)

        analysis_key = stable_hash(
            f"{posting_id}:{content_hash}:{VERSION}"
        )

        # 기존 분석 후보 저장 테이블 활용
        # 검토 전 확정 테이블에는 넣지 않음

        conn.execute("""
            INSERT INTO posting_analysis_results (
                posting_id,
                content_hash,
                analysis_key,
                model_version,
                llm_model,
                prompt_version,
                extractor_version,
                validator_version,
                dictionary_version,
                result_json,
                validation_status,
                confirmation_status,
                test_data
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                'review_required',
                'pending',
                0
            )
            ON CONFLICT(posting_id, analysis_key)
            DO NOTHING
        """, (
            posting_id,
            content_hash,
            analysis_key,
            VERSION,
            "none_rule_based",
            "none",
            VERSION,
            VERSION,
            VERSION,
            json.dumps(
                result,
                ensure_ascii=False
            )
        ))

        analysis_id = conn.execute("""
            SELECT analysis_id
            FROM posting_analysis_results
            WHERE posting_id = ?
              AND analysis_key = ?
        """, (
            posting_id,
            analysis_key
        )).fetchone()[0]

        # 검토 대기 등록

        conn.execute("""
            INSERT INTO posting_analysis_reviews (
                analysis_id,
                item_type,
                item_key,
                item_json,
                review_reason,
                review_status
            )
            VALUES (
                ?,
                'analysis',
                ?,
                ?,
                ?,
                'pending'
            )
            ON CONFLICT(
                analysis_id,
                item_type,
                item_key
            )
            DO NOTHING
        """, (
            analysis_id,
            VERSION,
            json.dumps(
                result,
                ensure_ascii=False
            ),
            "규칙 기반 직무행동·역량·기술 분석 후보"
        ))

        analysis_rows.append({
            "posting_id": posting_id,
            "job_id": TARGET_JOB,
            "analysis_id": analysis_id,
            "task_count": len(tasks),
            "competency_count": len(current_competencies),
            "skill_count": len(current_skills),
            "review_status": "pending"
        })

        statistics["analyzed"] += 1
        statistics["tasks"] += len(tasks)
        statistics["competencies"] += len(
            current_competencies
        )
        statistics["skills"] += len(current_skills)

        if tasks:
            statistics["postings_with_tasks"] += 1

        if current_competencies:
            statistics["postings_with_competencies"] += 1

        if current_skills:
            statistics["postings_with_skills"] += 1

        print(
            f"[{index}/{len(selected)}] "
            f"{posting_id} | "
            f"행동 {len(tasks)} | "
            f"역량 {len(current_competencies)} | "
            f"기술 {len(current_skills)}"
        )

    integrity = [
        row[0]
        for row in conn.execute(
            "PRAGMA integrity_check"
        )
    ]

    fk_errors = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if integrity != ["ok"] or fk_errors:

        raise RuntimeError(
            "DB 무결성 검사 실패"
        )

    conn.commit()

except Exception:

    conn.rollback()

    print("오류 발생: DB 변경 롤백")

    raise

finally:

    conn.close()


# ============================================================
# 12. 팀원 전달용 CSV 생성
# ============================================================

write_csv(
    "postings.csv",
    posting_rows,
    [
        "posting_id", "job_id",
        "title", "source",
        "career_type", "min_years",
        "career_score", "career_status"
    ]
)

write_csv(
    "job_task.csv",
    task_rows,
    [
        "task_id", "posting_id", "job_id",
        "task_name", "action_verb",
        "target_object", "evidence",
        "review_status"
    ]
)

write_csv(
    "competency.csv",
    [
        {
            "competency_id": competency_id,
            "competency_name": name
        }
        for name, competency_id
        in competency_master.items()
    ],
    [
        "competency_id",
        "competency_name"
    ]
)

write_csv(
    "task_competency.csv",
    mapping_rows,
    [
        "task_id", "posting_id",
        "competency_id", "competency_name",
        "connection_strength", "evidence",
        "review_status"
    ]
)

write_csv(
    "posting_competencies.csv",
    competency_rows,
    [
        "posting_id", "job_id",
        "competency_id", "competency_name",
        "connection_strength", "evidence",
        "review_status"
    ]
)

write_csv(
    "posting_skills.csv",
    skill_rows,
    [
        "posting_id", "job_id",
        "skill_id", "skill_name", "group",
        "mentions", "raw_mentions",
        "strength", "requirement_type",
        "requirement_score",
        "dictionary_matched",
        "evidence", "review_status"
    ]
)

write_csv(
    "analysis_summary.csv",
    analysis_rows,
    [
        "posting_id", "job_id",
        "analysis_id", "task_count",
        "competency_count", "skill_count",
        "review_status"
    ]
)


# ============================================================
# 13. 결과 출력
# ============================================================

print("\n" + "=" * 70)
print("실제 분석 샘플 구축 결과")
print("=" * 70)

print("분석 직군:", TARGET_JOB)

for key, value in statistics.items():

    print(f"{key}: {value}")

print(
    "기술 사전 미연결:",
    sum(
        row["skill_id"] is None
        for row in skill_rows
    )
)

print("DB 무결성:", integrity)
print("외래키 오류:", len(fk_errors))

print("\n분석 결과 저장: posting_analysis_results")
print("검토 정보 저장: posting_analysis_reviews")

print("CSV 저장 경로:", OUTPUT_DIR)
print("백업 파일:", BACKUP_PATH)

print("\n실제 분석 샘플 생성 완료")
print("사람 검토 상태: pending")
print("기존 채용공고 삭제 없음")
print("Gemini API 사용 없음")