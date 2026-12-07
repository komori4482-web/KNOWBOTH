import sqlite3
import re
import json
from pathlib import Path
from functools import lru_cache


# ============================================================
# 1. 기본 경로 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"

EXTRACTOR_VERSION = "0.1.0"


# ============================================================
# 2. 추가 동의어 사전
# 기존 DB의 기술 ID와 연결되는 보완용 사전
# ============================================================

EXTRA_ALIASES = {
    "Python": ["파이썬"],
    "PyTorch": ["파이토치", "Py Torch"],
    "TensorFlow": ["텐서플로", "텐서플로우"],
    "Scikit-learn": ["sklearn", "scikit learn", "사이킷런"],
    "Machine Learning": ["머신러닝", "머신 러닝", "기계학습"],
    "Deep Learning": ["딥러닝", "딥 러닝", "심층학습"],
    "NLP": ["자연어 처리", "자연어처리", "Natural Language Processing"],
    "Computer Vision": ["컴퓨터 비전", "컴퓨터비전"],
    "CNN": ["Convolutional Neural Network", "합성곱 신경망"],
    "RNN": ["Recurrent Neural Network", "순환 신경망"],
    "LLM": ["Large Language Model", "대규모 언어 모델", "거대 언어 모델"],
    "RAG": ["Retrieval Augmented Generation", "검색 증강 생성"],
    "LangChain": ["랭체인", "Lang Chain"],
    "Hugging Face": ["HuggingFace", "허깅페이스"],
    "Vector DB": ["Vector Database", "벡터 DB", "벡터 데이터베이스"],
    "Docker": ["도커"],
    "Kubernetes": ["쿠버네티스", "K8s"],
    "Airflow": ["Apache Airflow", "에어플로우"],
    "Spark": ["Apache Spark", "아파치 스파크"],
    "Kafka": ["Apache Kafka", "카프카"],
    "Pandas": ["판다스"],
    "NumPy": ["넘파이"],
    "Keras": ["케라스"],
    "Fine-tuning": ["Fine tuning", "Finetuning", "파인튜닝"],
    "Transformer": ["트랜스포머"],
    "Prompt Engineering": ["프롬프트 엔지니어링"],
    "Communication": ["의사소통", "커뮤니케이션"],
    "Problem Solving": ["문제 해결", "문제해결", "문제 해결 능력"],
    "Leadership": ["리더십"],
    "Documentation": ["문서화"],
    "Research": ["연구"],
    "Statistics": ["통계학", "통계"],
    "Mathematics": ["수학"],
    "Data Visualization": ["데이터 시각화"],
    "System Design": ["시스템 설계"],
    "Deployment": ["배포"],
    "Monitoring": ["모니터링"],
    "APIs": ["API"],
}


# ============================================================
# 3. DB 읽기 전용 연결
# ============================================================

def connect_db():

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"DB 파일이 없습니다: {DB_PATH}"
        )

    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    return conn


# ============================================================
# 4. 동의어 데이터 변환
# ============================================================

def parse_aliases(value):

    if not value:
        return []

    value = str(value).strip()

    if not value:
        return []

    try:
        parsed = json.loads(value)

        if isinstance(parsed, list):
            return [
                str(item).strip()
                for item in parsed
                if str(item).strip()
            ]

    except (json.JSONDecodeError, TypeError):
        pass

    return [
        item.strip()
        for item in re.split(r"[,;|]", value)
        if item.strip()
    ]


# ============================================================
# 5. 검색 패턴 생성
# ============================================================

def create_pattern(keyword):

    keyword = keyword.strip()

    escaped = re.escape(keyword)

    # 여러 개의 공백도 동일하게 처리
    escaped = escaped.replace(r"\ ", r"\s+")

    # 영문 기술명이 다른 영문 단어 내부에서
    # 잘못 발견되는 문제 방지
    if keyword.isascii():

        pattern = (
            r"(?<![A-Za-z0-9_+#])"
            + escaped
            + r"(?![A-Za-z0-9_+#])"
        )

    else:
        pattern = escaped

    return re.compile(pattern, re.IGNORECASE)


# ============================================================
# 6. 기술 사전 불러오기
# ============================================================

@lru_cache(maxsize=1)
def load_skill_dictionary():

    conn = connect_db()

    try:
        rows = conn.execute("""
            SELECT
                skill_id,
                skill_name,
                skill_category,
                aliases
            FROM skills
            ORDER BY skill_id
        """).fetchall()

    finally:
        conn.close()

    dictionary = []

    for row in rows:

        skill_name = row["skill_name"]

        aliases = [skill_name]

        aliases.extend(
            parse_aliases(row["aliases"])
        )

        aliases.extend(
            EXTRA_ALIASES.get(skill_name, [])
        )

        # 대소문자를 무시하고 동의어 중복 제거
        unique_aliases = {}

        for alias in aliases:

            alias = alias.strip()

            if alias:
                unique_aliases.setdefault(
                    alias.casefold(),
                    alias
                )

        aliases = sorted(
            unique_aliases.values(),
            key=len,
            reverse=True
        )

        skill_type = (
            "soft"
            if row["skill_category"] == "Soft Skills"
            else "hard"
        )

        dictionary.append({
            "skill_id": row["skill_id"],
            "skill_name": skill_name,
            "skill_category": row["skill_category"],
            "skill_type": skill_type,
            "aliases": aliases,
            "patterns": [
                (alias, create_pattern(alias))
                for alias in aliases
            ]
        })

    return dictionary


# ============================================================
# 7. 기존 키워드 사전 불러오기
# ============================================================

@lru_cache(maxsize=1)
def load_keyword_dictionary():

    conn = connect_db()

    try:
        rows = conn.execute("""
            SELECT
                keyword_id,
                keyword_name,
                keyword_category
            FROM keywords
            ORDER BY keyword_id
        """).fetchall()

    finally:
        conn.close()

    return [
        {
            "keyword_id": row["keyword_id"],
            "keyword_name": row["keyword_name"],
            "keyword_category": row["keyword_category"],
            "pattern": create_pattern(row["keyword_name"])
        }
        for row in rows
    ]


# ============================================================
# 8. 원문 근거 추출
# ============================================================

def get_evidence(text, start, end):

    left = start
    right = end

    while left > 0:

        if text[left - 1] in "\n.!?":
            break

        left -= 1

    while right < len(text):

        if text[right] in "\n.!?":
            break

        right += 1

    return text[left:right].strip()


# ============================================================
# 9. 기술 자동 식별
# ============================================================

def extract_skills(text):

    if not isinstance(text, str) or not text.strip():
        raise ValueError("분석할 텍스트가 없습니다.")

    results = []

    for skill in load_skill_dictionary():

        matched_terms = set()
        evidence_list = set()
        matched_positions = set()

        for alias, pattern in skill["patterns"]:

            for match in pattern.finditer(text):

                position = (
                    match.start(),
                    match.end()
                )

                if position in matched_positions:
                    continue

                matched_positions.add(position)

                matched_terms.add(match.group())

                evidence_list.add(
                    get_evidence(
                        text,
                        match.start(),
                        match.end()
                    )
                )

        if not matched_terms:
            continue

        results.append({
            "skill_id": skill["skill_id"],
            "skill_name": skill["skill_name"],
            "skill_category": skill["skill_category"],
            "skill_type": skill["skill_type"],
            "matched_terms": sorted(matched_terms),
            "evidence": sorted(evidence_list),
            "dictionary_matched": True,
            "extraction_method": "dictionary",
            "requirement_type": "unknown",
            "review_required": True
        })

    return results


# ============================================================
# 10. 기존 키워드 자동 식별
# ============================================================

def extract_keywords(text):

    if not isinstance(text, str) or not text.strip():
        raise ValueError("분석할 텍스트가 없습니다.")

    results = []

    for keyword in load_keyword_dictionary():

        matches = list(
            keyword["pattern"].finditer(text)
        )

        if not matches:
            continue

        evidence_list = {
            get_evidence(
                text,
                match.start(),
                match.end()
            )
            for match in matches
        }

        results.append({
            "keyword_id": keyword["keyword_id"],
            "keyword_name": keyword["keyword_name"],
            "keyword_category": keyword["keyword_category"],
            "evidence": sorted(evidence_list),
            "extraction_method": "dictionary",
            "review_required": True
        })

    return results


# ============================================================
# 11. 통합 키워드 분석 함수
# ============================================================

def analyze_keywords(text):

    skills = extract_skills(text)
    keywords = extract_keywords(text)

    hard_skills = [
        skill for skill in skills
        if skill["skill_type"] == "hard"
    ]

    soft_skills = [
        skill for skill in skills
        if skill["skill_type"] == "soft"
    ]

    return {
        "hard_skills": hard_skills,
        "soft_skills": soft_skills,
        "keywords": keywords,
        "summary": {
            "hard_skill_count": len(hard_skills),
            "soft_skill_count": len(soft_skills),
            "keyword_count": len(keywords)
        },
        "extractor_version": EXTRACTOR_VERSION,
        "llm_used": False,
        "database_modified": False
    }


# ============================================================
# 12. 테스트 결과 출력
# ============================================================

def print_result(result):

    print("\n[하드스킬]")

    for skill in result["hard_skills"]:

        print(
            f"- {skill['skill_name']} "
            f"({skill['skill_id']})"
        )

        print(
            f"  발견 표현: {skill['matched_terms']}"
        )

        print(
            f"  원문 근거: {skill['evidence']}"
        )

    print("\n[소프트스킬]")

    for skill in result["soft_skills"]:

        print(
            f"- {skill['skill_name']} "
            f"({skill['skill_id']})"
        )

        print(
            f"  원문 근거: {skill['evidence']}"
        )

    print("\n[기존 키워드]")

    for keyword in result["keywords"]:

        print(
            f"- {keyword['keyword_name']} "
            f"({keyword['keyword_category']})"
        )

    print("\n[분석 요약]")

    for key, value in result["summary"].items():
        print(f"{key}: {value}")


# ============================================================
# 13. 테스트 실행
# ============================================================

def main():

    print("=" * 60)
    print("KnowBoth V2 키워드 자동 식별 테스트")
    print("=" * 60)

    print(
        f"기술 사전: {len(load_skill_dictionary())}개"
    )

    print(
        f"키워드 사전: {len(load_keyword_dictionary())}개"
    )

    test_cases = {
        "ML 엔지니어": """
        Python과 파이썬을 활용한 머신러닝 모델 개발
        sklearn 및 Scikit-learn 기반 모델 학습
        PyTorch, 파이토치, XGBoost 활용
        모델 최적화 및 성능 개선
        문제 해결 능력과 커뮤니케이션 역량
        """,

        "딥러닝 엔지니어": """
        PyTorch와 TensorFlow 기반 딥러닝 모델 설계
        CNN을 활용한 이미지 인식
        자연어 처리 및 Transformer 모델 연구
        CUDA와 OpenCV 활용
        """,

        "데이터 사이언티스트": """
        Python, SQL, Pandas를 활용한 데이터 분석
        통계 분석 및 데이터 시각화
        NumPy 기반 데이터 처리
        논리적 사고 및 의사소통 능력
        """,

        "데이터 엔지니어": """
        Apache Spark와 Airflow 기반 데이터 파이프라인 구축
        Kafka 및 SQL 활용
        Docker와 K8s 기반 시스템 설계
        데이터베이스 관리 및 모니터링
        """,

        "LLM 엔지니어": """
        대규모 언어 모델 기반 AI 서비스 개발
        RAG 및 LangChain 활용
        벡터 데이터베이스 구축
        HuggingFace 모델 파인튜닝
        프롬프트 엔지니어링 및 FastAPI 활용
        """
    }

    for name, text in test_cases.items():

        print("\n" + "=" * 60)
        print(f"테스트 직군: {name}")
        print("=" * 60)

        result = analyze_keywords(text)

        print_result(result)

    print("\n" + "=" * 60)
    print("키워드 식별 테스트 완료")
    print("Gemini API 호출 없음")
    print("기존 DB 변경 없음")
    print("=" * 60)


if __name__ == "__main__":
    main()