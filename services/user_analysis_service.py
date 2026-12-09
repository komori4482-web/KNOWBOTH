import sys
import json
from pathlib import Path
from datetime import datetime


# ============================================================
# 1. 프로젝트 경로 및 기존 모듈 연결
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT_DIR))

from services.text_input_service import (
    analyze_text_input,
    TEST_POSTINGS
)

from extraction.posting_extractor import analyze_posting
from extraction.result_validator import validate_result


SERVICE_VERSION = "0.1.0"


# ============================================================
# 2. 사용자 채용공고 종합 분석
# ============================================================

def analyze_user_posting(
    raw_text,
    title=None,
    *,
    allow_api=False
):

    # 기존 텍스트 입력 분석 기능 재사용
    result = analyze_text_input(
        raw_text,
        title
    )

    # 사용자 분석 전용 정보 추가
    result.update({
        "analysis_type": "user_posting",
        "service_version": SERVICE_VERSION,

        "detail_analysis": None,
        "skills": [],
        "hard_skills": [],
        "soft_skills": [],
        "job_tasks": [],
        "competencies": [],
        "new_skill_candidates": [],

        "review_reasons": [],
        "warnings": [],

        "api_allowed": allow_api,
        "api_called": False,
        "token_usage": None,

        "error_type": None,
        "retry_available": False,

        "database_saved": False,
        "market_statistics_included": False,
        "is_confirmed": False
    })

    relevance_status = result["ai_relevance"].get(
        "ai_relevance_status"
    )

    classification = result["classification"]

    # --------------------------------------------------------
    # 3. 직군 분류 결과 확인
    # --------------------------------------------------------

    if classification:

        classification_status = classification.get(
            "classification_status"
        )

        if classification_status != "auto_candidate":

            result["warnings"].append(
                "직군 분류의 불확실성이 높습니다. "
                "예측 결과는 참고용으로 확인해 주세요."
            )

    # --------------------------------------------------------
    # 4. 비AI 공고 처리
    # --------------------------------------------------------

    if relevance_status == "non_ai_candidate":

        result["analysis_status"] = "non_ai_candidate"

        result["warnings"].append(
            "현재 지원하는 5개 AI 직군과의 "
            "관련성이 낮은 공고입니다."
        )

        return finish_result(result)

    # --------------------------------------------------------
    # 5. AI 관련성 판단 보류 처리
    # --------------------------------------------------------

    if relevance_status == "uncertain":

        result["warnings"].append(
            "AI 관련성이 명확하지 않아 "
            "직군을 확정할 수 없습니다."
        )

    # 상세 분석 대상이 아닌 경우 종료

    if not result["llm_required"]:

        return finish_result(result)

    # --------------------------------------------------------
    # 6. API 호출 허용 여부 확인
    # --------------------------------------------------------

    if not allow_api:

        result["analysis_status"] = "llm_waiting"

        result["warnings"].append(
            "상세 분석을 위해 Gemini API 호출이 필요합니다."
        )

        return finish_result(result)

    # --------------------------------------------------------
    # 7. Gemini 상세 분석 및 결과 검증
    # --------------------------------------------------------

    try:

        result["api_called"] = True

        # 원문 기준으로 근거 문장을 검증할 수 있도록
        # 정제된 본문이 아닌 입력 원문을 전달한다.

        extracted = analyze_posting(
            result["raw_text"]
        )

        validated = validate_result(
            extracted
        )

        result["detail_analysis"] = validated

        result["llm_completed"] = True

        result["token_usage"] = extracted.get(
            "token_usage"
        )

        # ----------------------------------------------------
        # 8. 기술 정보 정리
        # ----------------------------------------------------

        skills = validated.get("skills", [])

        result["skills"] = skills

        result["hard_skills"] = [
            skill
            for skill in skills
            if skill.get("skill_type") in (
                "hard",
                "hard_skill",
                "하드스킬",
                "HARD_SKILL",
                "HARD"
            )
        ]

        result["soft_skills"] = [
            skill
            for skill in skills
            if skill.get("skill_type") in (
                "soft",
                "soft_skill",
                "소프트스킬",
                "SOFT_SKILL",
                "SOFT"
            )
        ]

        result["new_skill_candidates"] = validated.get(
            "new_skill_candidates",
            []
        )

        # ----------------------------------------------------
        # 9. 직무행동 정보 정리
        # ----------------------------------------------------

        tasks = validated.get(
            "job_tasks",
            []
        )

        result["job_tasks"] = tasks

        # ----------------------------------------------------
        # 10. 공통 역량 연결 정보 정리
        # ----------------------------------------------------

        competency_map = {}

        for task in tasks:

            for competency in task.get(
                "competencies",
                []
            ):

                competency_id = competency.get(
                    "competency_id"
                )

                if competency_id is None:
                    continue

                if competency_id not in competency_map:

                    competency_map[competency_id] = {
                        "competency_id": competency_id,

                        "competency_name": competency.get(
                            "competency_name"
                        ),

                        "task_count": 0,
                        "evidence": [],

                        # 산정 기준 확정 전까지 점수 미부여
                        "connection_strength": None
                    }

                item = competency_map[competency_id]

                item["task_count"] += 1

                evidence = competency.get("evidence")

                if evidence and evidence not in item["evidence"]:

                    item["evidence"].append(evidence)

        result["competencies"] = list(
            competency_map.values()
        )

        # ----------------------------------------------------
        # 11. 검토 사유 및 분석 상태
        # ----------------------------------------------------

        result["review_reasons"] = validated.get(
            "review_reasons",
            []
        )

        validation_status = validated.get(
            "validation_status"
        )

        if (
            validation_status == "review_required"
            or relevance_status == "uncertain"
            or classification is None
            or classification.get(
                "classification_status"
            ) != "auto_candidate"
        ):

            result["analysis_status"] = (
                "completed_with_warnings"
            )

            result["warnings"].append(
                "일부 분석 결과는 추가 확인이 필요합니다."
            )

        else:

            result["analysis_status"] = "completed"

    # --------------------------------------------------------
    # 12. API 및 상세 분석 오류 처리
    # --------------------------------------------------------

    except Exception as error:

        # 기존 머신러닝 분석 결과는 유지한다.
        # API 키 등이 오류 메시지에 포함될 가능성을
        # 고려하여 상세 오류 내용은 반환하지 않는다.

        result["llm_completed"] = False

        result["analysis_status"] = "detail_analysis_failed"

        result["error_type"] = type(error).__name__

        result["retry_available"] = True

        result["warnings"].append(
            "상세 분석에 실패했습니다. "
            "기존 직군 분석 결과는 유지됩니다."
        )

    return finish_result(result)


# ============================================================
# 13. 최종 반환 데이터 구성
# ============================================================

def finish_result(result):

    result["summary"] = {

        "skill_count": len(result["skills"]),

        "hard_skill_count": len(
            result["hard_skills"]
        ),

        "soft_skill_count": len(
            result["soft_skills"]
        ),

        "new_skill_count": len(
            result["new_skill_candidates"]
        ),

        "task_count": len(
            result["job_tasks"]
        ),

        "competency_count": len(
            result["competencies"]
        ),

        "warning_count": len(
            result["warnings"]
        )
    }

    result["completed_at"] = (
        datetime.now().isoformat()
    )

    return result


# ============================================================
# 14. 분석 결과 출력
# ============================================================

def print_result(result):

    print("\n" + "=" * 60)
    print("사용자 채용공고 종합 분석 결과")
    print("=" * 60)

    print("분석 상태:", result["analysis_status"])

    print(
        "AI 관련성:",
        result["ai_relevance"]["ai_relevance_status"]
    )

    classification = result["classification"]

    if classification:

        print(
            "예측 직군:",
            classification["predicted_job_name"]
        )

        print(
            "예측 확률:",
            f'{classification["confidence"]:.2%}'
        )

        print(
            "분류 상태:",
            classification["classification_status"]
        )

    else:

        print("예측 직군: 미분류")

    print("\n[상세 분석]")

    print("API 호출 시도:", result["api_called"])
    print("LLM 분석 완료:", result["llm_completed"])
    print("사용 토큰:", result["token_usage"])

    print("\n[분석 요약]")

    for key, value in result["summary"].items():

        print(f"{key}: {value}")

    print("\n[추출 기술]")

    for skill in result["skills"]:

        print(
            "-",
            skill.get("skill_name"),
            "|",
            skill.get("skill_type"),
            "|",
            skill.get("validation_status")
        )

    print("\n[직무행동]")

    for task in result["job_tasks"]:

        print("-", task.get("task_sentence"))

    print("\n[공통 역량]")

    for competency in result["competencies"]:

        print(
            "-",
            competency["competency_id"],
            competency["competency_name"],
            "| 연결 업무 수:",
            competency["task_count"]
        )

    print("\n[주의사항]")

    for warning in result["warnings"]:

        print("-", warning)

    print("\n[검토 사유]")

    for reason in result["review_reasons"]:

        print("-", reason)

    print("\n[데이터 저장 상태]")

    print("DB 저장:", result["database_saved"])

    print(
        "채용시장 통계 반영:",
        result["market_statistics_included"]
    )

    print("재시도 가능:", result["retry_available"])

    if result["error_type"]:

        print("오류 유형:", result["error_type"])


# ============================================================
# 15. API 없는 기본 테스트
# ============================================================

def run_basic_tests():

    for index, posting in enumerate(
        TEST_POSTINGS,
        1
    ):

        print("\n" + "#" * 60)

        print(
            f"테스트 {index}: {posting['name']}"
        )

        result = analyze_user_posting(
            posting["text"],
            allow_api=False
        )

        assert result["api_called"] is False

        assert result["database_saved"] is False

        assert result["market_statistics_included"] is False

        print_result(result)

    print("\n[빈 입력 검사]")

    try:

        analyze_user_posting("   ")

    except ValueError as error:

        print("정상 차단:", error)

    else:

        raise AssertionError("빈 입력 차단 실패")

    print("\n기본 테스트 완료")
    print("Gemini API 호출 없음")
    print("DB 저장 없음")


# ============================================================
# 16. Gemini 상세 분석 테스트
# ============================================================

def run_gemini_test():

    posting = TEST_POSTINGS[1]

    print("\n테스트 공고:", posting["name"])

    choice = input(
        "Gemini API를 1회 호출하시겠습니까? (y/n): "
    ).strip().lower()

    if choice != "y":

        print("API 호출을 취소했습니다.")

        return

    result = analyze_user_posting(
        posting["text"],
        allow_api=True
    )

    print_result(result)

    print("\n[전체 반환 데이터]")

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        )
    )

    if result["llm_completed"]:

        print("\nGemini 상세 분석 연결 성공")

    else:

        print("\nGemini 상세 분석 미완료")


# ============================================================
# 17. 사용자 직접 입력 테스트
# ============================================================

def run_manual_input():

    print("\n채용공고 전체 내용을 붙여넣어 주세요.")

    print("입력이 끝나면 마지막 줄에 END를 입력하세요.")

    lines = []

    while True:

        line = input()

        if line.strip() == "END":
            break

        lines.append(line)

    raw_text = "\n".join(lines)

    if not raw_text.strip():

        print("채용공고 내용을 입력해 주세요.")

        return

    choice = input(
        "\nGemini 상세 분석을 허용하시겠습니까? (y/n): "
    ).strip().lower()

    result = analyze_user_posting(
        raw_text,
        allow_api=(choice == "y")
    )

    print_result(result)


# ============================================================
# 18. 메인 실행
# ============================================================

if __name__ == "__main__":

    print("=" * 60)
    print("KnowBoth V2 사용자 채용공고 종합 분석 서비스")
    print("=" * 60)

    print("1. 기본 테스트 (API 호출 없음)")
    print("2. Gemini 상세 분석 테스트")
    print("3. 채용공고 직접 입력")

    choice = input(
        "\n실행할 번호: "
    ).strip()

    if choice == "1":

        run_basic_tests()

    elif choice == "2":

        run_gemini_test()

    elif choice == "3":

        run_manual_input()

    else:

        print("잘못된 입력입니다.")