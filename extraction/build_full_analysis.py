import ast
import sqlite3
import re
import csv
import json
import hashlib

from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT = Path(__file__).resolve().parent.parent

DB_PATH = ROOT / "database" / "knowboth_v2.db"

SAMPLE_SCRIPT = (
    ROOT / "extraction" / "build_analysis_sample.py"
)

OUTPUT_DIR = (
    ROOT / "data" / "processed" / "full_analysis"
)

BACKUP_DIR = ROOT / "database" / "backups"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

VERSION = "rule_full_v1"

TIMESTAMP = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

BACKUP_PATH = (
    BACKUP_DIR / f"before_full_analysis_{TIMESTAMP}.db"
)


# ============================================================
# 2. 기존 샘플 분석 규칙 재사용
# 샘플 파일의 실행 부분은 실행하지 않음
# ============================================================

source = SAMPLE_SCRIPT.read_text(
    encoding="utf-8-sig"
)

tree = ast.parse(source)

required_variables = {
    "TASK_RULES",
    "SKILL_GROUPS",
    "SECTION_PATTERN"
}

required_functions = {
    "normalize_name",
    "stable_hash",
    "split_sentences",
    "extract_tasks",
    "get_sections",
    "extract_skills",
    "career_score",
    "normalize_career"
}

selected_nodes = []

for node in tree.body:

    if isinstance(node, ast.Assign):

        names = {
            target.id
            for target in node.targets
            if isinstance(target, ast.Name)
        }

        if names & required_variables:
            selected_nodes.append(node)

    elif isinstance(node, ast.FunctionDef):

        if node.name in required_functions:
            selected_nodes.append(node)

module = ast.Module(
    body=selected_nodes,
    type_ignores=[]
)

namespace = {
    "re": re,
    "hashlib": hashlib
}

exec(
    compile(module, str(SAMPLE_SCRIPT), "exec"),
    namespace
)

for name in required_variables | required_functions:

    if name not in namespace:
        raise RuntimeError(
            f"기존 분석 규칙 누락: {name}"
        )

TASK_RULES = namespace["TASK_RULES"]
SKILL_GROUPS = namespace["SKILL_GROUPS"]

normalize_name = namespace["normalize_name"]
stable_hash = namespace["stable_hash"]

extract_tasks = namespace["extract_tasks"]
extract_skills = namespace["extract_skills"]

career_score = namespace["career_score"]


# ============================================================
# 3. 공통 함수
# ============================================================

def is_missing(value):

    if value is None:
        return True

    return str(value).strip().lower() in {
        "", "none", "null", "nan", "[]", "{}"
    }


def parse_skills(value):

    if is_missing(value):
        return []

    try:

        parsed = json.loads(value)

        if isinstance(parsed, list):

            return [
                str(item).strip()
                for item in parsed
                if not is_missing(item)
            ]

    except (ValueError, TypeError):

        pass

    return [
        item.strip()
        for item in re.split(r"[|,;\n]+", str(value))
        if not is_missing(item)
    ]


def write_csv(filename, rows, columns):

    path = OUTPUT_DIR / filename

    with path.open(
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

    print(f"CSV 저장: {filename} ({len(rows)}건)")


# ============================================================
# 4. DB 연결
# ============================================================

if not DB_PATH.is_file():
    raise FileNotFoundError(DB_PATH)

conn = sqlite3.connect(DB_PATH)

conn.row_factory = sqlite3.Row

conn.execute("PRAGMA foreign_keys = ON")

with sqlite3.connect(BACKUP_PATH) as backup:
    conn.backup(backup)

before_count = conn.execute("""
    SELECT COUNT(*) FROM job_postings
""").fetchone()[0]


# ============================================================
# 5. 기존 공통역량 사전
# ============================================================

COMPETENCY_MASTER = {
    "논리적 사고": 1,
    "분석적 사고": 2,
    "수리적 사고": 3,
    "시스템 사고": 4,
    "문제해결": 5,
    "탐구성": 6,
    "실험 선호": 7,
    "창의성": 8,
    "체계성": 9,
    "협업": 10
}

competency_rows = [
    dict(row)
    for row in conn.execute("""
        SELECT * FROM competencies
        ORDER BY competency_id
    """)
]

actual_ids = {
    row["competency_id"]
    for row in competency_rows
}

if not set(COMPETENCY_MASTER.values()) <= actual_ids:

    raise RuntimeError("공통역량 ID 불일치")


# ============================================================
# 6. 기술 사전 및 동의어 연결
# ============================================================

skill_master = {}
skill_names = {}

for row in conn.execute("""
    SELECT skill_id, skill_name, aliases
    FROM skills
"""):

    skill_id = row["skill_id"]
    name = row["skill_name"]

    skill_master[normalize_name(name)] = skill_id
    skill_names[skill_id] = name

    for alias in parse_skills(row["aliases"]):

        key = normalize_name(alias)

        skill_master.setdefault(key, skill_id)

canonical_aliases = {
    "Vector Database": "Vector DB",
    "Transformers": "Transformer",
    "K8s": "Kubernetes"
}

for alias, name in canonical_aliases.items():

    key = normalize_name(name)

    if key in skill_master:

        skill_master[
            normalize_name(alias)
        ] = skill_master[key]

skill_group_map = {}

for group, names in SKILL_GROUPS.items():

    for name in names:

        key = normalize_name(name)

        skill_group_map[key] = group

        skill_id = skill_master.get(key)

        if skill_id:

            canonical = skill_names[skill_id]

            skill_group_map[
                normalize_name(canonical)
            ] = group


# ============================================================
# 7. 기술 결과 중복 통합
# ============================================================

def merge_skills(items):

    merged = {}

    for item in items:

        key = (
            item.get("skill_id")
            or normalize_name(item["skill_name"])
        )

        if key not in merged:

            merged[key] = dict(item)
            continue

        current = merged[key]

        old_mentions = current.get("raw_mentions")
        new_mentions = item.get("raw_mentions")

        if old_mentions is not None:

            if new_mentions is not None:

                # 동의어 중복 집계 방지를 위한 보수적 처리
                total = max(
                    old_mentions,
                    new_mentions
                )

                current["raw_mentions"] = total
                current["mentions"] = min(total, 3)

        old_strength = current.get("strength")
        new_strength = item.get("strength")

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

                    current[field] = item.get(field)

        evidence = [
            current.get("evidence"),
            item.get("evidence")
        ]

        current["evidence"] = " | ".join(
            dict.fromkeys(
                value for value in evidence if value
            )
        )

    return list(merged.values())


# ============================================================
# 8. 구조화 기술 데이터 분석
# ============================================================

def extract_structured_skills(value):

    results = []

    for name in parse_skills(value):

        key = normalize_name(name)

        skill_id = skill_master.get(key)

        canonical_name = (
            skill_names.get(skill_id, name)
        )

        group = skill_group_map.get(
            normalize_name(canonical_name)
        )

        results.append({
            "skill_id": skill_id,
            "skill_name": canonical_name,
            "group": group,

            # 원문이 없으므로 언급 횟수 확인 불가
            "mentions": None,
            "raw_mentions": None,

            # 필수/우대 여부 확인 불가
            "requirement_type": "unknown",
            "strength": None,
            "requirement_score": None,

            "dictionary_matched": int(
                skill_id is not None
            ),

            "evidence": name,
            "evidence_source": "required_skills",
            "review_status": "pending"
        })

    return merge_skills(results)


# ============================================================
# 9. 원문 기술 분석
# ============================================================

def analyze_text_skills(text, structured_value):

    results = extract_skills(
        text,
        skill_master
    )

    for item in results:

        key = normalize_name(
            item["skill_name"]
        )

        skill_id = skill_master.get(key)

        item["skill_id"] = skill_id

        item["dictionary_matched"] = int(
            skill_id is not None
        )

        item["evidence_source"] = "clean_text"

        if skill_id:

            item["skill_name"] = skill_names[skill_id]

    detected = {

        item.get("skill_id")
        or normalize_name(item["skill_name"])

        for item in results
    }

    # 원문 규칙에서 놓친 구조화 기술은 별도 근거로 보존

    for item in extract_structured_skills(
        structured_value
    ):

        key = (
            item.get("skill_id")
            or normalize_name(item["skill_name"])
        )

        if key not in detected:

            results.append(item)
            detected.add(key)

    return merge_skills(results)


# ============================================================
# 10. v1.2 경력 기준
# ============================================================

def analyze_career(row):

    kind = row["experience_type"]
    status = row["validation_status"]

    years = None
    career_type = "unspecified"

    if status == "valid":

        if kind == "entry":

            career_type = "entry"
            years = 0.0

        elif kind in {
            "any_experience",
            "entry_or_experienced"
        }:

            career_type = "any_experience"
            years = 0.0

        elif kind in {
            "minimum_required",
            "experience_range"
        }:

            # 해외 구조화 데이터의 실제 경력 연수를
            # 최소 요구 연수로 단정하지 않음

            if row["source"] != "AI Job Market 2025-2026":

                years = row["required_years_min"]

                if years is not None:
                    career_type = "minimum_required"

    return {
        "career_type": career_type,
        "min_years": years,
        "career_score": career_score(years),
        "career_status": status,
        "original_experience_type": kind,
        "over_five_years": int(
            years is not None and years > 5
        )
    }


# ============================================================
# 11. 전체 공고 및 직군 매핑
# ============================================================

postings = conn.execute("""
    SELECT
        p.posting_id,
        p.title,
        p.source,
        p.clean_text,
        p.required_skills,
        e.experience_type,
        e.required_years_min,
        e.validation_status

    FROM job_postings p

    LEFT JOIN posting_experience e
        ON p.posting_id = e.posting_id

    ORDER BY p.posting_id
""").fetchall()

job_mapping = defaultdict(list)

for row in conn.execute("""
    SELECT DISTINCT posting_id, job_id
    FROM posting_job_matrix
    ORDER BY posting_id, job_id
"""):

    job_mapping[
        row["posting_id"]
    ].append(row["job_id"])

print("=" * 70)
print("KnowBoth V2 전체 공고 분석")
print("=" * 70)

print("전체 공고:", len(postings))
print("기술 사전:", len(skill_names))
print("공통역량 사전:", len(competency_rows))
print("Gemini API 사용 없음")


# ============================================================
# 12. 결과 저장 변수
# ============================================================

posting_output = []
task_output = []
mapping_output = []
competency_output = []
skill_output = []
summary_output = []

statistics = Counter()

# 동일 원문은 직무행동 추출 결과 재사용

text_cache = {}

# 분석 규칙과 기술 사전 변경 여부 반영

dictionary_hash = stable_hash(
    json.dumps(
        skill_master,
        ensure_ascii=False,
        sort_keys=True
    )
)

rules_hash = stable_hash(source)

analysis_version = stable_hash(
    VERSION + dictionary_hash + rules_hash
)


# ============================================================
# 13. 전체 공고 분석
# ============================================================

try:

    for index, row in enumerate(postings, start=1):

        posting_id = row["posting_id"]

        job_ids = job_mapping[posting_id]

        text = row["clean_text"]

        has_text = not is_missing(text)

        structured_value = row["required_skills"]

        career = analyze_career(row)

        content_hash = stable_hash(
            json.dumps(
                {
                    "text": text,
                    "skills": structured_value,
                    "career": career,
                    "jobs": job_ids
                },
                ensure_ascii=False,
                sort_keys=True
            )
        )

        analysis_key = stable_hash(
            content_hash + analysis_version
        )

        # 기존 저장 결과가 있으면 재사용

        existing = conn.execute("""
            SELECT analysis_id, result_json
            FROM posting_analysis_results
            WHERE posting_id = ?
              AND analysis_key = ?
        """, (
            posting_id,
            analysis_key
        )).fetchone()

        if existing:

            analysis_id = existing["analysis_id"]

            result = json.loads(
                existing["result_json"]
            )

            tasks = result["tasks"]
            skills = result["skills"]
            competencies = result["competencies"]

            statistics["resumed"] += 1

        else:

            if has_text:

                text_hash = stable_hash(text)

                if text_hash in text_cache:

                    tasks = text_cache[text_hash]

                    statistics[
                        "reused_text_analysis"
                    ] += 1

                else:

                    tasks = extract_tasks(text)

                    text_cache[text_hash] = tasks

                skills = analyze_text_skills(
                    text,
                    structured_value
                )

            else:

                tasks = []

                skills = extract_structured_skills(
                    structured_value
                )

            competency_map = {}

            for task in tasks:

                for name, strength in (
                    task["competency_mapping"].items()
                ):

                    competency_id = (
                        COMPETENCY_MASTER.get(name)
                    )

                    if competency_id is None:

                        statistics[
                            "unmatched_competency"
                        ] += 1

                        continue

                    item = competency_map.setdefault(
                        competency_id,
                        {
                            "competency_id": competency_id,
                            "competency_name": name,
                            "connection_strength": 0,
                            "evidence": [],
                            "review_status": "pending"
                        }
                    )

                    item["connection_strength"] = max(
                        item["connection_strength"],
                        strength
                    )

                    item["evidence"].append(
                        task["evidence"]
                    )

            competencies = []

            for item in competency_map.values():

                item["evidence"] = " | ".join(
                    dict.fromkeys(item["evidence"])
                )

                competencies.append(item)

            result = {
                "posting_id": posting_id,
                "job_ids": job_ids,
                "tasks": tasks,
                "skills": skills,
                "competencies": competencies,
                "career": career,
                "has_text": has_text,
                "analysis_method": "rule_based",
                "confirmation_status": "pending",
                "review_required": True
            }

            result_json = json.dumps(
                result,
                ensure_ascii=False
            )

            # 공고 단위 저장 및 커밋
            # 중간에 종료해도 완료 결과 보존

            with conn:

                cursor = conn.execute("""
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
                """, (
                    posting_id,
                    content_hash,
                    analysis_key,
                    VERSION,
                    "none_rule_based",
                    "none",
                    VERSION,
                    VERSION,
                    dictionary_hash,
                    result_json
                ))

                analysis_id = cursor.lastrowid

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
                """, (
                    analysis_id,
                    VERSION,
                    result_json,
                    "전체 공고 규칙 기반 분석 후보"
                ))

            statistics["new_analysis"] += 1

        # ====================================================
        # 14. 공고 단위 분석 통계
        # ====================================================

        statistics["analyzed"] += 1

        if has_text:

            statistics["with_text"] += 1

        else:

            statistics["structured_only"] += 1

        if tasks:
            statistics["postings_with_tasks"] += 1

        if competencies:
            statistics["postings_with_competencies"] += 1

        if skills:
            statistics["postings_with_skills"] += 1

        statistics["tasks"] += len(tasks)

        statistics["competencies"] += len(
            competencies
        )

        statistics["skills"] += len(skills)

        statistics["unmatched_skills"] += sum(
            item.get("skill_id") is None
            for item in skills
        )

        statistics["ungrouped_skills"] += sum(
            not item.get("group")
            for item in skills
        )

        summary_output.append({
            "posting_id": posting_id,
            "analysis_id": analysis_id,
            "source": row["source"],
            "has_text": int(has_text),
            "job_count": len(job_ids),
            "task_count": len(tasks),
            "competency_count": len(competencies),
            "skill_count": len(skills),
            "review_status": "pending"
        })

        # ====================================================
        # 15. 직무행동 및 역량 연결
        # ====================================================

        for task_index, task in enumerate(
            tasks,
            start=1
        ):

            task_id = (
                f"{posting_id}:task:{task_index}"
            )

            task_output.append({
                "task_id": task_id,
                "posting_id": posting_id,
                "task_name": task["task_name"],
                "action_verb": task["action_verb"],
                "target_object": task["target_object"],
                "evidence": task["evidence"],
                "review_status": "pending"
            })

            for name, strength in (
                task["competency_mapping"].items()
            ):

                competency_id = (
                    COMPETENCY_MASTER.get(name)
                )

                if competency_id is None:
                    continue

                mapping_output.append({
                    "task_id": task_id,
                    "posting_id": posting_id,
                    "competency_id": competency_id,
                    "competency_name": name,
                    "connection_strength": strength,
                    "evidence": task["evidence"],
                    "review_status": "pending"
                })

        # ====================================================
        # 16. 복수 직군별 연결
        # ====================================================

        for job_id in job_ids:

            posting_output.append({
                "posting_id": posting_id,
                "job_id": job_id,
                "title": row["title"],
                "source": row["source"],
                "has_text": int(has_text),
                "competency_analysis_available": int(
                    has_text
                ),
                **career
            })

            for item in competencies:

                competency_output.append({
                    "posting_id": posting_id,
                    "job_id": job_id,
                    **item
                })

            for item in skills:

                skill_output.append({
                    "posting_id": posting_id,
                    "job_id": job_id,
                    **item
                })

        if index % 100 == 0 or index == len(postings):

            print(
                f"[{index}/{len(postings)}] "
                f"행동 {statistics['tasks']} | "
                f"역량 {statistics['competencies']} | "
                f"기술 {statistics['skills']}"
            )

    # ========================================================
    # 17. 최종 DB 안전성 확인
    # ========================================================

    after_count = conn.execute("""
        SELECT COUNT(*) FROM job_postings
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

    if before_count != after_count:

        raise RuntimeError(
            "채용공고 개수 변경 감지"
        )

    if integrity != ["ok"] or fk_errors:

        raise RuntimeError(
            "DB 무결성 검사 실패"
        )

finally:

    conn.close()


# ============================================================
# 18. 전체 분석 CSV 저장
# ============================================================

write_csv(
    "postings.csv",
    posting_output,
    [
        "posting_id",
        "job_id",
        "title",
        "source",
        "has_text",
        "competency_analysis_available",
        "career_type",
        "min_years",
        "career_score",
        "career_status",
        "original_experience_type",
        "over_five_years"
    ]
)

write_csv(
    "job_task.csv",
    task_output,
    [
        "task_id",
        "posting_id",
        "task_name",
        "action_verb",
        "target_object",
        "evidence",
        "review_status"
    ]
)

write_csv(
    "competency.csv",
    competency_rows,
    list(competency_rows[0].keys())
)

write_csv(
    "task_competency.csv",
    mapping_output,
    [
        "task_id",
        "posting_id",
        "competency_id",
        "competency_name",
        "connection_strength",
        "evidence",
        "review_status"
    ]
)

write_csv(
    "posting_competencies.csv",
    competency_output,
    [
        "posting_id",
        "job_id",
        "competency_id",
        "competency_name",
        "connection_strength",
        "evidence",
        "review_status"
    ]
)

write_csv(
    "posting_skills.csv",
    skill_output,
    [
        "posting_id",
        "job_id",
        "skill_id",
        "skill_name",
        "group",
        "mentions",
        "raw_mentions",
        "strength",
        "requirement_type",
        "requirement_score",
        "dictionary_matched",
        "evidence",
        "evidence_source",
        "review_status"
    ]
)

write_csv(
    "analysis_summary.csv",
    summary_output,
    [
        "posting_id",
        "analysis_id",
        "source",
        "has_text",
        "job_count",
        "task_count",
        "competency_count",
        "skill_count",
        "review_status"
    ]
)


# ============================================================
# 19. 직군별 분석 대상 수
# ============================================================

job_statistics = defaultdict(Counter)

for row in posting_output:

    job_id = row["job_id"]

    job_statistics[job_id]["total_postings"] += 1

    if row["has_text"]:

        job_statistics[job_id]["text_available"] += 1

    else:

        job_statistics[job_id]["structured_only"] += 1

    if row["min_years"] is not None:

        job_statistics[job_id]["career_available"] += 1

    if row["over_five_years"]:

        job_statistics[job_id]["over_five_years"] += 1

job_summary = []

for job_id, counts in sorted(
    job_statistics.items()
):

    job_summary.append({
        "job_id": job_id,
        **counts
    })

write_csv(
    "job_analysis_counts.csv",
    job_summary,
    [
        "job_id",
        "total_postings",
        "text_available",
        "structured_only",
        "career_available",
        "over_five_years"
    ]
)


# ============================================================
# 20. 최종 분석 보고서
# ============================================================

report = {
    "version": VERSION,
    "statistics": dict(statistics),
    "job_statistics": job_summary,
    "before_postings": before_count,
    "after_postings": after_count,
    "integrity": integrity,
    "foreign_key_errors": len(fk_errors),
    "gemini_api_calls": 0,
    "review_status": "pending"
}

report_path = (
    OUTPUT_DIR / "full_analysis_report.json"
)

report_path.write_text(
    json.dumps(
        report,
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)


# ============================================================
# 21. 최종 결과 출력
# ============================================================

print("\n" + "=" * 70)
print("KnowBoth V2 전체 분석 완료")
print("=" * 70)

for key, value in statistics.items():

    print(f"{key}: {value}")

print("\n[직군별 분석 현황]")

for row in job_summary:
    print(row)

print("\n[최종 DB 상태]")

print("기존 공고:", before_count)
print("처리 후 공고:", after_count)

print("DB 무결성:", integrity)
print("외래키 오류:", len(fk_errors))

print("\n분석 결과 경로:", OUTPUT_DIR)
print("DB 백업:", BACKUP_PATH)

print("기존 샘플 보존")
print("기존 채용공고 삭제 없음")
print("사람 검토 상태: pending")
print("Gemini API 사용 없음")