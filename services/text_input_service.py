import sys
import re
import json
import hashlib
import sqlite3
from pathlib import Path
from datetime import datetime


# ============================================================
# 1. 프로젝트 경로 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT_DIR))

DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"


# 기존 분석 모듈 연결

from classification.check_ai_relevance import check_ai_relevance
from classification.predict_job import predict_job


# ============================================================
# 2. 입력값 검증
# ============================================================

def validate_text(raw_text):

    if not isinstance(raw_text, str):
        raise TypeError("채용공고는 문자열로 입력해야 합니다.")

    if not raw_text.strip():
        raise ValueError("채용공고 내용을 입력해 주세요.")

    return True


# ============================================================
# 3. 텍스트 정제
# ============================================================

def clean_posting_text(raw_text):

    text = raw_text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    text = re.sub(r"[ \t]+", " ", text)

    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# ============================================================
# 4. 본문 해시 생성
# ============================================================

def create_content_hash(raw_text):

    return hashlib.sha256(
        raw_text.strip().encode("utf-8")
    ).hexdigest()


# ============================================================
# 5. 기존 DB 동일 본문 검사
# ============================================================

def check_existing_posting(raw_text, content_hash):

    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)

    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    try:

        rows = conn.execute("""
            SELECT
                posting_id,
                title,
                company,
                job_id,
                source
            FROM job_postings
            WHERE content_hash = ?
               OR trim(raw_text) = ?
        """, (
            content_hash,
            raw_text.strip()
        )).fetchall()

        matches = [dict(row) for row in rows]

        return {
            "duplicate_found": bool(matches),
            "matched_count": len(matches),
            "matched_postings": matches
        }

    finally:

        conn.close()


# ============================================================
# 6. AI 관련성 및 직군 분석
# ============================================================

def analyze_text_input(raw_text, title=None):

    # 입력값 검증

    validate_text(raw_text)

    # 원문 보존 및 정제

    clean_text = clean_posting_text(raw_text)

    content_hash = create_content_hash(raw_text)

    title = title.strip() if isinstance(title, str) else ""

    # 기존 DB 동일 공고 검사

    duplicate_result = check_existing_posting(
        raw_text,
        content_hash
    )

    # AI 관련성 검사

    relevance_result = check_ai_relevance(
        title,
        clean_text
    )

    relevance_status = relevance_result.get(
        "ai_relevance_status"
    )

    prediction_result = None

    # AI 관련 공고만 머신러닝 직군 분류

    if relevance_status == "ai_related":

        prediction_result = predict_job(
            title,
            clean_text
        )

        analysis_status = "ml_completed"

        llm_required = True

    elif relevance_status == "uncertain":

        analysis_status = "relevance_review_required"

        llm_required = True

    elif relevance_status == "non_ai_candidate":

        analysis_status = "non_ai_candidate"

        llm_required = False

    else:

        analysis_status = "review_required"

        llm_required = False

    # 최종 결과 반환

    result = {
        "input_type": "text",
        "title": title or None,
        "raw_text": raw_text,
        "clean_text": clean_text,
        "content_hash": content_hash,

        "character_count": len(raw_text),

        "duplicate_check": duplicate_result,

        "ai_relevance": relevance_result,

        "classification": prediction_result,

        "llm_required": llm_required,
        "llm_completed": False,

        "analysis_status": analysis_status,

        "database_saved": False,

        "analyzed_at": datetime.now().isoformat()
    }

    return result


# ============================================================
# 7. 테스트 결과 출력
# ============================================================

def print_result(result):

    print("\n" + "=" * 60)
    print("사용자 채용공고 분석 결과")
    print("=" * 60)

    print(
        "입력 글자 수:",
        result["character_count"]
    )

    print(
        "기존 동일 공고:",
        result["duplicate_check"]["duplicate_found"]
    )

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
            "분류 확률:",
            f'{classification["confidence"]:.2%}'
        )

        print(
            "분류 상태:",
            classification["classification_status"]
        )

    else:

        print("직군 분류: 미실행")

    print("LLM 분석 필요:", result["llm_required"])

    print("LLM 분석 완료:", result["llm_completed"])

    print("분석 상태:", result["analysis_status"])

    print("DB 저장:", result["database_saved"])


# ============================================================
# 8. 테스트 데이터
# ============================================================

TEST_POSTINGS = [

    {
        "name": "머신러닝 엔지니어",

        "text": """
        머신러닝 엔지니어 채용

        주요 업무
        - 머신러닝 모델 개발 및 최적화
        - 모델 성능 평가 및 개선
        - 데이터 전처리 및 특성 추출

        자격 요건
        - Python 활용 가능자
        - Scikit-learn, XGBoost 경험
        - 관련 경력 2년 이상
        """
    },

    {
        "name": "LLM 엔지니어",

        "text": """
        생성형 AI 엔지니어 채용

        주요 업무
        - LLM 기반 서비스 개발
        - RAG 검색 시스템 구축
        - 프롬프트 엔지니어링
        - Vector DB 활용

        자격 요건
        - Python, LangChain 활용 경험
        - 자연어 처리 경험
        """
    },

    {
        "name": "일반 백엔드 개발자",

        "text": """
        백엔드 개발자 채용

        주요 업무
        - Java Spring Boot 서버 개발
        - REST API 개발
        - MySQL 데이터베이스 관리
        - 웹 서비스 유지보수
        """
    },

    {
        "name": "직군 불명확",

        "text": """
        Python 개발자 채용

        주요 업무
        - 데이터 처리
        - SQL 데이터 조회
        - 업무 자동화
        """
    }
]


# ============================================================
# 9. 자동 테스트
# ============================================================

def run_tests():

    for index, posting in enumerate(TEST_POSTINGS, 1):

        print("\n" + "#" * 60)

        print(
            f"테스트 {index}: {posting['name']}"
        )

        result = analyze_text_input(
            posting["text"]
        )

        print_result(result)

    # 빈 입력 검사

    print("\n[빈 입력 검사]")

    try:

        analyze_text_input("   ")

    except ValueError as e:

        print("정상 차단:", e)

    print("\n전체 테스트 실행 완료")
    print("DB 변경 없음")
    print("외부 API 호출 없음")


# ============================================================
# 10. 직접 입력 테스트
# ============================================================

def run_manual_input():

    print("\n채용공고 전체 내용을 붙여넣어 주세요.")

    print("입력이 끝나면 마지막 줄에 END를 입력하세요.\n")

    lines = []

    while True:

        line = input()

        if line.strip() == "END":
            break

        lines.append(line)

    raw_text = "\n".join(lines)

    result = analyze_text_input(raw_text)

    print_result(result)

    print("\n[전체 분석 데이터]")

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        )
    )


# ============================================================
# 11. 메인 실행
# ============================================================

if __name__ == "__main__":

    print("=" * 60)
    print("KnowBoth V2 텍스트 입력 분석 서비스")
    print("=" * 60)

    print("1. 자동 테스트")
    print("2. 채용공고 직접 입력")

    choice = input("\n실행할 번호: ").strip()

    if choice == "1":

        run_tests()

    elif choice == "2":

        run_manual_input()

    else:

        print("잘못된 입력입니다.")