from statistics import mean

# ============================================================
# KnowBoth V2
# 흥미 / 적성 / 가치관 기준 점수 산출
#
# 산정 근거:
# 1. DB에 저장된 직군별 주요 업무
# 2. 직군별 직무행동 분석 결과
# 3. 직군별 공통역량 분석 결과
# 4. 기존 설문 45문항
# 5. 조직문화 관련 데이터
#
# 주의:
# 현재 점수는 자체 평정 초안이며 실측값이 아님
# 팀원 검증 전까지 PENDING 상태 유지
# DB 변경 없음
# Gemini API 사용 없음
# ============================================================


# 1. 기존 가중치 유지

AXIS_WEIGHT = 1 / 6
SUB_WEIGHT = 1 / 3

REVIEW_STATUS = "PENDING"


# 2. 평가 영역 및 하위 영역

DIMENSIONS = {
    "INTEREST": {
        "I": "탐구형",
        "R": "현실형",
        "C": "관습형",
    },
    "APTITUDE": {
        "MATH": "수리 및 자료해석",
        "LOGIC": "논리추리",
        "APPLICATION": "창의 및 응용",
    },
    "WORK_VALUES": {
        "GROWTH": "성장",
        "ACHIEVEMENT": "성취 및 보상",
        "STABILITY": "안정 및 협업",
    },
}


# 3. 직군별 잠정 기준 점수 및 산정 근거

PROFILES = {
    "JOB-01": {
        "job_name": "머신러닝 엔지니어",

        "INTEREST": {
            "I": (5, "모델 실험, 가설 검증, 알고리즘 탐구"),
            "R": (5, "모델 구현, 학습 및 서비스 배포"),
            "C": (4, "실험 기록, 데이터 관리, 모델 평가"),
        },

        "APTITUDE": {
            "MATH": (5, "통계, 확률, 모델 성능 지표 해석"),
            "LOGIC": (5, "알고리즘 설계 및 오류 원인 분석"),
            "APPLICATION": (4, "기존 알고리즘의 문제별 응용"),
        },

        "WORK_VALUES": {
            "GROWTH": (5, "새로운 모델 및 알고리즘 학습"),
            "ACHIEVEMENT": (4, "모델 성능 개선 및 기술적 성취"),
            "STABILITY": (3, "실험 중심 업무와 운영 업무 병행"),
        },
    },

    "JOB-02": {
        "job_name": "딥러닝 엔지니어",

        "INTEREST": {
            "I": (5, "신경망 구조 탐구 및 기술 연구"),
            "R": (5, "모델 학습, 구현 및 응용 서비스 개발"),
            "C": (4, "학습 데이터 및 실험 환경 관리"),
        },

        "APTITUDE": {
            "MATH": (5, "선형대수, 미분, 최적화 개념 활용"),
            "LOGIC": (5, "모델 구조 설계 및 학습 오류 해결"),
            "APPLICATION": (4, "NLP 및 CV 분야 모델 응용"),
        },

        "WORK_VALUES": {
            "GROWTH": (5, "새로운 모델 구조 및 기술 학습"),
            "ACHIEVEMENT": (4, "모델 정확도 및 성능 개선"),
            "STABILITY": (3, "연구와 반복적인 실험 중심 업무"),
        },
    },

    "JOB-03": {
        "job_name": "데이터 사이언티스트",

        "INTEREST": {
            "I": (5, "데이터 탐색, 가설 설정 및 검증"),
            "R": (3, "분석 및 인사이트 도출 중심 업무"),
            "C": (4, "데이터 정리 및 분석 결과 관리"),
        },

        "APTITUDE": {
            "MATH": (5, "통계 분석, 자료해석, 예측 모델링"),
            "LOGIC": (5, "가설 검증 및 분석 결과 해석"),
            "APPLICATION": (4, "분석 기법을 실제 문제에 적용"),
        },

        "WORK_VALUES": {
            "GROWTH": (4, "새로운 분석 방법과 도메인 학습"),
            "ACHIEVEMENT": (4, "분석 결과 및 인사이트 도출"),
            "STABILITY": (4, "유관 부서 협업 및 분석 결과 공유"),
        },
    },

    "JOB-04": {
        "job_name": "데이터 엔지니어",

        "INTEREST": {
            "I": (4, "데이터 처리 구조 및 장애 원인 탐구"),
            "R": (5, "ETL 및 데이터 파이프라인 구축"),
            "C": (5, "데이터 정합성, 표준화 및 체계적 관리"),
        },

        "APTITUDE": {
            "MATH": (4, "데이터 처리량 및 품질 지표 해석"),
            "LOGIC": (5, "시스템 구조 설계 및 장애 해결"),
            "APPLICATION": (4, "데이터 처리 자동화 및 개선"),
        },

        "WORK_VALUES": {
            "GROWTH": (4, "데이터 처리 및 인프라 기술 학습"),
            "ACHIEVEMENT": (3, "처리 효율 및 시스템 품질 개선"),
            "STABILITY": (5, "안정적 운영 및 체계적인 업무 절차"),
        },
    },

    "JOB-05": {
        "job_name": "LLM 엔지니어",

        "INTEREST": {
            "I": (5, "LLM 구조 및 응답 품질 탐구"),
            "R": (5, "RAG, 에이전트 및 AI 서비스 구현"),
            "C": (3, "평가 및 데이터 관리 업무 병행"),
        },

        "APTITUDE": {
            "MATH": (4, "모델 평가 지표 및 검색 성능 해석"),
            "LOGIC": (5, "RAG 구조 설계 및 문제 해결"),
            "APPLICATION": (5, "프롬프트 및 생성형 AI 서비스 응용"),
        },

        "WORK_VALUES": {
            "GROWTH": (5, "빠르게 변화하는 LLM 기술 학습"),
            "ACHIEVEMENT": (4, "새로운 서비스 구현 및 성능 개선"),
            "STABILITY": (3, "기술 변화 및 실험 중심 업무"),
        },
    },
}


# 4. 데이터 검증

def validate_profiles():

    errors = []
    total_scores = 0

    expected_jobs = {
        "JOB-01",
        "JOB-02",
        "JOB-03",
        "JOB-04",
        "JOB-05",
    }

    if set(PROFILES) != expected_jobs:
        errors.append("직군 ID 누락 또는 불일치")

    for job_id, profile in PROFILES.items():

        for dimension, subdimensions in DIMENSIONS.items():

            scores = profile.get(dimension, {})

            if set(scores) != set(subdimensions):
                errors.append(
                    f"{job_id} / {dimension}: 하위 영역 불일치"
                )

            for code, (score, reason) in scores.items():

                total_scores += 1

                if not 1 <= score <= 5:
                    errors.append(
                        f"{job_id} / {code}: 점수 범위 오류"
                    )

                if not reason.strip():
                    errors.append(
                        f"{job_id} / {code}: 산정 근거 누락"
                    )

    if total_scores != 45:
        errors.append(
            f"기준 점수 개수 오류: {total_scores}"
        )

    if errors:
        for error in errors:
            print("[ERROR]", error)

        raise ValueError("기준 점수 검증 실패")

    print("직군 개수:", len(PROFILES))
    print("하위 영역 기준 점수:", total_scores)
    print("점수 범위: 정상")
    print("산정 근거 누락: 없음")
    print("구조 검증: 통과")


# 5. 영역별 기준 점수 계산

def calculate_dimension_score(profile, dimension):

    scores = [
        profile[dimension][code][0]
        for code in DIMENSIONS[dimension]
    ]

    return mean(scores)


# 6. 직군별 산정 근거 출력

def print_evidence():

    for job_id, profile in PROFILES.items():

        print("\n" + "=" * 70)
        print(job_id, profile["job_name"])
        print("=" * 70)

        for dimension, subdimensions in DIMENSIONS.items():

            print(f"\n[{dimension}]")

            for code, name in subdimensions.items():

                score, reason = profile[dimension][code]

                print(f"{name}: {score}점")
                print(f"  산정 근거: {reason}")

            result = calculate_dimension_score(
                profile,
                dimension
            )

            print(f"영역 기준 점수: {result:.6f}")


# 7. 최종 기준 점수 출력

def print_summary():

    print("\n" + "=" * 70)
    print("직군별 흥미 / 적성 / 가치관 기준 점수")
    print("=" * 70)

    for job_id, profile in PROFILES.items():

        interest = calculate_dimension_score(
            profile, "INTEREST"
        )

        aptitude = calculate_dimension_score(
            profile, "APTITUDE"
        )

        work_values = calculate_dimension_score(
            profile, "WORK_VALUES"
        )

        print({
            "job_id": job_id,
            "job_name": profile["job_name"],
            "interest_score": round(interest, 6),
            "aptitude_score": round(aptitude, 6),
            "work_values_score": round(work_values, 6),
            "review_status": REVIEW_STATUS,
        })


# 8. 실행

if __name__ == "__main__":

    print("=" * 70)
    print("KnowBoth V2 기준 점수 산출")
    print("=" * 70)

    print("\n[가중치]")
    print("전체 6축 가중치:", AXIS_WEIGHT)
    print("하위 영역 가중치:", SUB_WEIGHT)

    print("\n[기준 점수 검증]")
    validate_profiles()

    print_evidence()
    print_summary()

    print("\n" + "=" * 70)
    print("기준 점수 산출 완료")
    print("평정 상태: PENDING")
    print("DB 변경 없음")
    print("기존 3축 점수 변경 없음")
    print("Gemini API 사용 없음")
    print("=" * 70)