"""신규 채용공고 → 직무 판단 + 직무 기준 차이 테스트

실행: python -m unittest discover -s tests -v
분류 모델(scikit-learn · joblib · pandas)이 없으면 건너뛴다.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services import posting_fit_service as pf  # noqa: E402
from services import recommendation_service as rs  # noqa: E402

try:
    pf._classifier()
    HAS_MODEL = True
except RuntimeError:
    HAS_MODEL = False

PROFILE = {
    "subdimensions": {"I": 4, "R": 3, "C": 3, "MATH": 4, "LOGIC": 4, "APPLICATION": 3,
                      "GROWTH": 5, "ACHIEVEMENT": 4, "STABILITY": 3},
    "hard_levels": {"Python": 4, "SQL": 3, "PyTorch": 2},
    "soft": {"problem_solving": 4, "systematic": 3, "collaboration": 3, "creativity": 2},
    "career": 0,
}
LLM_POSTING = {
    "title": "생성형 AI 엔지니어 (3~5년차)",
    "text": "LLM 기반 서비스 개발, RAG 검색 시스템 구축, 프롬프트 엔지니어링, Vector DB 활용. Python, LangChain 경험",
}


class EvidenceTest(unittest.TestCase):
    def test_find_skills_does_not_match_inside_other_words(self):
        found = pf.find_skills("JavaScript, React 경험자")
        self.assertIn("JavaScript", found)
        self.assertNotIn("Java", found)

    def test_extract_career(self):
        self.assertEqual(pf.extract_career("경력 3~5년차")["score"], 4)
        self.assertEqual(pf.extract_career("관련 경력 2년 이상")["score"], 3)
        self.assertEqual(pf.extract_career("신입 가능")["score"], 0)
        self.assertIsNone(pf.extract_career("Python 개발"))


@unittest.skipUnless(HAS_MODEL, "직무 분류 모델 패키지 없음")
class PostingFitTest(unittest.TestCase):
    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            pf.analyze_posting_fit({"title": "ML 엔지니어", "text": "  "})

    def test_llm_posting_is_classified_and_diff_is_user_minus_base(self):
        out = pf.analyze_posting_fit({**LLM_POSTING, "profile": PROFILE})
        self.assertEqual(out["classification"]["predicted_job_id"], "JOB-05")
        base = rs.load_reference()["jobs"]["JOB-05"]["base"]
        axes = out["comparison"]["axes"]
        self.assertEqual(list(axes), pf.AXIS_ORDER)
        for a, v in axes.items():
            self.assertAlmostEqual(v["base"], round(base[a], 2), places=2)
            self.assertAlmostEqual(v["diff"], round(v["user"] - v["base"], 2), delta=0.011)
        self.assertTrue(all(d["diff"] < 0 for d in out["comparison"]["deficits"]))

    def test_user_can_compare_with_another_job(self):
        out = pf.analyze_posting_fit({**LLM_POSTING, "job_id": "JOB-04", "profile": PROFILE})
        self.assertEqual(out["compared_job"]["job_id"], "JOB-04")
        self.assertTrue(out["compared_job"]["chosen_by_user"])
        self.assertEqual(out["classification"]["predicted_job_id"], "JOB-05")

    def test_without_profile_returns_baseline_only(self):
        out = pf.analyze_posting_fit(LLM_POSTING)
        self.assertIsNone(out["comparison"])
        self.assertEqual(set(out["baseline"]), set(pf.AXIS_ORDER))


if __name__ == "__main__":
    unittest.main()
