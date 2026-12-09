"""
KnowBoth 추천 서비스
====================

설문 입력 → 6개 영역 사용자 점수 → 직군 기준 점수와 가중 유클리드 거리 → 수준 근접도(Match)·TOP3

입력 방식 (2026-12-08 변경)
- 흥미·적성·가치관: 하위 영역 9개를 1~5점으로 받는다. (실제 설문은 45문항의 하위 영역 평균)
- 하드스킬 (2026-12-08 재변경, 팀 결정): 대시보드 설문대로 기술별 숙련도 1~5점을 받는다.
      payload["hard_levels"] = {"Python": 4, "SQL": 3, ...}
      사용자 하드스킬 점수 = 입력한 기술 숙련도 평균 (미입력 기술은 빼고 평균, 1개 이상 필요)
      → 모든 직군에서 같은 값이다.
  (참고) 'hard_levels' 가 없고 'skills'(보유 기술 목록)만 오면 아래 보유 기술 방식으로 계산한다.
        /test 계산 확인 화면용으로만 남겨 둔 방식이다.
- 소프트스킬: 직군 기준과 같은 4개 역량(문제 해결·체계성·협업·창의성)을 1~5점으로 자기평가한다.
- 경력: 0~5점 (신입 0, 1년 미만 1, 1~2년 2, 2~3년 3, 3~5년 4, 5년 이상 5)

계산 원칙
- 직군 기준 점수 파일과 계산식(calculate_job_profiles.py)은 바꾸지 않는다.
- (보유 기술 방식일 때) 하드스킬 사용자 점수는 직군 기준 그룹 점수와 '같은 식'을 그대로 쓴다.
      직군 기준  R(직군, 그룹) = Σ I × Req                     ÷ Σ I
      사용자     U(직군, 그룹) = Σ I × (가진 기술이면 Req, 아니면 1) ÷ Σ I
  I = 기술 중요도, Req = 요구 강도(필수 4 · 우대 3 · 언급 2), 1 = 경험 없음.
  기준 점수 계산에 쓰인 기술(eligible_for_scoring = 1)만 쓰고, 공통 그룹 평균을 하드스킬 점수로 한다.
  → 직군이 요구하는 기술을 모두 가지면 직군 기준과 같아지고, 기준을 넘어서 멀어지는 일은 없다.
  → 하드스킬 점수는 직군마다 다르게 계산된다(직군별 중요도 I 가 다르기 때문).
- 거리: d = √ Σ w × ((사용자 − 기준) / 척도 폭)², Match = (1 − d) × 100
  w = 1/6, 척도 폭 = 1~5점 영역 4, 경력(0~5점) 5.

외부 패키지 없이 표준 라이브러리만 사용한다.
"""

from __future__ import annotations

import csv
import math
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE_DIR = ROOT / "data" / "processed" / "job_profiles"
ANALYSIS_DIR = ROOT / "data" / "processed" / "full_analysis"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ALGORITHM_VERSION = "match_v1.4_hard_proficiency"
ALGORITHM_VERSION_OWNED = "match_v1.3_owned_skills"

# ============================================================
# 1. 영역·척도 설정
# ============================================================

AXES = ["interest", "aptitude", "work_values", "hard_skill", "soft_skill", "career"]

AXIS_LABELS = {
    "interest": "흥미",
    "aptitude": "적성",
    "work_values": "가치관",
    "hard_skill": "하드스킬",
    "soft_skill": "소프트스킬",
    "career": "경력",
}

AXIS_WEIGHTS = {axis: 1 / 6 for axis in AXES}

# 점수 차이를 0~1로 정규화할 때 나누는 값 (최대 차이)
SCALE_WIDTH = {axis: 4.0 for axis in AXES}
SCALE_WIDTH["career"] = 5.0

# 가지지 않은 기술의 값 (1 = 경험 없음, Req 의 최솟값 2 보다 한 단계 낮음)
NOT_OWNED_LEVEL = 1.0

# 대시보드 설문의 하드스킬 숙련도 항목 (frontend/source 원본 hardNames 와 같게 유지)
HARD_PROFICIENCY_SKILLS = ["Python", "SQL", "Java", "JavaScript", "PyTorch", "데이터 분석"]
HARD_LEVEL_LABELS = ["개념 이해", "도움 받아 활용", "스스로 활용", "복잡한 작업", "자유롭게 활용"]
LOW_LEVEL_MAX = 2   # 이 점수 이하인 기술을 '보완할 기술'로 보여 준다

# 흥미·적성·가치관 하위 영역 (calculate_remaining_scores.py 와 같은 코드)
SUBDIMENSIONS = {
    "interest": [("I", "탐구형"), ("R", "현실형"), ("C", "관습형")],
    "aptitude": [("MATH", "수리 및 자료해석"), ("LOGIC", "논리추리"), ("APPLICATION", "창의 및 응용")],
    "work_values": [("GROWTH", "성장"), ("ACHIEVEMENT", "성취 및 보상"), ("STABILITY", "안정 및 협업")],
}
_DIMENSION_KEY = {"interest": "INTEREST", "aptitude": "APTITUDE", "work_values": "WORK_VALUES"}

# 소프트스킬 4개 역량 = job_soft_skill_profiles.csv 의 4개 열과 같은 기준
SOFT_COMPETENCIES = [
    ("problem_solving", "문제 해결", "problem_solving_score", ["Problem Solving", "Research", "Business Analysis"]),
    ("systematic", "체계성", "systematic_score", ["Documentation", "Publishing"]),
    ("collaboration", "협업", "collaboration_score", ["Communication", "Leadership", "Agile"]),
    ("creativity", "창의성", "creativity_score", ["새로운 방법 시도", "아이디어 제안"]),
]

# 경력 선택지 (사용자 입력 = 0~5점)
CAREER_CHOICES = [
    (0, "관련 실무 경험이 없는 신입"),
    (1, "실무 경험 1년 미만"),
    (2, "1년 이상 2년 미만"),
    (3, "2년 이상 3년 미만"),
    (4, "3년 이상 5년 미만"),
    (5, "5년 이상"),
]

# 직군 경력 기준 점수는 예전 1~5 환산(0년 = 1.0)으로 저장돼 있다.
# 사용자 0~5 척도와 같은 구간끼리 맞춘다. (calculate_job_profiles.career_score 의 구간 기준)
OLD_TO_NEW_CAREER = {1.0: 0, 1.5: 1, 2.0: 2, 3.0: 3, 4.0: 4, 5.0: 5}

# ============================================================
# 2. 기술 그룹 (대분류) 설정
# ============================================================

# 점수에 반영되는 9개 그룹 (calculate_job_profiles.GROUPS 와 같은 id)
SCORED_GROUP_LABELS = {
    "sql_db": "데이터베이스",
    "data_pipeline_stream": "데이터 파이프라인",
    "cloud_platform": "클라우드",
    "container_orchestration": "컨테이너",
    "ml_data_lib": "머신러닝·데이터 라이브러리",
    "dl_framework": "딥러닝 프레임워크",
    "llm_rag_agent": "LLM·RAG·에이전트",
    "cv_nlp": "컴퓨터 비전·NLP",
    "web_serving": "웹·서빙",
}

# 기준 점수 그룹에 속하지 않는 개별 기술(skill_scope = individual_skill)의 분류.
# 하드스킬 점수에는 반영되지 않지만, 공고에 나온 기술이라 선택 항목으로 모두 보여준다.
# 목록에 없는 기술은 '기타 기술'로 들어간다.
INDIVIDUAL_CATEGORIES = [
    ("lang", "프로그래밍 언어", {
        "Python", "JavaScript", "TypeScript", "Java", "C++", "C", "C#", "Go", "Kotlin", "R", "Scala",
        "Rust", "PHP", "Shell", "Bash", "Ruby", "Perl", "Lua", "Dart", "HTML", "CSS"}),
    ("dev_tools", "개발 도구·협업", {
        "Git", "GitHub", "GitLab", "Bitbucket", "Jira", "Slack", "Notion", "Figma", "CI/CD", "Jenkins",
        "GitHub Actions", "ArgoCD", "Terraform", "DevOps", "Jupyter Notebook", "VS Code", "Visual Studio",
        "IntelliJ", "Eclipse", "Postman", "Swagger", "Claude Code", "Yarn", "pnpm", "Excel", "Google Sheets"}),
    ("ml_concept", "머신러닝·통계 개념", {
        "Machine Learning", "Deep Learning", "Statistics", "Advanced Statistics", "ML Algorithms",
        "Causal Inference", "Data Visualization", "Mathematics", "Neural Networks", "Simulation",
        "Diffusion Models", "Self-supervised Learning", "Unsupervised Representation Learning",
        "Domain Adaptation", "AI"}),
    ("mlops_infra", "MLOps·인프라", {
        "MLOps", "MLflow", "Kubeflow", "CUDA", "GPU Computing", "Deployment", "Monitoring", "Grafana",
        "Prometheus", "Datadog", "Elasticsearch", "Apache", "Linux", "Ubuntu", "Storage", "Networking",
        "ONNX", "TensorRT"}),
    ("system", "시스템·설계", {
        "System Design", "Distributed Systems", "APIs", "Search Systems", "Enterprise Architecture",
        "Testing", "Planning Systems", "Control Systems", "ROS", "ROS 2"}),
    ("frontend_app", "프론트엔드·앱", {
        "React", "Next.js", "Vue.js", "Angular", "Svelte", "Nuxt.js", "Android", "iOS", "Flutter",
        "React Native", "Ajax", "Redux", "Recoil", "Zustand", "React Query", "Tailwind CSS", "Bootstrap",
        "Three.js", "WebGL", "Firebase"}),
    ("backend_etc", "백엔드 프레임워크", {
        "JPA", "Hibernate", "MyBatis", ".NET", "Ruby on Rails"}),
]
OTHER_CATEGORY = ("etc", "기타 기술")

# 화면에 보여줄 그룹 순서
GROUP_ORDER = [
    "lang", "dev_tools", "system", "sql_db", "data_pipeline_stream", "cloud_platform",
    "container_orchestration", "mlops_infra", "ml_data_lib", "ml_concept", "dl_framework",
    "llm_rag_agent", "cv_nlp", "web_serving", "backend_etc", "frontend_app", "etc",
]


# ============================================================
# 3. 데이터 읽기
# ============================================================

def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _num(value):
    try:
        if value is None or str(value).strip() == "":
            return None
        return float(value)
    except ValueError:
        return None


REMAINING_SCORES_PATH = PROFILE_DIR / "job_remaining_scores.csv"


def _load_provisional_scores() -> dict:
    """
    흥미·적성·가치관 기준 점수 (PENDING).
    1순위: job_remaining_scores.csv  (extraction/calculate_remaining_from_postings.py 결과:
           공고 데이터 환산 25개 + 수동 평정 초안 20개, 대표 영역 = 하위 3개 평균)
    2순위: calculate_remaining_scores.py 의 수동 평정 초안
    """
    if REMAINING_SCORES_PATH.is_file():
        acc = defaultdict(lambda: defaultdict(list))
        for r in _read_csv(REMAINING_SCORES_PATH):
            v = _num(r.get("score"))
            if v is not None:
                acc[r["job_id"]][r["dimension"]].append(v)
        result = {}
        for job_id, dims in acc.items():
            result[job_id] = {axis: (sum(dims[key]) / len(dims[key]) if dims.get(key) else None)
                              for axis, key in _DIMENSION_KEY.items()}
        if result:
            return result
    try:
        import calculate_remaining_scores as crs
    except ImportError:
        return {}
    result = {}
    for job_id, profile in crs.PROFILES.items():
        result[job_id] = {
            axis: crs.calculate_dimension_score(profile, key)
            for axis, key in _DIMENSION_KEY.items()
        }
    return result


@lru_cache(maxsize=1)
def load_reference() -> dict:
    """직군 기준 점수와 기술별 중요도·요구 강도를 읽는다."""
    rec = _read_csv(PROFILE_DIR / "job_recommendation_profiles.csv")
    soft = {r["job_id"]: r for r in _read_csv(PROFILE_DIR / "job_soft_skill_profiles.csv")}
    skills = _read_csv(PROFILE_DIR / "job_skill_profiles.csv")
    provisional = _load_provisional_scores()

    jobs, warnings = {}, []
    for r in rec:
        job_id = r["job_id"]
        base = {
            "interest": _num(r.get("interest_score")),
            "aptitude": _num(r.get("aptitude_score")),
            "work_values": _num(r.get("work_values_score")),
            "hard_skill": _num(r.get("hard_skill_score")),
            "soft_skill": _num(r.get("soft_skill_score")),
            "career": None,
        }
        # 흥미·적성·가치관이 DB 파일에 아직 없으면 잠정 기준 점수를 쓴다.
        used_provisional = False
        for axis in ("interest", "aptitude", "work_values"):
            if base[axis] is None and job_id in provisional:
                base[axis] = provisional[job_id][axis]
                used_provisional = True
        old_career = _num(r.get("career_score"))
        if old_career is not None:
            base["career"] = OLD_TO_NEW_CAREER.get(round(old_career, 1))
            if base["career"] is None:
                base["career"] = max(0.0, min(5.0, old_career - 1.0))   # 구간에 없으면 선형 근사
        jobs[job_id] = {
            "job_id": job_id,
            "job_name": r["job_name"],
            "base": base,
            "common_groups": [g for g in (r.get("common_groups") or "").split("|") if g],
            "soft_detail": {key: _num(soft.get(job_id, {}).get(col)) for key, _, col, _ in SOFT_COMPETENCIES},
            "provisional_axes": used_provisional,
            "review_status": r.get("review_status", ""),
        }
    if any(j["provisional_axes"] for j in jobs.values()):
        warnings.append("흥미·적성·가치관 기준 점수는 공고 데이터 환산(흥미·수리·논리) + 수동 평정 초안(창의응용·가치관)으로 만든 잠정값(PENDING)이에요."
                        if REMAINING_SCORES_PATH.is_file() else
                        "흥미·적성·가치관 기준 점수는 팀 수동 평정 초안(PENDING)이에요.")
    warnings.append("경력 기준 점수는 예전 1~5 환산값을 0~5 척도로 바꿔 비교해요.")

    # 기준 점수 계산에 쓰인 기술만: job_id → group → [(skill_name, I, Req)]
    weights = defaultdict(lambda: defaultdict(list))
    for r in skills:
        if r.get("eligible_for_scoring") != "1":
            continue
        I, Req = _num(r.get("I")), _num(r.get("Req"))
        if I is None or Req is None or I <= 0:
            continue
        weights[r["job_id"]][r["group"]].append((r["skill_name"], I, Req))

    return {"jobs": jobs, "weights": weights, "warnings": warnings}


@lru_cache(maxsize=1)
def build_skill_catalog() -> dict:
    """설문 화면용 기술 목록: 공고에 나온 모든 기술을 대분류(그룹) - 소분류(기술)로 묶는다."""
    rows = _read_csv(ANALYSIS_DIR / "posting_skills_normalized.csv")
    counts, group_of, scored = Counter(), {}, set()
    seen = set()
    for r in rows:
        scope, name = r.get("skill_scope"), (r.get("skill_name") or "").strip()
        if not name or scope not in ("recommendation_group", "individual_skill"):
            continue   # soft_skill 은 4개 역량 자기평가로, review_required 는 검토 전이라 제외
        key = (r.get("posting_id"), name)
        if key in seen:
            continue
        seen.add(key)
        counts[name] += 1                                  # 언급 공고 수
        if scope == "recommendation_group" and r.get("group") in SCORED_GROUP_LABELS:
            group_of[name] = r["group"]
            scored.add(name)

    def category(name):
        if name in group_of:
            return group_of[name]
        for gid, _, names in INDIVIDUAL_CATEGORIES:
            if name in names:
                return gid
        return OTHER_CATEGORY[0]

    labels = dict(SCORED_GROUP_LABELS)
    labels.update({gid: label for gid, label, _ in INDIVIDUAL_CATEGORIES})
    labels[OTHER_CATEGORY[0]] = OTHER_CATEGORY[1]

    grouped = defaultdict(list)
    for name, n in counts.items():
        grouped[category(name)].append({"name": name, "count": n, "scored": name in scored})

    groups = []
    for gid in GROUP_ORDER:
        if not grouped.get(gid):
            continue
        items = sorted(grouped[gid], key=lambda x: (-x["count"], x["name"].lower()))
        groups.append({
            "id": gid,
            "label": labels[gid],
            "scored": gid in SCORED_GROUP_LABELS,
            "skills": items,
        })

    return {
        "groups": groups,
        "skill_total": sum(len(g["skills"]) for g in groups),
        "subdimensions": {axis: [{"code": c, "label": l} for c, l in items] for axis, items in SUBDIMENSIONS.items()},
        "soft": [{"key": k, "label": l, "examples": ex} for k, l, _, ex in SOFT_COMPETENCIES],
        "career": [{"value": v, "label": l} for v, l in CAREER_CHOICES],
        "hard_proficiency": {"skills": HARD_PROFICIENCY_SKILLS, "levels": HARD_LEVEL_LABELS},
        "axis_labels": AXIS_LABELS,
    }


# ============================================================
# 4. 점수 계산
# ============================================================

def user_hard_score(owned: set[str], job_id: str, ref: dict | None = None) -> dict:
    """하드스킬 사용자 점수 (직군 기준 그룹 점수와 같은 식)."""
    ref = ref or load_reference()
    job = ref["jobs"][job_id]
    weights = ref["weights"][job_id]
    groups, missing = {}, []
    for group in job["common_groups"]:
        items = weights.get(group, [])
        total_I = sum(I for _, I, _ in items)
        if total_I <= 0:
            continue
        user_num = sum(I * (Req if name in owned else NOT_OWNED_LEVEL) for name, I, Req in items)
        base_num = sum(I * Req for _, I, Req in items)
        groups[group] = {
            "label": SCORED_GROUP_LABELS.get(group, group),
            "user": user_num / total_I,
            "base": base_num / total_I,
            "owned": sorted(name for name, _, _ in items if name in owned),
            "skill_count": len(items),
        }
        for name, I, Req in items:
            if name not in owned:
                # 이 기술을 익히면 그룹 점수가 오르는 정도 (중요도 비중 × (요구 강도 − 1))
                missing.append({"skill": name, "group": SCORED_GROUP_LABELS.get(group, group),
                                "gain": I / total_I * (Req - NOT_OWNED_LEVEL), "Req": Req})
    if not groups:
        return {"score": None, "groups": {}, "missing": []}
    score = sum(g["user"] for g in groups.values()) / len(groups)
    missing.sort(key=lambda m: -m["gain"])
    return {"score": score, "groups": groups, "missing": missing[:5]}


def user_hard_proficiency(levels: dict) -> dict:
    """하드스킬 사용자 점수 (숙련도 방식): 입력한 기술 숙련도 평균."""
    rated = {str(k): float(v) for k, v in levels.items() if v is not None}
    if not rated:
        return {"score": None, "levels": {}, "low": []}
    low = sorted((k for k, v in rated.items() if v <= LOW_LEVEL_MAX), key=lambda k: rated[k])
    return {"score": sum(rated.values()) / len(rated), "levels": rated, "low": low}


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def validate_payload(payload: dict) -> list[str]:
    """입력 누락을 찾는다. 누락 영역을 임의로 채우지 않는다(알고리즘 가이드 19.6)."""
    missing = []
    sub = payload.get("subdimensions") or {}
    for axis, items in SUBDIMENSIONS.items():
        for code, label in items:
            v = sub.get(code)
            if not isinstance(v, (int, float)) or not 1 <= v <= 5:
                missing.append(f"{AXIS_LABELS[axis]} · {label}")
    soft = payload.get("soft") or {}
    for key, label, _, _ in SOFT_COMPETENCIES:
        v = soft.get(key)
        if not isinstance(v, (int, float)) or not 1 <= v <= 5:
            missing.append(f"소프트스킬 · {label}")
    career = payload.get("career")
    if not isinstance(career, (int, float)) or not 0 <= career <= 5:
        missing.append("경력")
    if "hard_levels" in payload:
        levels = payload.get("hard_levels")
        if not isinstance(levels, dict):
            missing.append("하드스킬 숙련도 형식")
        else:
            rated = [v for v in levels.values() if v is not None]
            if not rated:
                missing.append("하드스킬 숙련도(1개 이상)")
            elif any(not isinstance(v, (int, float)) or not 1 <= v <= 5 for v in rated):
                missing.append("하드스킬 숙련도(1~5점)")
    elif not isinstance(payload.get("skills", []), list):
        missing.append("보유 기술 형식")
    return missing


def recommend(payload: dict, top_k: int = 3) -> dict:
    """설문 입력으로 5개 직군의 Match 와 TOP3 를 계산한다."""
    missing = validate_payload(payload)
    if missing:
        raise ValueError("입력이 필요한 항목: " + ", ".join(missing))

    ref = load_reference()
    sub, soft = payload["subdimensions"], payload["soft"]
    proficiency_mode = "hard_levels" in payload
    owned = {str(s) for s in payload.get("skills", [])}
    prof = user_hard_proficiency(payload["hard_levels"]) if proficiency_mode else None

    common = {
        "interest": _mean(sub[c] for c, _ in SUBDIMENSIONS["interest"]),
        "aptitude": _mean(sub[c] for c, _ in SUBDIMENSIONS["aptitude"]),
        "work_values": _mean(sub[c] for c, _ in SUBDIMENSIONS["work_values"]),
        "soft_skill": _mean(soft[k] for k, *_ in SOFT_COMPETENCIES),
        "career": float(payload["career"]),
    }

    results = []
    for job_id, job in ref["jobs"].items():
        hard = None if proficiency_mode else user_hard_score(owned, job_id, ref)
        user = dict(common, hard_skill=prof["score"] if proficiency_mode else hard["score"])
        base = job["base"]
        unavailable = [AXIS_LABELS[a] for a in AXES if user[a] is None or base[a] is None]
        if unavailable:
            results.append({"job_id": job_id, "job_name": job["job_name"], "match": None,
                            "unavailable": unavailable})
            continue
        distance = math.sqrt(sum(
            AXIS_WEIGHTS[a] * ((user[a] - base[a]) / SCALE_WIDTH[a]) ** 2 for a in AXES))
        match = max(0.0, min(100.0, (1 - distance) * 100))
        results.append({
            "job_id": job_id,
            "job_name": job["job_name"],
            "match": round(match, 1),
            "distance": round(distance, 4),
            "axes": {a: {"label": AXIS_LABELS[a], "user": round(user[a], 2), "base": round(base[a], 2),
                         "gap": round(user[a] - base[a], 2), "scale": SCALE_WIDTH[a]} for a in AXES},
            "hard_detail": ({"mode": "proficiency", "levels": prof["levels"], "low": prof["low"]}
                            if proficiency_mode else {
                "mode": "owned_skills",
                "groups": {g: {**v, "user": round(v["user"], 2), "base": round(v["base"], 2)}
                           for g, v in hard["groups"].items()},
                "missing": [{**m, "gain": round(m["gain"], 3)} for m in hard["missing"]],
            }),
            "soft_detail": {key: {"label": label, "user": soft[key], "base": job["soft_detail"].get(key)}
                            for key, label, _, _ in SOFT_COMPETENCIES},
        })

    ranked = sorted([r for r in results if r["match"] is not None], key=lambda r: -r["match"])
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    if len(ranked) >= 2:
        for a, b in zip(ranked, ranked[1:]):
            a["near_tie_with_next"] = (a["match"] - b["match"]) <= 2.0

    return {
        "algorithm_version": ALGORITHM_VERSION if proficiency_mode else ALGORITHM_VERSION_OWNED,
        "hard_input": "proficiency" if proficiency_mode else "owned_skills",
        "results": ranked + [r for r in results if r["match"] is None],
        "top": [r["job_id"] for r in ranked[:top_k]],
        "owned_skill_count": len(owned),
        "scored_skill_count": len(owned & {n for job in ref["weights"].values()
                                            for items in job.values() for n, _, _ in items}),
        "warnings": list(ref["warnings"]),
    }


if __name__ == "__main__":
    # 간단 실행 예: python services/recommendation_service.py
    sample = {
        "subdimensions": {"I": 4, "R": 3, "C": 3, "MATH": 4, "LOGIC": 4, "APPLICATION": 3,
                          "GROWTH": 5, "ACHIEVEMENT": 4, "STABILITY": 3},
        "hard_levels": {"Python": 4, "SQL": 3, "Java": 1, "JavaScript": 2, "PyTorch": 3, "데이터 분석": 3},
        "soft": {"problem_solving": 4, "systematic": 3, "collaboration": 3, "creativity": 2},
        "career": 0,
    }
    out = recommend(sample)
    for r in out["results"]:
        print(r.get("rank"), r["job_name"], r["match"])
