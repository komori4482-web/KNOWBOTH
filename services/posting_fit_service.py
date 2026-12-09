"""
KnowBoth 신규 채용공고 → 직무 판단 + 직무 기준 대비 차이
=======================================================

새 채용공고(제목 + 본문)를 넣으면
  1) 어떤 직무인지 판단하고 (팀 직무 분류 모델 그대로 사용)
  2) 그 직무의 기준 점수 6개(흥미·적성·가치관·소프트스킬·하드스킬·경력)와
     사용자 점수의 차이를 돌려준다.   차이 = 사용자 − 직무 기준  (+ 높음 / − 부족)

쓰는 기존 모듈 (새로 만들지 않음)
  - classification/check_ai_relevance.py  : AI 직무 관련성 규칙 검사
  - classification/predict_job.py         : TF-IDF + 로지스틱 회귀 직무 분류 모델
                                            (models/tuned_20261204_161818_409579, 정확도 0.873)
  - services/recommendation_service.py    : 직무 기준 점수(job_profiles) · 사용자 6개 영역 점수

직무 기준 점수 = DB 공고 분석값을 직군별로 집계한 job_profiles 파일 값
  (흥미·적성·가치관은 아직 팀 평정 잠정값)

text_input_service.analyze_text_input() 과 같은 순서(관련성 검사 → 직군 분류)지만,
DB 파일(database/knowboth_v2.db) 없이도 돌도록 중복 공고 검사는 하지 않고 DB 에 저장하지 않는다.
분류 모델을 쓰려면 scikit-learn, joblib, pandas 가 필요하다.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services import recommendation_service as rs  # noqa: E402

FIT_VERSION = "posting_fit_v1"
MAX_TITLE = 500
MAX_TEXT = 20_000
AXIS_ORDER = ["interest", "aptitude", "work_values", "soft_skill", "hard_skill", "career"]

RELEVANCE_NAMES = {
    "ai_related": "AI 직무 관련 공고",
    "uncertain": "AI 직무 관련성 확인 필요",
    "non_ai_candidate": "AI 직무가 아닐 수 있음",
    "review_required": "검토 필요",
}

# 기술 사전 매칭에서 뺄 이름: 너무 짧거나 일반 단어와 겹쳐 잘못 잡히기 쉬운 것
SKILL_STOP = {"R", "C", "Go", "Cloud", "Testing", "Storage", "Deployment", "Monitoring",
              "Networking", "Simulation", "Mathematics", "Statistics", "APIs"}


# ============================================================
# 1. 기존 분류 모듈 불러오기 (없으면 이유를 알려 줌)
# ============================================================

def _classifier():
    if not (ROOT / "classification" / "predict_job.py").is_file():
        raise RuntimeError(
            "classification 폴더가 없어요. 원래 KnowBoth 저장소의 classification 폴더와 models 폴더를 "
            f"프로젝트 폴더({ROOT})에 복사해 주세요.")
    try:
        from classification.check_ai_relevance import check_ai_relevance
        from classification.predict_job import predict_job, MODEL_VERSION, MODEL_PATH
    except ImportError as e:          # scikit-learn · joblib · pandas 미설치
        raise RuntimeError(
            f"직무 분류에 필요한 패키지({e.name or e})가 없어요. "
            "uv add \"scikit-learn==1.9.1\" joblib pandas 후 다시 실행해 주세요.") from e
    if not MODEL_PATH.is_file():
        raise RuntimeError(
            f"직무 분류 모델 파일이 없어요: {MODEL_PATH.relative_to(ROOT)}. "
            "원래 KnowBoth 저장소의 models 폴더를 프로젝트 폴더에 복사해 주세요.")
    return check_ai_relevance, predict_job, MODEL_VERSION


# ============================================================
# 2. 판단 근거: 공고에서 찾은 기술 · 요구 경력 (참고용)
# ============================================================

@lru_cache(maxsize=1)
def _skill_patterns() -> list[tuple[str, re.Pattern]]:
    """DB 기술 사전(정규화 기술명 + 원래 표기)으로 본문에서 기술을 찾는 정규식."""
    names: dict[str, set[str]] = defaultdict(set)
    for r in rs._read_csv(rs.ANALYSIS_DIR / "posting_skills_normalized.csv"):
        if r.get("skill_scope") in ("soft_skill", "review_required"):
            continue
        names[r["skill_name"]].add(r["skill_name"])
        for alt in (r.get("original_skill_name") or "").split("|"):
            if alt.strip():
                names[r["skill_name"]].add(alt.strip())
    out = []
    for name, alts in names.items():
        alts = sorted({a for a in alts if len(a) >= 2 and a not in SKILL_STOP}, key=len, reverse=True)
        if name in SKILL_STOP or not alts:
            continue
        body = "|".join(re.escape(a) for a in alts)
        # 앞뒤가 영문·숫자로 이어지면 다른 단어의 일부 (예: JavaScript 안의 Java) 이므로 제외
        out.append((name, re.compile(r"(?<![A-Za-z0-9])(?:" + body + r")(?![A-Za-z0-9+#])", re.I)))
    return out


def find_skills(text: str) -> list[str]:
    return sorted({name for name, pat in _skill_patterns() if pat.search(text or "")})


def extract_career(text: str) -> dict | None:
    """공고에서 요구 경력을 0~5점으로 뽑는다. 직무 기준 비교와 별개로 참고용으로만 보여 준다."""
    t = text or ""
    years = [int(a) for a, _ in re.findall(r"(\d{1,2})\s*[~\-–]\s*(\d{1,2})\s*년", t)]
    years += [int(a) for a in re.findall(r"(\d{1,2})\s*년\s*(?:이상|차)", t)]
    years += [int(a) for a in re.findall(r"(\d{1,2})\+?\s*(?:years?|yrs?)", t, flags=re.I)]
    if years:
        y = min(years)
        score = 0 if y <= 0 else 1 if y < 1 else 2 if y < 2 else 3 if y < 3 else 4 if y < 5 else 5
        return {"min_years": y, "score": score, "text": f"최소 {y}년"}
    if re.search(r"신입|경력\s*무관|new\s*grad|entry[- ]level", t, flags=re.I):
        return {"min_years": 0, "score": 0, "text": "신입 가능"}
    return None


def _json_list(value):
    try:
        v = json.loads(value) if isinstance(value, str) else value
        return v if isinstance(v, list) else []
    except (TypeError, ValueError):
        return []


# ============================================================
# 3. 공고 분석 + 직무 기준 비교
# ============================================================

def analyze_posting_fit(payload: dict) -> dict:
    """
    payload = {
      "title":   "공고 제목",                 # 선택 (있으면 판단이 정확해짐)
      "text":    "공고 본문",                 # 필수 (직무 분류 모델은 제목만으로 판단하지 않음)
      "job_id":  "JOB-03",                   # 선택: 판단 결과 대신 이 직무로 비교 (후보 직무 바꿔 보기)
      "profile": {...}                       # 선택: 추천 계산과 같은 설문 입력 → 6개 영역 차이 계산
    }
    """
    title = str(payload.get("title") or "").strip()[:MAX_TITLE]
    text = str(payload.get("text") or "").strip()[:MAX_TEXT]
    if not text:
        raise ValueError("채용공고 본문을 입력해 주세요. (직무 분류는 제목만으로 하지 않아요)")

    check_ai_relevance, predict_job, model_version = _classifier()
    relevance = check_ai_relevance(title, text)
    pred = predict_job(title, text)

    ref = rs.load_reference()
    candidates = [{"job_id": c["job_id"], "job_name": ref["jobs"][c["job_id"]]["job_name"],
                   "probability": round(c["probability"], 3)} for c in pred["probabilities"]]
    predicted_id = pred["predicted_job_id"]
    compare_id = payload.get("job_id") or predicted_id
    if compare_id not in ref["jobs"]:
        raise ValueError("알 수 없는 직무예요: " + str(compare_id))
    job = ref["jobs"][compare_id]
    status = relevance.get("ai_relevance_status")

    notes = []
    if status != "ai_related":
        notes.append(RELEVANCE_NAMES.get(status, status) + " · " + str(relevance.get("ai_relevance_reason", "")))
    if pred["classification_status"] != "auto_candidate":
        notes.append(f"분류 확률 {pred['confidence']:.0%} · {pred['classification_status_name']} 단계라 직무를 확인해 주세요.")

    out = {
        "fit_version": FIT_VERSION,
        "classification": {
            "predicted_job_id": predicted_id,
            "predicted_job_name": ref["jobs"][predicted_id]["job_name"],
            "confidence": round(pred["confidence"], 3),
            "confidence_margin": round(pred["confidence_margin"], 3),
            "status": pred["classification_status"],
            "status_name": pred["classification_status_name"],
            "candidates": candidates,
            "model_version": model_version,
            "ai_relevance": status,
            "ai_relevance_name": RELEVANCE_NAMES.get(status, status),
            "ai_relevance_reason": relevance.get("ai_relevance_reason"),
            "matched_keywords": _json_list(relevance.get("strong_keywords")),
            "review_required": status != "ai_related" or pred["classification_status"] != "auto_candidate",
        },
        "compared_job": {"job_id": compare_id, "job_name": job["job_name"],
                         "chosen_by_user": compare_id != predicted_id},
        "evidence": {
            "skills": find_skills(title + "\n" + text),
            "career": extract_career(title + "\n" + text),
        },
        "baseline": {a: {"label": rs.AXIS_LABELS[a],
                         "base": None if job["base"][a] is None else round(job["base"][a], 2),
                         "scale": rs.SCALE_WIDTH[a]} for a in AXIS_ORDER},
        "comparison": None,
        "notes": notes,
        "warnings": list(ref["warnings"]),
    }

    profile = payload.get("profile")
    if profile:
        rec = rs.recommend(profile, top_k=5)        # 설문 입력이 비면 ValueError
        r = next((x for x in rec["results"] if x["job_id"] == compare_id), None)
        if r and r.get("axes"):
            axes = {a: {"label": r["axes"][a]["label"], "user": r["axes"][a]["user"],
                        "base": r["axes"][a]["base"], "diff": r["axes"][a]["gap"],
                        "scale": r["axes"][a]["scale"]} for a in AXIS_ORDER}
            out["comparison"] = {
                "axes": axes,
                "deficits": [{"axis": a, "label": v["label"], "diff": v["diff"]}
                             for a, v in sorted(axes.items(), key=lambda kv: kv[1]["diff"]) if v["diff"] < 0],
                "strengths": [{"axis": a, "label": v["label"], "diff": v["diff"]}
                              for a, v in sorted(axes.items(), key=lambda kv: -kv[1]["diff"]) if v["diff"] > 0],
                "match": r["match"],
                "rank": r["rank"],
                "hard_detail": r.get("hard_detail"),
            }
            car = out["evidence"]["career"]
            if car is not None:
                out["comparison"]["posting_career"] = {"score": car["score"],
                                                      "diff": round(axes["career"]["user"] - car["score"], 2)}
    return out


if __name__ == "__main__":
    sample = {
        "title": "생성형 AI 엔지니어 (3~5년차)",
        "text": "LLM 기반 서비스 개발, RAG 검색 시스템 구축, 프롬프트 엔지니어링, Vector DB 활용. "
                "Python, LangChain, FastAPI, AWS 경험 우대",
        "profile": {
            "subdimensions": {"I": 4, "R": 3, "C": 3, "MATH": 4, "LOGIC": 4, "APPLICATION": 3,
                              "GROWTH": 5, "ACHIEVEMENT": 4, "STABILITY": 3},
            "hard_levels": {"Python": 4, "SQL": 3, "PyTorch": 2},
            "soft": {"problem_solving": 4, "systematic": 3, "collaboration": 3, "creativity": 2},
            "career": 0,
        },
    }
    res = analyze_posting_fit(sample)
    c = res["classification"]
    print("판단 직무:", c["predicted_job_name"], f"{c['confidence']:.0%}", c["status_name"], "/", c["ai_relevance_name"])
    print("공고 기술:", res["evidence"]["skills"], "· 경력:", res["evidence"]["career"])
    for a, v in res["comparison"]["axes"].items():
        print(f"  {v['label']:6s} 나 {v['user']:.2f} · 기준 {v['base']:.2f} → {v['diff']:+.2f}")
