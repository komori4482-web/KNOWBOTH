import sys
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from extraction import keyword_extractor
from extraction import posting_extractor
from extraction import result_validator

from services.analysis_repository import (
    connect_db,
    get_posting,
    build_analysis_context,
    find_existing_analysis,
    save_analysis
)


# ============================================================
# 1. 분석 버전 설정
# ============================================================

def get_versions():

    return {
        "model_version": None,
        "llm_model": posting_extractor.MODEL_NAME,
        "prompt_version": posting_extractor.PROMPT_VERSION,
        "extractor_version": posting_extractor.EXTRACTOR_VERSION,
        "validator_version": result_validator.VALIDATOR_VERSION
    }


# ============================================================
# 2. 기존 공고 통합 분석
# ============================================================

def analyze_existing_posting(posting_id, *, save=False):

    versions = get_versions()

    conn = connect_db()

    try:

        posting = get_posting(conn, posting_id)

        if posting["source"] == "pipeline_test":
            raise ValueError("테스트 공고 분석 금지")

        context = build_analysis_context(
            conn,
            posting_id,
            versions
        )

    finally:
        conn.close()

    # 기존 분석 결과 확인
    existing = find_existing_analysis(
        posting_id,
        versions
    )

    if existing is not None:

        return {
            "posting_id": posting_id,
            "title": posting["title"],
            "reused": True,
            "api_called": False,
            "database_saved": False,
            "analysis_id": existing["analysis_id"],
            "result": existing["result"]
        }

    # DB 사전 변경사항 반영
    keyword_extractor.load_skill_dictionary.cache_clear()
    keyword_extractor.load_keyword_dictionary.cache_clear()

    # Gemini 및 규칙 기반 분석
    extracted = posting_extractor.analyze_posting(
        posting["raw_text"]
    )

    # 분석 결과 통합 및 검증
    validated = result_validator.validate_result(
        extracted
    )

    validated.update({
        "posting_id": posting_id,
        "content_hash": context["content_hash"],
        "analysis_key": context["analysis_key"],
        "test_data": False,
        "token_usage": extracted.get("token_usage"),
        "is_confirmed": False
    })

    # 실제 저장은 명시적으로 허용한 경우만 수행
    saved = None

    if save:

        saved = save_analysis(
            posting_id,
            validated,
            versions,
            test_data=False
        )

    return {
        "posting_id": posting_id,
        "title": posting["title"],
        "reused": False,
        "api_called": True,
        "database_saved": (
            saved["saved"] if saved else False
        ),
        "analysis_id": (
            saved["analysis_id"] if saved else None
        ),
        "result": validated
    }


# ============================================================
# 3. 테스트용 실제 공고 조회
# ============================================================

def select_sample_posting():

    conn = connect_db()

    try:

        row = conn.execute("""
            SELECT
                posting_id,
                title,
                job_id,
                LENGTH(raw_text) AS text_length
            FROM job_postings
            WHERE raw_text IS NOT NULL
              AND LENGTH(TRIM(raw_text)) BETWEEN 300 AND 2000
              AND source IN ('saramin', 'wanted')
              AND job_id = 'JOB-01'
              AND title != '[제목 미등록]'
            ORDER BY posting_id
            LIMIT 1
        """).fetchone()

        if row is None:
            raise ValueError("조건에 맞는 공고가 없습니다.")

        return dict(row)

    finally:
        conn.close()


# ============================================================
# 4. 통합 테스트
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 실제 공고 통합 분석")
    print("=" * 60)

    sample = select_sample_posting()

    print("\n[분석 대상]")
    print("공고 ID:", sample["posting_id"])
    print("제목:", sample["title"])
    print("기존 직군:", sample["job_id"])
    print("원문 길이:", sample["text_length"])

    answer = input(
        "\n이 공고 원문을 Gemini API로 분석할까요? (y/n): "
    ).strip().lower()

    if answer != "y":
        print("분석 취소")
        return

    result = analyze_existing_posting(
        sample["posting_id"],
        save=False
    )

    validated = result["result"]

    print("\n[기술 분석 결과]")

    for skill in validated["skills"]:

        print(
            f"- {skill['skill_name']} | "
            f"{skill['requirement_type']} | "
            f"{skill['validation_status']}"
        )

    print("\n[직무행동 및 공통 역량]")

    for task in validated["job_tasks"]:

        print("\n업무:", task["task_sentence"])
        print("행동:", task["action_verb"])
        print("대상:", task["target_object"])
        print("근거:", task["evidence"])

        for competency in task["competencies"]:

            print(
                "  역량:",
                competency["competency_name"]
            )

    print("\n[분석 요약]")

    for key, value in validated["summary"].items():
        print(f"{key}: {value}")

    print("\n[검토 사유]")

    for reason in validated["review_reasons"]:
        print("-", reason)

    print("\n[토큰 사용량]")
    print(validated.get("token_usage"))

    print("\n[처리 결과]")
    print("기존 결과 재사용:", result["reused"])
    print("API 호출:", result["api_called"])
    print("DB 저장:", result["database_saved"])

    print("\n" + "=" * 60)
    print("실제 공고 통합 분석 완료")
    print("기존 DB 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()