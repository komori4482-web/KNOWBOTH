import re
import json
import joblib

from pathlib import Path
from functools import lru_cache
from datetime import datetime


# ==========================================
# 1. 프로젝트 경로 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

MODEL_VERSION = "tuned_20261204_161818_409579"

MODEL_DIR = (
    ROOT_DIR / "models" / MODEL_VERSION
)

MODEL_PATH = (
    MODEL_DIR / "job_classifier.joblib"
)

METRICS_PATH = (
    MODEL_DIR / "model_metrics.json"
)

OUTPUT_DIR = (
    ROOT_DIR / "data" / "processed" / "predictions"
)


# ==========================================
# 2. 직군 정보
# ==========================================

JOB_NAMES = {
    "JOB-01": "ML 엔지니어",
    "JOB-02": "딥러닝 엔지니어",
    "JOB-03": "데이터 사이언티스트",
    "JOB-04": "데이터 엔지니어",
    "JOB-05": "LLM 엔지니어"
}


# ==========================================
# 3. 잠정 분류 기준
# ==========================================

# 기존 테스트 데이터 분석 결과를 바탕으로
# 설정한 검증용 기준

AUTO_THRESHOLD = 0.65

SEMI_THRESHOLD = 0.50

THRESHOLD_VERSION = "provisional_v2"

# 독립 검증이 완료되기 전까지
# 자동 확정은 허용하지 않음

DEPLOYMENT_APPROVED = False


# ==========================================
# 4. 모델 불러오기
# ==========================================

@lru_cache(maxsize=1)
def load_model():

    if not MODEL_PATH.exists():

        raise FileNotFoundError(
            f"모델 파일 없음: {MODEL_PATH}"
        )

    if not METRICS_PATH.exists():

        raise FileNotFoundError(
            f"모델 평가 파일 없음: {METRICS_PATH}"
        )

    with open(
        METRICS_PATH,
        "r",
        encoding="utf-8"
    ) as f:

        metrics = json.load(f)

    if metrics["model_version"] != MODEL_VERSION:

        raise ValueError("모델 버전 불일치")

    model = joblib.load(MODEL_PATH)

    if set(model.classes_) != set(JOB_NAMES):

        raise ValueError("모델 직군 정보 불일치")

    return model, metrics


# ==========================================
# 5. 텍스트 정리
# ==========================================

def normalize_text(text):

    if text is None:

        return ""

    if not isinstance(text, str):

        raise TypeError(
            "텍스트는 문자열이어야 합니다."
        )

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def prepare_text(title, raw_text):

    title = normalize_text(title)

    raw_text = normalize_text(raw_text)

    # 제목 누락 표시 문구는
    # 모델 분석에 사용하지 않음

    if title == "[제목 미등록]":

        title = ""

    # 제목만으로 분류하지 않음

    if not raw_text:

        raise ValueError(
            "채용공고 본문이 비어 있습니다."
        )

    combined_text = (
        title + " " + raw_text
    ).strip()

    return combined_text


# ==========================================
# 6. 분류 상태 결정
# ==========================================

def get_classification_status(confidence):

    if confidence >= AUTO_THRESHOLD:

        return "auto_candidate"

    elif confidence >= SEMI_THRESHOLD:

        return "semi_auto"

    else:

        return "manual_review"


# ==========================================
# 7. 분류 상태 한글 변환
# ==========================================

def get_status_name(status):

    status_names = {

        "auto_candidate": "자동 분류 후보",

        "semi_auto": "반자동 분류",

        "manual_review": "수동 검토"

    }

    return status_names.get(
        status,
        "알 수 없음"
    )


# ==========================================
# 8. 신규 채용공고 예측
# ==========================================

def predict_job(title, raw_text):

    # 모델 불러오기

    model, metrics = load_model()

    # 기존 학습 방식과 동일하게 처리

    text = prepare_text(
        title,
        raw_text
    )

    # 대표 직군 예측

    predicted_job_id = str(
        model.predict([text])[0]
    )

    # 전체 직군별 예측 확률

    probabilities = model.predict_proba(
        [text]
    )[0]

    probability_results = []

    for job_id, probability in zip(
        model.classes_,
        probabilities
    ):

        job_id = str(job_id)

        probability_results.append({

            "job_id": job_id,

            "job_name": JOB_NAMES[job_id],

            "probability": float(
                probability
            )

        })

    # 확률이 높은 직군부터 정렬

    probability_results.sort(

        key=lambda x: x["probability"],

        reverse=True

    )

    # 가장 높은 예측 확률

    confidence = probability_results[0][
        "probability"
    ]

    # 두 번째로 높은 예측 확률

    second_confidence = probability_results[1][
        "probability"
    ]

    # 1순위와 2순위 확률 차이

    confidence_margin = (
        confidence - second_confidence
    )

    # 분류 상태 결정

    status = get_classification_status(
        confidence
    )

    # 결과 반환

    result = {

        "title": normalize_text(title),

        "predicted_job_id": predicted_job_id,

        "predicted_job_name": JOB_NAMES[
            predicted_job_id
        ],

        "confidence": confidence,

        "second_job_id": probability_results[1][
            "job_id"
        ],

        "second_job_name": probability_results[1][
            "job_name"
        ],

        "second_confidence": second_confidence,

        "confidence_margin": confidence_margin,

        "classification_status": status,

        "classification_status_name": (
            get_status_name(status)
        ),

        # 현재는 모든 결과를 검증 대상으로 관리

        "review_required": True,

        "confirmed_job_id": None,

        "is_confirmed": False,

        "deployment_approved": (
            DEPLOYMENT_APPROVED
        ),

        # 비AI 여부는 아직 판단하지 않음

        "ai_relevance_verified": False,

        "probabilities": probability_results,

        "model_version": MODEL_VERSION,

        "threshold_version": THRESHOLD_VERSION,

        "thresholds": {

            "auto": AUTO_THRESHOLD,

            "semi_auto": SEMI_THRESHOLD

        },

        "predicted_at": datetime.now().isoformat()

    }

    return result


# ==========================================
# 9. 예측 결과 출력
# ==========================================

def print_prediction(result):

    print("\n" + "=" * 60)
    print("채용공고 직군 예측 결과")
    print("=" * 60)

    print(
        f"공고 제목: "
        f"{result['title'] or '[제목 미등록]'}"
    )

    print(
        f"예측 직군: "
        f"{result['predicted_job_name']}"
    )

    print(
        f"직군 ID: "
        f"{result['predicted_job_id']}"
    )

    print(
        f"예측 확률: "
        f"{result['confidence']:.2%}"
    )

    print(
        f"2순위 직군: "
        f"{result['second_job_name']}"
    )

    print(
        f"2순위 확률: "
        f"{result['second_confidence']:.2%}"
    )

    print(
        f"1·2순위 확률 차이: "
        f"{result['confidence_margin'] * 100:.2f}%p"
    )

    print(
        f"분류 상태: "
        f"{result['classification_status_name']}"
    )

    print("\n[전체 직군별 예측 확률]")

    for item in result["probabilities"]:

        print(

            f"{item['job_name']}: "

            f"{item['probability']:.2%}"

        )

    print("\n[검증 상태]")

    print("최종 직군 확정: 미실시")

    print("비AI 여부 검증: 미실시")

    print("DB 자동 저장: 미실시")

    print(
        f"모델 버전: "
        f"{result['model_version']}"
    )


# ==========================================
# 10. 예측 결과 JSON 저장
# ==========================================

def save_prediction(result):

    OUTPUT_DIR.mkdir(

        parents=True,

        exist_ok=True

    )

    timestamp = datetime.now().strftime(

        "%Y%m%d_%H%M%S_%f"

    )

    output_path = (

        OUTPUT_DIR

        / f"prediction_{timestamp}.json"

    )

    with open(

        output_path,

        "w",

        encoding="utf-8"

    ) as f:

        json.dump(

            result,

            f,

            ensure_ascii=False,

            indent=4,

            allow_nan=False

        )

    return output_path


# ==========================================
# 11. 기능 테스트용 채용공고
# ==========================================

TEST_POSTINGS = [

    {

        "title": "머신러닝 엔지니어 채용",

        "raw_text": """
        머신러닝 기반 예측 모델을 개발합니다.
        Scikit-learn과 XGBoost를 활용하여
        모델을 학습하고 성능을 최적화합니다.
        데이터 전처리 및 모델 평가 업무를 수행합니다.
        Python과 Pandas 사용 경험이 필요합니다.
        """,

        "expected_job_id": "JOB-01"

    },

    {

        "title": "딥러닝 엔지니어 채용",

        "raw_text": """
        컴퓨터 비전 기반 이미지 인식 모델을 개발합니다.
        PyTorch와 TensorFlow를 활용합니다.
        CNN 기반 객체 탐지 모델을 학습하고
        이미지 분류 및 모델 최적화를 수행합니다.
        """,

        "expected_job_id": "JOB-02"

    },

    {

        "title": "데이터 사이언티스트 채용",

        "raw_text": """
        통계 분석과 가설 검증을 통해
        비즈니스 문제를 해결합니다.
        SQL과 Python을 활용하여 데이터를 분석하고
        A/B 테스트 및 예측 분석을 수행합니다.
        분석 결과를 시각화하고 인사이트를 제공합니다.
        """,

        "expected_job_id": "JOB-03"

    },

    {

        "title": "데이터 엔지니어 채용",

        "raw_text": """
        대용량 데이터 처리 파이프라인을 구축합니다.
        Spark, Kafka, Airflow를 활용하여
        ETL 및 ELT 작업을 수행합니다.
        데이터 웨어하우스와 데이터 수집 시스템을
        설계하고 운영합니다.
        """,

        "expected_job_id": "JOB-04"

    },

    {

        "title": "LLM 엔지니어 채용",

        "raw_text": """
        대규모 언어 모델 기반 AI 서비스를 개발합니다.
        RAG 시스템과 AI 에이전트를 구축합니다.
        LangChain, Hugging Face, Vector DB를 활용하고
        프롬프트 엔지니어링 및 LLM 평가를 수행합니다.
        """,

        "expected_job_id": "JOB-05"

    },

    {

        "title": "AI 엔지니어 채용",

        "raw_text": """
        Python 기반 AI 모델을 개발합니다.
        머신러닝과 딥러닝 기술을 활용하며
        데이터 분석 및 생성형 AI 서비스 개발을
        함께 수행합니다.
        """,

        "expected_job_id": None

    },

    {

        "title": "웹 백엔드 개발자 채용",

        "raw_text": """
        Java와 Spring Boot를 활용하여
        REST API를 개발합니다.
        MySQL 데이터베이스를 관리하고
        웹 서비스의 서버 기능을 구현합니다.
        """,

        "expected_job_id": None

    }

]


# ==========================================
# 12. 기능 테스트 실행
# ==========================================

def run_tests():

    print("=" * 60)
    print("KnowBoth V2 신규 공고 예측 테스트")
    print("=" * 60)

    test_results = []

    for index, posting in enumerate(
        TEST_POSTINGS,
        start=1
    ):

        print(
            f"\n[테스트 {index}/{len(TEST_POSTINGS)}]"
        )

        result = predict_job(

            posting["title"],

            posting["raw_text"]

        )

        expected_job_id = posting[
            "expected_job_id"
        ]

        result["expected_job_id"] = (
            expected_job_id
        )

        result["test_correct"] = (

            result["predicted_job_id"]
            == expected_job_id

            if expected_job_id is not None

            else None

        )

        result["test_data"] = True

        print_prediction(result)

        if expected_job_id is not None:

            print(

                "예상 직군 일치: "

                + (
                    "일치"
                    if result["test_correct"]
                    else "불일치"
                )

            )

        else:

            print(
                "예상 직군: 별도 검증 대상"
            )

        output_path = save_prediction(
            result
        )

        print(
            f"결과 저장: {output_path.name}"
        )

        test_results.append(result)

    # 예상 직군이 지정된 테스트만 집계

    labeled_results = [

        result

        for result in test_results

        if result["expected_job_id"] is not None

    ]

    correct_count = sum(

        result["test_correct"]

        for result in labeled_results

    )

    print("\n" + "=" * 60)
    print("기능 테스트 결과")
    print("=" * 60)

    print(
        f"전체 테스트: {len(test_results)}건"
    )

    print(
        f"예상 직군 지정 테스트: "
        f"{len(labeled_results)}건"
    )

    print(
        f"예상 직군 일치: "
        f"{correct_count}건"
    )

    print(
        f"별도 검증 대상: "
        f"{len(test_results) - len(labeled_results)}건"
    )

    for status in [

        "auto_candidate",

        "semi_auto",

        "manual_review"

    ]:

        count = sum(

            result["classification_status"]
            == status

            for result in test_results

        )

        print(
            f"{get_status_name(status)}: "
            f"{count}건"
        )

    print("\n기존 모델 변경 없음")

    print("기존 데이터베이스 변경 없음")

    print("자동 확정 미실시")

    print("전체 기능 테스트 완료")


# ==========================================
# 13. 직접 입력 기능
# ==========================================

def run_manual_input():

    print("\n" + "=" * 60)
    print("신규 채용공고 직접 입력")
    print("=" * 60)

    title = input(
        "\n채용공고 제목: "
    )

    print(
        "\n채용공고 본문을 입력하세요."
    )

    print(
        "입력이 끝나면 END를 입력하세요."
    )

    lines = []

    while True:

        line = input()

        if line.strip() == "END":

            break

        lines.append(line)

    raw_text = "\n".join(lines)

    try:

        result = predict_job(

            title,

            raw_text

        )

        print_prediction(result)

        output_path = save_prediction(
            result
        )

        print(
            f"\n결과 저장: {output_path}"
        )

    except ValueError as e:

        print(f"\n입력 오류: {e}")


# ==========================================
# 14. 프로그램 실행
# ==========================================

if __name__ == "__main__":

    print("=" * 60)
    print("KnowBoth V2 채용공고 직군 분류")
    print("=" * 60)

    print("1. 기본 기능 테스트")
    print("2. 신규 채용공고 직접 입력")
    print("0. 프로그램 종료")

    choice = input(
        "\n실행할 번호: "
    ).strip()

    if choice == "1":

        run_tests()

    elif choice == "2":

        run_manual_input()

    elif choice == "0":

        print("프로그램 종료")

    else:

        print("잘못된 번호입니다.")