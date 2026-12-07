import json
from pathlib import Path
from datetime import datetime
from collections import Counter


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

INPUT_DIR = ROOT_DIR / "data" / "processed" / "extractions"

OUTPUT_DIR = ROOT_DIR / "data" / "processed" / "validated"

REVIEW_DIR = ROOT_DIR / "data" / "review" / "extractions"

VALIDATOR_VERSION = "0.1.0"


# ============================================================
# 2. 기술명 비교용 표준화
# ============================================================

def normalize_name(value):

    return " ".join(
        str(value or "").strip().casefold().split()
    )


def get_skill_key(skill):

    return (
        skill.get("skill_id")
        or normalize_name(skill.get("skill_name"))
    )


# ============================================================
# 3. 근거 데이터 통합
# ============================================================

def normalize_evidence(value):

    if isinstance(value, str):
        return [value.strip()] if value.strip() else []

    if isinstance(value, list):
        return [
            item.strip()
            for item in value
            if isinstance(item, str) and item.strip()
        ]

    return []


# ============================================================
# 4. 규칙 기반 + Gemini 기술 결과 통합
# ============================================================

def merge_skills(result):

    merged = {}

    dictionary = result["dictionary_result"]

    dictionary_skills = (
        dictionary["hard_skills"]
        + dictionary["soft_skills"]
    )

    sources = [
        ("dictionary", dictionary_skills),
        ("gemini", result["llm_skills"])
    ]

    for method, skills in sources:

        for skill in skills:

            key = get_skill_key(skill)

            if not key:
                continue

            if key not in merged:

                merged[key] = {
                    "skill_id": skill.get("skill_id"),
                    "skill_name": skill["skill_name"],
                    "skill_type": skill["skill_type"],
                    "methods": [],
                    "evidence": [],
                    "requirement_types": [],
                    "matched_terms": [],
                    "new_skill_candidate": False,
                    "ambiguous_alias": False,
                    "review_reasons": [],
                    "review_required": True,
                    "is_confirmed": False
                }

            target = merged[key]

            target["methods"].append(method)

            target["evidence"].extend(
                normalize_evidence(
                    skill.get("evidence")
                )
            )

            target["matched_terms"].extend(
                skill.get("matched_terms", [])
            )

            requirement = skill.get(
                "requirement_type", "unknown"
            )

            target["requirement_types"].append(
                requirement
            )

            if target["skill_type"] != skill["skill_type"]:

                target["review_reasons"].append(
                    "하드스킬·소프트스킬 분류 불일치"
                )

            if skill.get("ambiguous_alias"):

                target["ambiguous_alias"] = True

    results = []

    for skill in merged.values():

        for field in [
            "methods",
            "evidence",
            "requirement_types",
            "matched_terms"
        ]:

            skill[field] = sorted(set(skill[field]))

        requirements = set(
            skill["requirement_types"]
        ) - {"unknown"}

        if len(requirements) == 1:

            skill["requirement_type"] = next(
                iter(requirements)
            )

        else:

            skill["requirement_type"] = "unknown"

        # 필수·우대 조건 충돌 확인
        if {"required", "preferred"} <= requirements:

            skill["review_reasons"].append(
                "필수·우대 조건 중복 또는 충돌"
            )

        # 신규 기술 후보
        if not skill["skill_id"]:

            skill["new_skill_candidate"] = (
                not skill["ambiguous_alias"]
            )

            skill["review_reasons"].append(
                "기술 ID 연결 필요"
            )

        if skill["ambiguous_alias"]:

            skill["review_reasons"].append(
                "동의어 연결 대상 불명확"
            )

        # 원문 근거 누락
        if not skill["evidence"]:

            skill["review_reasons"].append(
                "원문 근거 없음"
            )

        # 분석 방법 일치 여부
        if set(skill["methods"]) == {
            "dictionary", "gemini"
        }:

            skill["agreement_status"] = "both_matched"

        elif "dictionary" in skill["methods"]:

            skill["agreement_status"] = "dictionary_only"

            skill["review_reasons"].append(
                "규칙 기반에서만 발견"
            )

        else:

            skill["agreement_status"] = "gemini_only"

            skill["review_reasons"].append(
                "Gemini에서만 발견"
            )

        # 자동 확정이 아닌 검토 후보 분류
        if skill["review_reasons"]:

            skill["validation_status"] = "manual_review"

        else:

            skill["validation_status"] = "auto_candidate"

        results.append(skill)

    return results


# ============================================================
# 5. 직무행동 중복 제거 및 검토
# ============================================================

def validate_tasks(result):

    merged = {}

    for task in result["job_tasks"]:

        key = (
            normalize_name(task.get("action_verb")),
            normalize_name(task.get("target_object")),
            str(task.get("evidence") or "").strip()
        )

        if key not in merged:

            merged[key] = {
                "task_sentence": task.get("task_sentence"),
                "action_verb": task.get("action_verb"),
                "target_object": task.get("target_object"),
                "task_type": task.get("task_type"),
                "evidence": task.get("evidence"),
                "competencies": [],
                "review_reasons": [],
                "review_required": True,
                "is_confirmed": False
            }

        target = merged[key]

        existing_ids = {
            item["competency_id"]
            for item in target["competencies"]
        }

        for competency in task.get("competencies", []):

            competency_id = competency["competency_id"]

            if competency_id not in existing_ids:

                target["competencies"].append(
                    dict(competency)
                )

                existing_ids.add(competency_id)

    results = []

    for task in merged.values():

        if not task["evidence"]:

            task["review_reasons"].append(
                "직무행동 원문 근거 없음"
            )

        if not task["action_verb"]:

            task["review_reasons"].append(
                "행동 동사 누락"
            )

        if not task["target_object"]:

            task["review_reasons"].append(
                "업무 대상 누락"
            )

        if not task["competencies"]:

            task["review_reasons"].append(
                "연결된 공통 역량 없음"
            )

        for competency in task["competencies"]:

            competency["review_required"] = True

            if not competency.get("evidence"):

                task["review_reasons"].append(
                    "역량 연결 근거 없음"
                )

            if competency.get("competency_name") in [
                "실험 선호",
                "협업 선호",
                "탐구성"
            ]:

                task["review_reasons"].append(
                    "업무 요구와 개인 성향 구분 필요"
                )

        task["review_reasons"] = sorted(
            set(task["review_reasons"])
        )

        task["validation_status"] = (
            "manual_review"
            if task["review_reasons"]
            else "auto_candidate"
        )

        results.append(task)

    return results


# ============================================================
# 6. 전체 분석 결과 통합
# ============================================================

def validate_result(result):

    skills = merge_skills(result)

    tasks = validate_tasks(result)

    auto_skills = [
        skill for skill in skills
        if skill["validation_status"] == "auto_candidate"
    ]

    review_skills = [
        skill for skill in skills
        if skill["validation_status"] == "manual_review"
    ]

    auto_tasks = [
        task for task in tasks
        if task["validation_status"] == "auto_candidate"
    ]

    review_tasks = [
        task for task in tasks
        if task["validation_status"] == "manual_review"
    ]

    new_skills = [
        skill for skill in skills
        if skill["new_skill_candidate"]
    ]

    competency_counts = Counter()

    for task in tasks:

        for competency in task["competencies"]:

            competency_counts[
                competency["competency_name"]
            ] += 1

    rejected_skills = result.get("rejected_skills", [])

    rejected_tasks = result.get("rejected_tasks", [])

    review_reasons = list(
        result.get("review_reasons", [])
    )

    if review_skills:
        review_reasons.append("기술 검토 대상 존재")

    if review_tasks:
        review_reasons.append("직무행동 검토 대상 존재")

    if rejected_skills or rejected_tasks:
        review_reasons.append("검증 미통과 데이터 존재")

    if not skills:
        review_reasons.append("기술 추출 결과 없음")

    if not tasks:
        review_reasons.append("직무행동 추출 결과 없음")

    return {
        "skills": skills,
        "job_tasks": tasks,
        "keywords": result["dictionary_result"]["keywords"],
        "auto_candidate_skills": auto_skills,
        "review_skills": review_skills,
        "auto_candidate_tasks": auto_tasks,
        "review_tasks": review_tasks,
        "new_skill_candidates": new_skills,
        "rejected_skills": rejected_skills,
        "rejected_tasks": rejected_tasks,
        "competency_counts": dict(competency_counts),
        "review_reasons": sorted(set(review_reasons)),
        "summary": {
            "total_skills": len(skills),
            "hard_skills": sum(
                s["skill_type"] == "hard"
                for s in skills
            ),
            "soft_skills": sum(
                s["skill_type"] == "soft"
                for s in skills
            ),
            "auto_candidate_skills": len(auto_skills),
            "review_skills": len(review_skills),
            "new_skill_candidates": len(new_skills),
            "total_tasks": len(tasks),
            "auto_candidate_tasks": len(auto_tasks),
            "review_tasks": len(review_tasks),
            "unique_competencies": len(competency_counts),
            "rejected_count": (
                len(rejected_skills)
                + len(rejected_tasks)
            )
        },
        "llm_model": result.get("llm_model"),
        "prompt_version": result.get("prompt_version"),
        "extractor_version": result.get("extractor_version"),
        "validator_version": VALIDATOR_VERSION,
        "validation_status": (
            "review_required"
            if review_reasons
            else "auto_candidate"
        ),
        "is_confirmed": False,
        "review_required": True,
        "db_save_allowed": False,
        "database_modified": False,
        "validated_at": datetime.now().isoformat()
    }


# ============================================================
# 7. 기존 추출 테스트 결과 불러오기
# ============================================================

def load_latest_result():

    files = list(
        INPUT_DIR.glob("extraction_test_*.json")
    )

    if not files:

        raise FileNotFoundError(
            "기존 추출 결과 파일이 없습니다."
        )

    latest_file = max(
        files,
        key=lambda path: path.stat().st_mtime
    )

    with open(
        latest_file, "r", encoding="utf-8"
    ) as file:

        result = json.load(file)

    return latest_file, result


# ============================================================
# 8. JSON 결과 저장
# ============================================================

def save_json(path, data):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(path, "w", encoding="utf-8") as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )


def save_results(result, source_file):

    run_id = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output = OUTPUT_DIR / run_id

    review = REVIEW_DIR / run_id

    result["source_file"] = source_file.name

    # 이번 실행은 가상 데이터 테스트
    result["test_data"] = True

    save_json(
        output / "validated_result.json",
        result
    )

    save_json(
        output / "auto_candidates.json",
        {
            "skills": result["auto_candidate_skills"],
            "tasks": result["auto_candidate_tasks"],
            "is_confirmed": False,
            "test_data": True
        }
    )

    save_json(
        review / "review_required.json",
        {
            "skills": result["review_skills"],
            "tasks": result["review_tasks"],
            "rejected_skills": result["rejected_skills"],
            "rejected_tasks": result["rejected_tasks"],
            "review_reasons": result["review_reasons"],
            "test_data": True
        }
    )

    save_json(
        review / "new_skill_candidates.json",
        result["new_skill_candidates"]
    )

    return output, review


# ============================================================
# 9. 테스트 실행
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 분석 결과 통합 및 검증")
    print("=" * 60)

    source_file, raw_result = load_latest_result()

    print("\n분석 대상:", source_file.name)

    result = validate_result(raw_result)

    print("\n[통합 기술 결과]")

    for skill in result["skills"]:

        print(
            f"- {skill['skill_name']} | "
            f"{skill['requirement_type']} | "
            f"{skill['agreement_status']} | "
            f"{skill['validation_status']}"
        )

    print("\n[신규 기술 후보]")

    for skill in result["new_skill_candidates"]:

        print("-", skill["skill_name"])

    print("\n[직무행동 검토 결과]")

    for task in result["job_tasks"]:

        print(
            f"- {task['task_sentence']} | "
            f"{task['validation_status']}"
        )

        for reason in task["review_reasons"]:

            print("  검토 사유:", reason)

    print("\n[공통 역량 연결 횟수]")

    for name, count in result["competency_counts"].items():

        print(f"{name}: {count}")

    print("\n[최종 분석 요약]")

    for key, value in result["summary"].items():

        print(f"{key}: {value}")

    output, review = save_results(
        result,
        source_file
    )

    print("\n통합 결과 저장:", output)

    print("검토 대상 저장:", review)

    print("\n" + "=" * 60)
    print("분석 결과 통합 및 검증 완료")
    print("Gemini API 추가 호출 없음")
    print("자동 확정 없음")
    print("테스트 데이터 DB 저장 금지")
    print("기존 DB 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()