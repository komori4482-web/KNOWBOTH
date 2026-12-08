# KnowBoth V2 추천 서비스 및 DB 연동 명세서

- 작성일: 2026.12.08
- 담당: 팀원 A — DB 구축 및 데이터 분석
- 알고리즘 버전: v1.2
- 문서 버전: v1.0
- 현재 상태: DB 연동 및 잠정 통합 테스트 완료

## 1. 문서 목적

본 문서는 사용자 설문 결과와 직무 추천 서비스를 연결하고, 추천 결과 및 비교 그래프를 웹 화면에 출력하기 위한 연동 기준을 정의한다.

직무 기준 점수는 SQLite DB에서 직접 조회하며, 향후 데이터 분석 및 기준 점수 갱신 시 웹 화면의 추천 계산 코드를 별도로 수정하지 않는 것을 목표로 한다.

## 2. 주요 파일 및 역할

| 파일 | 역할 |
|---|---|
| database/knowboth_v2.db | 통합 데이터베이스 |
| services/recommendation_service.py | 직무 추천 및 그래프 데이터 생성 |
| apply_remaining_scores.py | 흥미·적성·가치관 기준 점수 반영 |
| calculate_remaining_scores.py | 흥미·적성·가치관 산정 근거 분석 |
| test_recommendation_service.py | 추천 서비스 통합 테스트 |

## 3. 지원 직군

| 직군 ID | 직군명 |
|---|---|
| JOB-01 | 머신러닝 엔지니어 |
| JOB-02 | 딥러닝 엔지니어 |
| JOB-03 | 데이터 사이언티스트 |
| JOB-04 | 데이터 엔지니어 |
| JOB-05 | LLM 엔지니어 |

직군 식별자는 TEXT 자료형을 유지한다.

## 4. 데이터베이스 연동 구조

### 4.1 candidate_job_recommendation_profiles

직군별 6축 기준 점수를 저장한다.

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| job_name | 직군명 |
| interest_score | 흥미 |
| aptitude_score | 적성 |
| work_values_score | 직업가치관 |
| hard_skill_score | 전체 하드스킬 기준 점수 |
| soft_skill_score | 소프트스킬 |
| career_score | 경력 |
| recommendation_ready | 최종 추천 준비 여부 |

현재 5개 직군의 30개 축 점수가 저장되어 있다.

실제 추천 계산 시 하드스킬 점수는 사용자와 전체 직군이 공통으로 사용할 수 있는 기술 그룹을 기준으로 다시 계산한다.

### 4.2 candidate_job_skill_group_profiles

직군별 하드스킬 그룹 기준 점수를 저장한다.

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| job_name | 직군명 |
| group | 기술 그룹 식별자 |
| group_score | 그룹 기준 점수 |
| eligible_skill_count | 산정에 사용된 기술 수 |
| total_skill_count | 전체 기술 수 |
| importance_sum | 기술 중요도 합계 |
| available | 사용 가능 여부 |
| review_status | 검토 상태 |
| import_version | 데이터 버전 |
| imported_at | 반영 시점 |

총 45개 데이터가 저장되어 있으며, 5개 직군과 9개 기술 그룹으로 구성된다.

### 4.3 subjective_score_evidence

흥미·적성·직업가치관의 하위 점수 및 산정 근거를 관리한다.

- 공고 기반 잠정 환산값: 25개
- 수동 평정 초안: 20개
- 전체 하위 점수: 45개
- 전체 영역 점수: 15개
- 현재 검토 상태: PENDING

팀원 독립 평정 및 최종 검토 이후 기준 점수를 확정한다.

## 5. 추천 서비스 호출 방법

Python에서 다음과 같이 추천 서비스를 호출한다.

```python
from services.recommendation_service import recommend_jobs

result = recommend_jobs(
    user_profile,
    draft_mode=True
)
```

현재 개발 및 웹 연동 단계에서는 draft_mode=True를 사용한다.

최종 승인 이후에는 draft_mode=False를 사용한다.

미승인 데이터로 운영 모드 추천을 실행하면 예외가 발생하도록 구성되어 있다.

## 6. 사용자 입력 데이터 형식

추천 서비스는 다음과 같은 딕셔너리 형식의 데이터를 입력받는다.

```python
user_profile = {
    "interest": 4.6,
    "aptitude": 4.4,
    "work_values": 4.2,
    "soft_skill": 3.8,
    "career": 1.0,
    "skill_groups": {
        "sql_db": [3, 4],
        "data_pipeline_stream": [2, 2],
        "cloud_platform": [2],
        "dl_framework": [3],
        "llm_rag_agent": [2],
        "container_orchestration": [2],
        "ml_data_lib": [4, 4, 3],
        "web_serving": [3],
        "cv_nlp": [2]
    }
}
```

위 점수는 연동 확인을 위한 예시 데이터이다.

### 6.1 입력값 규칙

- 모든 점수는 1~5점 범위를 사용한다.
- 하드스킬 그룹은 개별 기술 점수 목록 또는 그룹 점수를 입력할 수 있다.
- 기술 그룹 내 여러 점수가 입력되면 산술평균을 사용한다.
- 명시적인 기술 경험 없음은 1점으로 입력한다.
- 미응답은 1점으로 자동 대체하지 않는다.
- 공통 사용 가능 기술 그룹은 최소 3개 이상이어야 한다.
- 필수 영역 점수가 결측이면 추천을 실행하지 않는다.

### 6.2 하드스킬 그룹

| 그룹 ID | 설명 |
|---|---|
| sql_db | SQL 및 데이터베이스 |
| data_pipeline_stream | 데이터 파이프라인 및 스트리밍 |
| cloud_platform | 클라우드 플랫폼 |
| dl_framework | 딥러닝 프레임워크 |
| llm_rag_agent | LLM·RAG·Agent |
| container_orchestration | 컨테이너 및 오케스트레이션 |
| ml_data_lib | 머신러닝 및 데이터 분석 라이브러리 |
| web_serving | 웹 서비스 및 모델 서빙 |
| cv_nlp | 컴퓨터 비전 및 자연어 처리 |

## 7. 추천 알고리즘

### 7.1 비교 영역

흥미, 적성, 직업가치관, 하드스킬, 소프트스킬, 경력의 6개 영역을 비교한다.

각 영역의 가중치는 1/6로 동일하게 적용한다.

### 7.2 Match 점수

가중 유클리드 거리를 사용한다.

```python
distance = sum(
    (1 / 6) * (u - j) ** 2
    for u, j in zip(user_vector, job_vector)
) ** 0.5

match_score = (1 - distance / 4) * 100
```

Match 점수를 내림차순으로 정렬하여 TOP 3 직군을 선정한다.

### 7.3 Pattern 점수

사용자 벡터와 직군 벡터를 각각 평균 중심화한 후 코사인 유사도를 계산한다.

중심화 코사인 유사도를 0~100점 범위로 환산한다.

Pattern 점수는 보조 지표이며 추천 순위 산정에는 사용하지 않는다.

균일한 벡터 등으로 계산이 불가능한 경우 None을 반환한다.

## 8. 추천 결과 반환 구조

| 반환 키 | 설명 |
|---|---|
| algorithm_version | 알고리즘 버전 |
| algorithm | 추천 계산 방식 |
| draft_mode | 잠정 추천 여부 |
| weights | 영역별 가중치 |
| common_skill_groups | 공통 기술 그룹 목록 |
| common_group_count | 공통 기술 그룹 수 |
| user_vector | 사용자 6축 점수 |
| top3 | 상위 3개 추천 직군 |
| all_results | 전체 5개 직군 결과 |
| notice | 추천 상태 안내 |

### 8.1 TOP 3 출력 예시

```python
for item in result["top3"]:
    print(item["rank"])
    print(item["job_name"])
    print(item["match_score"])
```

### 8.2 직군별 상세 결과

| 반환 키 | 설명 |
|---|---|
| job_id | 직군 ID |
| job_name | 직군명 |
| rank | 추천 순위 |
| match_score | Match 점수 |
| distance | 가중 유클리드 거리 |
| normalized_distance | 정규화 거리 |
| centered_cosine | 중심화 코사인 유사도 |
| pattern_score | 패턴 유사도 |
| radar | 레이더 차트 데이터 |
| gaps | 영역별 점수 차이 |
| hard_skill_groups | 기술 그룹별 비교 데이터 |

## 9. 레이더 차트 연동

```python
top_job = result["top3"][0]

radar = top_job["radar"]

labels = radar["labels"]
user_scores = radar["user"]
job_scores = radar["job"]
```

레이더 차트는 반환된 데이터의 순서를 그대로 사용한다.

| 순서 | 영역 |
|---|---|
| 1 | 흥미 |
| 2 | 적성 |
| 3 | 직업가치관 |
| 4 | 하드스킬 |
| 5 | 소프트스킬 |
| 6 | 경력 |

사용자와 직군의 점수 범위는 모두 1~5점이다.

전체 직군 비교 시 동일한 사용자 벡터를 사용한다.

## 10. 역량 격차 연동

```python
gaps = top_job["gaps"]

for axis, gap in gaps.items():
    print(axis, gap)
```

격차 계산 기준은 사용자 점수에서 직군 기준 점수를 차감하는 방식이다.

- 양수: 사용자 점수가 기준보다 높음
- 0: 기준과 동일
- 음수: 사용자 점수가 기준보다 낮음

기술 그룹별 비교는 hard_skill_groups 데이터를 사용한다.

```python
for group, scores in (
    top_job["hard_skill_groups"].items()
):
    print(
        group,
        scores["user"],
        scores["job"]
    )
```

## 11. 예외 처리

웹 화면에서는 추천 서비스 호출 시 발생하는 예외를 처리한다.

```python
try:
    result = recommend_jobs(
        user_profile,
        draft_mode=True
    )

except (ValueError, RuntimeError) as error:
    print(str(error))
```

주요 차단 조건은 다음과 같다.

- 필수 영역 점수 미입력
- 점수 범위 초과
- 공통 기술 그룹 3개 미만
- 최종 미승인 상태에서 운영 추천 실행
- 기술 그룹 데이터 구성 및 버전 불일치

## 12. 통합 테스트 결과

2026년 12월 8일 기준 가상 사용자 8개 유형 테스트를 완료하였다.

| 사용자 유형 | 1위 직군 | Match |
|---|---|---:|
| ML 중심 | ML | 94.0790 |
| DL 중심 | DL | 98.0879 |
| DS 중심 | DS | 95.0401 |
| DE 중심 | DE | 96.6056 |
| LLM 중심 | LLM | 93.8958 |
| 입문자 | DL | 71.4882 |
| 고숙련자 | DS | 55.0951 |
| 균일 응답자 | DS | 73.3889 |

검증 결과:

- DB 직접 조회 정상
- 전체