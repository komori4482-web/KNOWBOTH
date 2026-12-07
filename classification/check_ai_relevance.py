import re
import json
import pandas as pd

from pathlib import Path
from datetime import datetime
from collections import Counter


# ==========================================
# 1. 경로 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DUPLICATE_DIR = (
    ROOT_DIR / "data" / "processed" / "duplicates"
)

OUTPUT_DIR = (
    ROOT_DIR / "data" / "processed" / "ai_relevance"
)


# ==========================================
# 2. AI 직군별 관련 키워드
# ==========================================

JOB_KEYWORDS = {

    "JOB-01": [

        "머신러닝",
        "기계학습",
        "machine learning",
        "scikit-learn",
        "sklearn",
        "xgboost",
        "lightgbm",
        "예측 모델"

    ],

    "JOB-02": [

        "딥러닝",
        "deep learning",
        "pytorch",
        "tensorflow",
        "keras",
        "cnn",
        "rnn",
        "컴퓨터 비전",
        "computer vision",
        "이미지 인식",
        "자연어 처리",
        "nlp"

    ],

    "JOB-03": [

        "데이터 사이언티스트",
        "data scientist",
        "통계 분석",
        "가설 검증",
        "a/b 테스트",
        "a/b test",
        "통계 모델링",
        "예측 분석"

    ],

    "JOB-04": [

        "데이터 엔지니어",
        "data engineer",
        "데이터 파이프라인",
        "data pipeline",
        "spark",
        "airflow",
        "kafka",
        "etl",
        "elt",
        "데이터 웨어하우스"

    ],

    "JOB-05": [

        "llm",
        "rag",
        "langchain",
        "생성형 ai",
        "generative ai",
        "vector db",
        "벡터 데이터베이스",
        "프롬프트",
        "hugging face",
        "transformer"

    ]

}


# ==========================================
# 3. 보조 키워드 사전
# ==========================================

GENERAL_AI_KEYWORDS = [

    "ai",
    "인공지능",
    "artificial intelligence",
    "데이터 분석",
    "모델 개발",
    "모델 학습",
    "모델 평가",
    "모델 추론"

]


COMMON_TECH_KEYWORDS = [

    "python",
    "sql",
    "pandas",
    "numpy",
    "docker",
    "api",
    "cloud",
    "데이터 처리"

]


NON_AI_KEYWORDS = [

    "홀 서빙",
    "매장 청소",
    "음식 주문",
    "주방 보조",
    "물류 배송",
    "단순 생산",
    "웹 백엔드",
    "웹 프론트엔드",
    "spring boot",
    "웹 서버 개발"

]


NON_TECH_ROLE_KEYWORDS = [

    "기술 영업",
    "영업직",
    "고객 상담",
    "계약 관리",
    "솔루션 영업",
    "마케팅 담당",
    "인사 담당",
    "회계 담당"

]


# ==========================================
# 4. 텍스트 및 키워드 검사
# ==========================================

def normalize_text(value):

    if value is None:
        return ""

    return re.sub(
        r"\s+",
        " ",
        str(value).lower()
    ).strip()


def find_keywords(text, keywords):

    matched = []

    for keyword in keywords:

        keyword = keyword.lower()

        # 영문 키워드는 단어 경계 검사
        # 예: AI가 mail에 포함되는 오류 방지

        if keyword.isascii():

            pattern = (
                r"(?<![a-z0-9])"
                + re.escape(keyword)
                + r"(?![a-z0-9])"
            )

            found = re.search(
                pattern,
                text
            ) is not None

        else:

            found = keyword in text

        if found:

            matched.append(keyword)

    return matched


# ==========================================
# 5. AI 관련성 판단
# ==========================================

def check_ai_relevance(title, raw_text):

    title = normalize_text(title)

    raw_text = normalize_text(raw_text)

    if title == "[제목 미등록]":

        title = ""

    text = f"{title} {raw_text}".strip()

    job_matches = {}

    for job_id, keywords in JOB_KEYWORDS.items():

        matches = find_keywords(
            text,
            keywords
        )

        if matches:

            job_matches[job_id] = matches

    strong_keywords = sorted({

        keyword

        for matches in job_matches.values()

        for keyword in matches

    })

    general_keywords = find_keywords(
        text,
        GENERAL_AI_KEYWORDS
    )

    common_keywords = find_keywords(
        text,
        COMMON_TECH_KEYWORDS
    )

    non_ai_keywords = find_keywords(
        text,
        NON_AI_KEYWORDS
    )

    non_tech_keywords = find_keywords(
        text,
        NON_TECH_ROLE_KEYWORDS
    )

    # --------------------------------------
    # 판단 규칙
    # --------------------------------------

    if not raw_text:

        status = "review_required"

        reason = "공고 본문 누락"

    elif non_tech_keywords:

        if strong_keywords or general_keywords:

            status = "uncertain"

            reason = "AI 관련 비개발 업무 가능성"

        else:

            status = "non_ai_candidate"

            reason = "비개발 직무 근거 확인"

    elif len(strong_keywords) >= 2:

        status = "ai_related"

        reason = "AI 직군 관련 핵심 키워드 2개 이상"

    elif strong_keywords or general_keywords:

        status = "uncertain"

        reason = "AI 관련 근거 추가 검증 필요"

    elif non_ai_keywords:

        status = "non_ai_candidate"

        reason = "비AI 직무 근거 확인"

    else:

        status = "uncertain"

        reason = "직무 관련성 판단 근거 부족"

    return {

        "ai_relevance_status": status,

        "ai_relevance_reason": reason,

        "matched_job_keywords": json.dumps(
            job_matches,
            ensure_ascii=False
        ),

        "strong_keywords": json.dumps(
            strong_keywords,
            ensure_ascii=False
        ),

        "general_ai_keywords": json.dumps(
            general_keywords,
            ensure_ascii=False
        ),

        "common_tech_keywords": json.dumps(
            common_keywords,
            ensure_ascii=False
        ),

        "non_ai_keywords": json.dumps(
            non_ai_keywords,
            ensure_ascii=False
        ),

        "non_tech_keywords": json.dumps(
            non_tech_keywords,
            ensure_ascii=False
        ),

        "relevance_rule_version": "0.1.0"

    }


# ==========================================
# 6. 최근 중복 검사 결과 불러오기
# ==========================================

def load_candidates():

    summaries = list(
        DUPLICATE_DIR.rglob(
            "duplicate_summary.json"
        )
    )

    if not summaries:

        raise FileNotFoundError(
            "중복 검사 결과가 없습니다."
        )

    latest = max(
        summaries,
        key=lambda p: p.stat().st_mtime
    )

    summary = json.loads(
        latest.read_text(encoding="utf-8")
    )

    files = [

        latest.parent / "new_posting.csv",

        latest.parent / "changed_posting.csv"

    ]

    datasets = []

    for file_path in files:

        if not file_path.exists():

            raise FileNotFoundError(file_path)

        df = pd.read_csv(

            file_path,

            dtype=str,

            keep_default_na=False,

            encoding="utf-8-sig"

        )

        datasets.append(df)

    result = pd.concat(
        datasets,
        ignore_index=True
    )

    return result, summary["run_id"]


# ==========================================
# 7. 테스트 예상 결과 확인
# ==========================================

def get_expected_relevance(row):

    try:

        original = json.loads(
            row["original_data_json"]
        )

        return original.get(
            "expected_relevance",
            ""
        )

    except (ValueError, KeyError, TypeError):

        return ""


# ==========================================
# 8. 전체 관련성 검사
# ==========================================

def main():

    print("=" * 60)
    print("KnowBoth V2 AI 관련성 검사")
    print("=" * 60)

    df, duplicate_run_id = load_candidates()

    print(f"검사 대상: {len(df):,}행")

    if df.empty:

        print("신규 및 변경 공고가 없습니다.")

        return

    results = []

    for _, row in df.iterrows():

        result = check_ai_relevance(

            row["title"],

            row["raw_text"]

        )

        results.append(result)

    result_df = pd.concat(

        [

            df.reset_index(drop=True),

            pd.DataFrame(results)

        ],

        axis=1

    )

    result_df["expected_relevance"] = (

        result_df.apply(
            get_expected_relevance,
            axis=1
        )

    )

    # --------------------------------------
    # 결과 저장
    # --------------------------------------

    run_id = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output_dir = OUTPUT_DIR / run_id

    output_dir.mkdir(
        parents=True,
        exist_ok=False
    )

    result_df.to_csv(

        output_dir / "ai_relevance_results.csv",

        index=False,

        encoding="utf-8-sig"

    )

    status_names = {

        "ai_related": "AI 관련 공고",

        "uncertain": "추가 검토 대상",

        "non_ai_candidate": "비AI 제외 후보",

        "review_required": "판단 불가"

    }

    counts = Counter(
        result_df["ai_relevance_status"]
    )

    print("\n[AI 관련성 검사 결과]")

    for status, name in status_names.items():

        subset = result_df[

            result_df["ai_relevance_status"]
            == status

        ]

        subset.to_csv(

            output_dir / f"{status}.csv",

            index=False,

            encoding="utf-8-sig"

        )

        print(f"{name}: {len(subset):,}행")

    # --------------------------------------
    # 개별 결과 확인
    # --------------------------------------

    print("\n[개별 공고 검사 결과]")

    print(

        result_df[

            [

                "source_job_id",

                "title",

                "ai_relevance_status"

            ]

        ].to_string(index=False)

    )

    # --------------------------------------
    # 가상 테스트 결과 확인
    # --------------------------------------

    test_df = result_df[

        result_df["expected_relevance"] != ""

    ].copy()

    test_correct = 0

    if not test_df.empty:

        test_df["test_correct"] = (

            test_df["expected_relevance"]

            == test_df["ai_relevance_status"]

        )

        test_correct = int(
            test_df["test_correct"].sum()
        )

        test_df.to_csv(

            output_dir / "test_evaluation.csv",

            index=False,

            encoding="utf-8-sig"

        )

        print("\n[가상 테스트 검증]")

        print(f"테스트 대상: {len(test_df)}건")

        print(f"예상 결과 일치: {test_correct}건")

    summary = {

        "run_id": run_id,

        "duplicate_run_id": duplicate_run_id,

        "total_rows": len(result_df),

        "status_counts": dict(counts),

        "test_count": len(test_df),

        "test_correct": test_correct,

        "rule_version": "0.1.0",

        "database_modified": False,

        "rows_deleted": 0

    }

    with open(

        output_dir / "ai_relevance_summary.json",

        "w",

        encoding="utf-8"

    ) as f:

        json.dump(

            summary,

            f,

            ensure_ascii=False,

            indent=4

        )

    print(f"\n결과 저장 경로: {output_dir}")

    print("기존 DB 변경 없음")

    print("비AI 후보 실제 삭제 없음")

    print("AI 관련성 검사 완료")


if __name__ == "__main__":

    main()