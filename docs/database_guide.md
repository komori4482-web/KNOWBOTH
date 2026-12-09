# KnowBoth V2 데이터베이스 사용 설명서

작성일: 2026-12-07  
담당: 팀원 A  
대상: 추천 알고리즘 개발자 및 웹 대시보드 개발자

---

## 1. 데이터베이스 개요

| 항목 | 내용 |
|---|---|
| 프로젝트 | KnowBoth V2 |
| 데이터베이스 | SQLite |
| DB 파일 | database/knowboth_v2.db |
| 스키마 파일 | database/schema.sql |
| 전체 테이블 | 50개 |
| 고유 채용공고 | 2,853건 |
| 공고·직군 연결 | 3,391건 |
| 기술 사전 | 245개 |
| 공통 역량 | 10개 |
| 분석 후보 테이블 | 13개 |
| 분석 후보 데이터 | 79,366행 |
| DB 무결성 | 정상 |
| 외래키 오류 | 0건 |

SQLite를 사용하므로 별도의 데이터베이스 서버 설치 없이 Python에서 연결할 수 있다.

기존 데이터베이스를 사용하면 초기 DB 생성 및 데이터 적재 작업을 다시 실행할 필요가 없다.

---

## 2. 데이터베이스 연결 방법

### 2.1 Python 기본 연결

```python
import sqlite3

conn = sqlite3.connect(
    "database/knowboth_v2.db"
)

conn.execute("PRAGMA foreign_keys = ON")

conn.close()
```

### 2.2 Pandas 데이터 조회

```python
import sqlite3
import pandas as pd

with sqlite3.connect(
    "database/knowboth_v2.db"
) as conn:

    df = pd.read_sql_query(
        "SELECT * FROM jobs",
        conn
    )

print(df)
```

### 2.3 읽기 전용 연결

추천 알고리즘 및 대시보드에서 기준 데이터를 조회할 때는 읽기 전용 연결을 권장한다.

```python
import sqlite3
from pathlib import Path

db_path = Path(
    "database/knowboth_v2.db"
).resolve()

conn = sqlite3.connect(
    db_path.as_uri() + "?mode=ro",
    uri=True
)

conn.close()
```

실행 위치가 프로젝트 루트가 아닌 경우 DB 경로를 실제 위치에 맞게 변경해야 한다.

---

## 3. 직군 및 공통 역량 식별자

### 3.1 AI 직군

| job_id | 직군명 |
|---|---|
| JOB-01 | ML 엔지니어 |
| JOB-02 | 딥러닝 엔지니어 |
| JOB-03 | 데이터 사이언티스트 |
| JOB-04 | 데이터 엔지니어 |
| JOB-05 | LLM 엔지니어 |

팀원 간 데이터 연동은 직군 이름보다 job_id를 기준으로 한다.

### 3.2 공통 역량

| competency_id | 역량명 |
|---:|---|
| 1 | 논리적 사고 |
| 2 | 분석적 사고 |
| 3 | 수학적 사고 |
| 4 | 시스템 사고 |
| 5 | 문제 해결 |
| 6 | 탐구성 |
| 7 | 실험 선호 |
| 8 | 창의성 |
| 9 | 체계성 |
| 10 | 협업 선호 |

팀 알고리즘에서 C05와 같은 표기를 사용하는 경우 DB의 숫자 ID 5와 대응한다.

### 3.3 추천용 기술 그룹

| 그룹 코드 | 분류 |
|---|---|
| sql_db | SQL 및 데이터베이스 |
| data_pipeline_stream | 데이터 파이프라인 및 스트리밍 |
| cloud_platform | 클라우드 플랫폼 |
| dl_framework | 딥러닝 프레임워크 |
| llm_rag_agent | LLM, RAG 및 AI Agent |
| container_orchestration | 컨테이너 및 오케스트레이션 |
| ml_data_lib | 머신러닝 및 데이터 분석 라이브러리 |
| web_serving | 웹 및 모델 서빙 |
| cv_nlp | 컴퓨터 비전 및 자연어 처리 |

그룹 코드는 추천 알고리즘과 설문에서 동일하게 사용해야 한다.

---

## 4. 데이터베이스 전체 관계 구조

데이터의 주요 흐름은 다음과 같다.

```text
jobs
  |
  +-- posting_job_matrix
          |
          +-- job_postings
                 |
                 +-- posting_source_records
                 +-- posting_experience
                 +-- posting_analysis_results
                         |
                         +-- posting_analysis_reviews

job_postings
  |
  +-- candidate_job_tasks
  |       |
  |       +-- candidate_task_competency
  |                    |
  |                    +-- competencies
  |
  +-- candidate_posting_competencies
  |
  +-- candidate_posting_skills
               |
               +-- skills

공고별 분석 후보 데이터
  |
  +-- 직군별 역량 프로필
  +-- 직군별 기술 프로필
  +-- 직군별 기술 그룹 프로필
  +-- 직군별 경력 프로필
  |
  +-- 직군별 추천 기준 프로필
```

위 구조는 주요 데이터의 논리적 관계를 설명한다.

전체 50개 테이블의 정확한 컬럼, 기본키, 외래키 및 제약조건은 schema.sql을 기준으로 한다.

---

## 5. 핵심 원본 및 관리 테이블

| 테이블 | 역할 | 데이터 수 |
|---|---|---:|
| jobs | AI 직군 마스터 | 5 |
| job_postings | 채용공고 원본 및 정제 데이터 | 2,853 |
| skills | 기술 마스터 | 245 |
| competencies | 공통 역량 마스터 | 10 |
| posting_job_matrix | 공고와 직군 연결 | 3,391 |
| posting_source_records | 출처별 원본 레코드 관리 | 3,391 |
| posting_experience | 경력 정보 정규화 | 2,853 |
| posting_analysis_results | 공고별 분석 결과 및 버전 관리 | 2,853 |
| posting_analysis_reviews | 분석 결과 검토 관리 | 2,853 |
| job_keyword_statistics | 기존 직군별 키워드 집계 | 8,750 |

### 5.1 채용공고 출처

| 출처 | 고유 공고 수 |
|---|---:|
| AI Job Market 2025-2026 | 1,151 |
| 사람인 | 730 |
| 원티드 | 972 |
| 합계 | 2,853 |

### 5.2 공고와 직군의 다대다 관계

하나의 채용공고는 여러 직군에 연결될 수 있다.

따라서 직군별 공고 조회 시 job_postings의 대표 job_id만 사용하지 않고 posting_job_matrix를 이용한다.

대표 직군이 비어 있는 복수 직군 공고 432건은 정상 데이터이다.

---

## 6. 분석 후보 테이블

전체 공고 분석 결과는 사람 검토 전 상태이므로 기존 확정용 테이블과 분리하여 저장한다.

### 6.1 공고 단위 분석 테이블

| 테이블 | 데이터 수 | 역할 |
|---|---:|---|
| candidate_postings | 3,391 | 공고·직군·경력 분석 정보 |
| candidate_job_tasks | 11,195 | 공고별 직무행동 |
| candidate_task_competency | 22,065 | 직무행동과 공통 역량 연결 |
| candidate_posting_competencies | 11,151 | 공고·직군별 역량 |
| candidate_posting_skills | 30,909 | 공고·직군별 기술 |

### 6.2 직군 단위 분석 테이블

| 테이블 | 데이터 수 | 역할 |
|---|---:|---|
| candidate_job_competency_profiles | 50 | 직군별 공통 역량 수요 |
| candidate_job_soft_skill_profiles | 5 | 직군별 소프트스킬 점수 |
| candidate_job_skill_profiles | 510 | 직군별 기술 수요 및 중요도 |
| candidate_job_skill_group_profiles | 45 | 직군별 기술 그룹 기준 점수 |
| candidate_job_career_profiles | 5 | 직군별 경력 기준 점수 |
| candidate_job_career_distribution | 30 | 직군별 경력 분포 |
| candidate_job_recommendation_profiles | 5 | 직군별 추천 기준 점수 |
| candidate_job_analysis_coverage | 5 | 직군별 분석 가능 범위 |

전체 13개 후보 테이블의 행 수는 79,366개이다.

### 6.3 사용 시 주의사항

기존 확정용 테이블인 job_tasks, task_competency_matrix, job_competency_profiles, job_skill_matrix에는 이번 후보 분석 결과를 직접 반영하지 않았다.

현재 팀 연동 및 대시보드 제작에는 candidate_ 테이블을 사용한다.

후보 데이터는 사람 검토 및 팀 승인 전 상태이며, 확정된 직무 전문가 평가 결과가 아니다.

---

## 7. 주요 분석 테이블의 컬럼 설명

아래는 팀 연동에 필요한 주요 컬럼이다. 전체 컬럼과 제약조건은 schema.sql 및 PRAGMA table_info 조회 결과를 기준으로 한다.

### 7.1 candidate_postings

| 컬럼 | 설명 |
|---|---|
| posting_id | 채용공고 식별자 |
| job_id | 직군 식별자 |
| title | 채용공고 제목 |
| source | 데이터 출처 |
| has_text | 원문 보유 여부 |
| competency_analysis_available | 역량 분석 가능 여부 |
| career_type | 정규화된 경력 유형 |
| min_years | 최소 요구 경력 |
| career_score | 경력 환산 점수 |
| career_status | 경력 데이터 상태 |
| original_experience_type | 원래 정규화 경력 유형 |
| over_five_years | 5년 초과 여부 |

원문 보유 여부는 실제 역량이 추출되었는지와 구분한다.

### 7.2 candidate_job_tasks

| 컬럼 | 설명 |
|---|---|
| task_id | 직무행동 식별자 |
| posting_id | 채용공고 식별자 |
| task_name | 정규화된 직무행동 |
| action_verb | 행동 동사 |
| target_object | 행동 대상 |
| evidence | 추출 근거 문장 |
| review_status | 검토 상태 |

### 7.3 candidate_task_competency

| 컬럼 | 설명 |
|---|---|
| task_id | 직무행동 식별자 |
| posting_id | 채용공고 식별자 |
| competency_id | 공통 역량 식별자 |
| competency_name | 공통 역량명 |
| connection_strength | 역량 연결 강도 |
| evidence | 연결 근거 |
| review_status | 검토 상태 |

### 7.4 candidate_posting_competencies

| 컬럼 | 설명 |
|---|---|
| posting_id | 채용공고 식별자 |
| job_id | 직군 식별자 |
| competency_id | 공통 역량 식별자 |
| competency_name | 공통 역량명 |
| connection_strength | 공고 단위 역량 연결 강도 |
| evidence | 추출 근거 |
| review_status | 검토 상태 |

동일 공고에서 동일 역량이 반복 검출되더라도 수요 비율 계산 시 한 번만 집계한다.

### 7.5 candidate_posting_skills

| 컬럼 | 설명 |
|---|---|
| posting_id | 채용공고 식별자 |
| job_id | 직군 식별자 |
| skill_id | 표준 기술 식별자 |
| skill_name | 정규화된 기술명 |
| skill_key | 기술 연결 관리용 식별자 |
| group | 추천용 기술 그룹 |
| mentions | 최대 3회로 제한한 언급 횟수 |
| raw_mentions | 제한 전 언급 횟수 |
| strength | 기술 요구 강도 |
| requirement_type | 필수·우대·단순 언급 등 |
| requirement_score | 기술 요구 수준 점수 |
| dictionary_matched | 기술 사전 연결 여부 |
| dictionary_status | 기술 사전 검토 상태 |
| skill_scope | 기술 활용 범위 |
| evidence | 추출 근거 |
| evidence_source | 근거 데이터 유형 |
| review_status | 검토 상태 |

group은 SQL 예약어이므로 SQL 조회 시 큰따옴표로 감싼다.

기술 언급 횟수와 요구 강도가 NULL이면 실제로 확인할 수 없는 값이라는 의미이다.

---

## 8. 직군별 점수 테이블

### 8.1 candidate_job_competency_profiles

주요 컬럼:

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| competency_id | 역량 식별자 |
| demand_count | 해당 역량이 검출된 공고 수 |
| total_postings | 역량 분석 가능 공고 수 |
| demand_ratio | 역량 수요 비율 |
| mean_connection_strength | 평균 연결 강도 |
| weighted_demand_ratio | 연결 강도를 반영한 보조 수요 지표 |
| profile_score | 직군 간 상대적 역량 점수 |
| sample_warning | 표본 부족 경고 |

활용:
- 직군별 공통 역량 비교.
- 역량 수요 그래프.
- 직군별 역량 특성 분석.

### 8.2 candidate_job_soft_skill_profiles

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| problem_solving_score | 문제 해결 점수 |
| systematic_score | 체계성 점수 |
| collaboration_score | 협업 점수 |
| creativity_score | 창의성 점수 |
| soft_skill_score | 종합 소프트스킬 점수 |
| valid_competencies | 유효 역량 수 |
| missing_warning | 결측 경고 |

소프트스킬은 공통 역량 5, 9, 10, 8을 사용한다.

### 8.3 candidate_job_skill_profiles

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| skill_id | 기술 식별자 |
| skill_name | 기술명 |
| group | 기술 그룹 |
| demand_count | 해당 기술이 검출된 공고 수 |
| total_postings | 기술 분석 대상 공고 수 |
| F | 기술 출현 비율 |
| M | 정규화된 기술 언급 횟수 |
| R | 기술 요구 강도 |
| I | 기술 중요도 |
| Req | 기술 요구 수준 |
| mention_sample_count | 언급 횟수 유효 표본 수 |
| strength_sample_count | 요구 강도 유효 표본 수 |
| requirement_sample_count | 요구 수준 유효 표본 수 |
| mention_coverage | 언급 횟수 관측 비율 |
| strength_coverage | 요구 강도 관측 비율 |
| importance_method | 중요도 계산 방식 |
| eligible_for_scoring | 점수 계산 활용 가능 여부 |

활용:
- 직군별 요구 기술 순위.
- 기술 격차 분석.
- 학습 우선순위 추천.

### 8.4 candidate_job_skill_group_profiles

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| group | 기술 그룹 |
| group_score | 기술 그룹 요구 수준 |
| eligible_skill_count | 점수 계산 가능 기술 수 |
| total_skill_count | 전체 그룹 기술 수 |
| importance_sum | 기술 중요도 합계 |
| available | 그룹 점수 활용 가능 여부 |

현재 5개 직군에서 9개 기술 그룹의 점수가 모두 생성되어 있다.

### 8.5 candidate_job_career_profiles

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| total_postings | 전체 공고 수 |
| valid_career_count | 유효 경력 공고 수 |
| missing_career_count | 경력 계산 불가 공고 수 |
| missing_ratio | 경력 결측 비율 |
| career_score | 직군별 경력 기준 점수 |
| missing_warning | 결측률 경고 |

### 8.6 candidate_job_career_distribution

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| career_category | 경력 분류 |
| count | 해당 경력 분류 공고 수 |
| total_postings | 전체 공고 수 |
| graph_denominator | 그래프 계산 분모 |
| graph_ratio | 그래프용 비율 |
| included_in_graph | 그래프 포함 여부 |

경력 분류 코드:

- entry
- any_experience
- 1_2_years
- 3_5_years
- unspecified
- over_5_years

5년 초과 경력은 별도 집계한다.

### 8.7 candidate_job_recommendation_profiles

최종 추천 알고리즘 연동의 핵심 테이블이다.

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| interest_score | 흥미 기준 점수 |
| aptitude_score | 적성 기준 점수 |
| work_values_score | 가치관 기준 점수 |
| hard_skill_score | 하드스킬 기준 점수 |
| soft_skill_score | 소프트스킬 기준 점수 |
| career_score | 경력 기준 점수 |
| common_group_count | 공통 기술 그룹 수 |
| common_groups | 공통 기술 그룹 목록 |
| expert_rating_required | 전문가 평가 필요 여부 |
| recommendation_ready | 최종 추천 준비 여부 |
| profile_version | 프로필 계산 버전 |
| review_status | 검토 상태 |

흥미, 적성, 가치관은 담당 팀원의 기준 점수가 제공되기 전까지 NULL 상태로 유지한다.

현재 recommendation_ready는 0이다.

### 8.8 candidate_job_analysis_coverage

| 컬럼 | 설명 |
|---|---|
| job_id | 직군 식별자 |
| total_postings | 전체 공고 수 |
| competency_analysis_postings | 역량 분석 가능 공고 수 |
| competency_unavailable_postings | 역량 분석 불가 공고 수 |
| skill_analysis_postings | 기술 분석 대상 공고 수 |
| competency_coverage | 역량 분석 가능 비율 |
| skill_coverage | 기술 분석 범위 |
| competency_sample_warning | 역량 표본 부족 경고 |
| skill_sample_warning | 기술 표본 부족 경고 |

대시보드에서 분석 결과의 표본 범위와 신뢰성 한계를 설명할 때 사용한다.

---

## 9. 기능별 권장 데이터 조회 테이블

| 웹 또는 알고리즘 기능 | 권장 테이블 |
|---|---|
| 직군 목록 | jobs |
| 직군별 채용공고 목록 | job_postings, posting_job_matrix |
| 직군별 채용공고 수 | posting_job_matrix |
| 주요 업무 및 직무행동 | candidate_job_tasks |
| 공통 역량 수요 그래프 | candidate_job_competency_profiles |
| 소프트스킬 비교 | candidate_job_soft_skill_profiles |
| 요구 기술 순위 | candidate_job_skill_profiles |
| 기술 그룹 비교 | candidate_job_skill_group_profiles |
| 기술 격차 분석 | candidate_job_skill_profiles |
| 경력 분포 그래프 | candidate_job_career_distribution |
| 경력 기준 점수 | candidate_job_career_profiles |
| 추천 기준 점수 | candidate_job_recommendation_profiles |
| 분석 범위 및 결측률 | candidate_job_analysis_coverage |
| 분석 근거 문장 | candidate_job_tasks, candidate_posting_competencies, candidate_posting_skills |

---

## 10. SQL 조회 예제

### 10.1 전체 직군 조회

```sql
SELECT *
FROM jobs
ORDER BY job_id;
```

### 10.2 직군별 채용공고 수

```sql
SELECT
    job_id,
    COUNT(DISTINCT posting_id) AS posting_count
FROM posting_job_matrix
GROUP BY job_id
ORDER BY job_id;
```

현재 결과:

| 직군 | 공고 수 |
|---|---:|
| ML | 565 |
| DL | 837 |
| DS | 443 |
| DE | 581 |
| LLM | 965 |

복수 직군 공고가 존재하므로 합계는 고유 공고 수보다 많다.

### 10.3 특정 직군 채용공고 조회

```sql
SELECT p.*
FROM job_postings AS p
JOIN posting_job_matrix AS m
    ON p.posting_id = m.posting_id
WHERE m.job_id = 'JOB-05';
```

### 10.4 직군별 주요 역량 조회

```sql
SELECT
    competency_id,
    competency_name,
    demand_count,
    demand_ratio,
    profile_score
FROM candidate_job_competency_profiles
WHERE job_id = 'JOB-05'
ORDER BY demand_ratio DESC;
```

### 10.5 직군별 주요 기술 조회

```sql
SELECT
    skill_name,
    "group",
    F,
    M,
    R,
    I,
    Req
FROM candidate_job_skill_profiles
WHERE job_id = 'JOB-05'
  AND eligible_for_scoring = 1
ORDER BY I DESC
LIMIT 10;
```

### 10.6 직군별 기술 그룹 점수 조회

```sql
SELECT
    job_id,
    "group",
    group_score
FROM candidate_job_skill_group_profiles
WHERE available = 1
ORDER BY job_id, "group";
```

### 10.7 직군별 경력 분포 조회

```sql
SELECT
    career_category,
    count,
    graph_ratio
FROM candidate_job_career_distribution
WHERE job_id = 'JOB-05'
  AND included_in_graph = 1;
```

### 10.8 직군별 추천 기준 점수 조회

```sql
SELECT
    job_id,
    interest_score,
    aptitude_score,
    work_values_score,
    hard_skill_score,
    soft_skill_score,
    career_score,
    recommendation_ready
FROM candidate_job_recommendation_profiles
ORDER BY job_id;
```

### 10.9 직군별 경력 결측률 조회

```sql
SELECT
    job_id,
    total_postings,
    valid_career_count,
    missing_career_count,
    ROUND(missing_ratio * 100, 2)
        AS missing_percent
FROM candidate_job_career_profiles
ORDER BY job_id;
```

### 10.10 직무행동 및 근거 조회

```sql
SELECT
    t.posting_id,
    t.task_name,
    t.action_verb,
    t.target_object,
    t.evidence
FROM candidate_job_tasks AS t
JOIN posting_job_matrix AS m
    ON t.posting_id = m.posting_id
WHERE m.job_id = 'JOB-05'
LIMIT 30;
```

### 10.11 전체 테이블 조회

```sql
SELECT name
FROM sqlite_master
WHERE type = 'table'
  AND name NOT LIKE 'sqlite_%'
ORDER BY name;
```

### 10.12 테이블 컬럼 확인

```sql
PRAGMA table_info(
    candidate_job_recommendation_profiles
);
```

### 10.13 외래키 확인

```sql
PRAGMA foreign_key_list(
    candidate_posting_skills
);
```

---

## 11. CSV 연동 방법

DB를 직접 조회하지 않고 CSV를 사용하여 추천 알고리즘을 개발할 수도 있다.

### 11.1 공고별 분석 데이터

경로: data/processed/full_analysis/

| 파일 | 역할 |
|---|---|
| postings.csv | 공고·직군·경력 정보 |
| job_task.csv | 공고별 직무행동 |
| competency.csv | 공통 역량 마스터 |
| task_competency.csv | 직무행동·역량 연결 |
| posting_competencies.csv | 공고별 역량 |
| posting_skills.csv | 정규화 전 기술 분석 |
| posting_skills_normalized.csv | 최종 정규화 기술 분석 |
| analysis_summary.csv | 공고별 분석 요약 |
| job_analysis_counts.csv | 직군별 분석 건수 |
| full_analysis_report.json | 전체 분석 보고서 |
| skill_dictionary_report.json | 기술 정규화 보고서 |

기술 분석에는 posting_skills_normalized.csv 사용을 권장한다.

### 11.2 직군별 기준 데이터

경로: data/processed/job_profiles/

| 파일 | 역할 |
|---|---|
| job_competency_profiles.csv | 직군별 역량 수요 |
| job_soft_skill_profiles.csv | 소프트스킬 기준 |
| job_skill_profiles.csv | 기술별 수요 및 중요도 |
| job_skill_group_profiles.csv | 기술 그룹 기준 |
| job_career_profiles.csv | 경력 기준 |
| job_career_distribution.csv | 경력 분포 |
| job_recommendation_profiles.csv | 추천 기준 점수 |
| job_analysis_coverage.csv | 분석 범위 |
| job_profile_report.json | 기준 점수 계산 보고서 |
| db_import_report.json | DB 반영 보고서 |

### 11.3 Pandas 조회 예시

```python
import pandas as pd

profiles = pd.read_csv(
    "data/processed/job_profiles/"
    "job_recommendation_profiles.csv"
)

print(profiles)
```

### 11.4 팀 추천 알고리즘 입력 대응

| 팀 알고리즘 입력 | 제공 데이터 |
|---|---|
| postings | postings.csv |
| posting_competencies | posting_competencies.csv |
| posting_skills | posting_skills_normalized.csv |
| expert_ratings | 담당 팀원 작성 필요 |

실제 팀원 코드에서 요구하는 컬럼 형식, 경력 유형 코드 및 자료형에 맞춰 변환이 필요할 수 있다.

---

## 12. 현재 직군별 추천 기준 점수

| 직군 | 흥미 | 적성 | 가치관 | 하드스킬 | 소프트스킬 | 경력 |
|---|---|---|---|---:|---:|---:|
| ML | NULL | NULL | NULL | 3.059714 | 4.033341 | 1.0 |
| DL | NULL | NULL | NULL | 3.031931 | 3.847400 | 1.0 |
| DS | NULL | NULL | NULL | 3.115495 | 3.951407 | 1.5 |
| DE | NULL | NULL | NULL | 2.893312 | 4.607261 | 1.0 |
| LLM | NULL | NULL | NULL | 3.182646 | 4.414887 | 1.0 |

하드스킬 점수는 현재 공통 기술 그룹 9개 기준으로 계산된 참고 점수이다.

실제 사용자 추천 시에는 사용자 응답과 전체 직군에 공통으로 존재하는 기술 그룹을 기준으로 다시 계산해야 한다.

흥미, 적성, 가치관의 NULL을 0점이나 평균값으로 대체하지 않는다.

---

## 13. 데이터 결측 및 검토 상태

### 13.1 결측 처리 원칙

- NULL은 확인할 수 없는 정보이다.
- 0은 실제 수치가 0인 경우에만 사용한다.
- 분석 불가능한 공고를 임의로 역량 없음으로 확정하지 않는다.
- 기술 요구 강도를 임의 생성하지 않는다.
- 경력 충돌 데이터를 임의 수정하지 않는다.
- 미제공된 추천 기준 점수를 임의 생성하지 않는다.

### 13.2 검토 상태

현재 후보 분석 데이터는 pending 상태이다.

분석 결과의 승인 여부와 직군 분류 후보 상태는 서로 다른 개념이다.

검토 전 분석 데이터를 사용할 경우 사용자 화면과 발표 자료에서 규칙 기반 분석 결과임을 명시한다.

### 13.3 경력 결측률

| 직군 | 결측률 |
|---|---:|
| ML | 47.61% |
| DL | 47.55% |
| DS | 45.82% |
| DE | 22.89% |
| LLM | 51.61% |

LLM 직군은 결측률 50% 이상 경고 대상이다.

---

## 14. 사용자 데이터 관리

### 14.1 서비스 요구사항

- 회원가입 및 로그인 기능 없음.
- 사용자 설문 및 분석 결과 임시 저장.
- 사용자가 웹에서 이탈하면 관련 사용자 기록 삭제.
- 무활동 시간 기준 삭제 방식은 적용하지 않음.
- PDF 다운로드 기능 유지.

### 14.2 사용자 관련 서비스 코드

- services/user_session_service.py
- services/user_analysis_service.py
- services/user_analysis_repository.py

실제 사용자 데이터 삭제는 웹 서비스의 세션 관리와 연결하여 구현 및 검증해야 한다.

최종 전달 DB에는 사용자 데이터가 저장되어 있지 않은 것으로 기본 검증에서 확인되었다.

브라우저 강제 종료, 네트워크 종료 등의 상황까지 삭제가 보장되는지는 아직 검증하지 않았다.

---

## 15. 데이터 구축 및 관리 코드

### 15.1 데이터베이스 구축

| 파일 | 역할 |
|---|---|
| database/create_db.py | 초기 DB 생성 |
| database/extend_schema.py | DB 스키마 확장 |
| database/extend_analysis_schema.py | 분석 구조 확장 |
| database/extend_user_analysis.py | 사용자 분석 구조 확장 |
| database/seed_db.py | 초기 마스터 데이터 |
| database/seed_assessment.py | 진단 및 설문 데이터 |
| database/import_data.py | 채용공고 데이터 적재 |
| database/normalize_experience.py | 경력 정보 정규화 |
| database/import_job_profiles.py | 분석 후보 DB 반영 |
| database/export_schema.py | DB 스키마 출력 |
| database/inspect_db.py | DB 구조 확인 |

### 15.2 분석 코드

| 파일 | 역할 |
|---|---|
| preprocessing/clean_posting_text.py | 공고 본문 정제 |
| extraction/build_analysis_sample.py | 분석 규칙 및 샘플 분석 |
| extraction/build_full_analysis.py | 전체 공고 분석 |
| extraction/finalize_skill_dictionary.py | 기술 사전 정규화 |
| extraction/calculate_job_profiles.py | 직군별 기준 점수 계산 |
| extraction/keyword_extractor.py | 기술 및 키워드 추출 |
| extraction/posting_extractor.py | LLM 기반 공고 분석 |
| extraction/result_validator.py | 분석 결과 검증 |

build_analysis_sample.py는 전체 분석 코드에서 규칙 및 함수를 참조하므로 삭제하지 않는다.

### 15.3 신규 공고 처리 코드

| 파일 | 역할 |
|---|---|
| pipeline/file_loader.py | 입력 파일 처리 |
| pipeline/run_pipeline.py | 공고 처리 파이프라인 |
| pipeline/run_ingestion.py | 신규 공고 적재 처리 |
| pipeline/run_market_analysis.py | 시장 분석 |
| classification/check_ai_relevance.py | AI 관련성 검사 |
| classification/predict_job.py | 직군 예측 |
| classification/batch_predict.py | 일괄 직군 예측 |

기존 구축 스크립트를 실행하면 데이터 변경이 발생할 수 있다.

팀원은 제공된 최종 DB를 우선 사용하며, 별도의 필요가 없는 경우 구축 스크립트를 다시 실행하지 않는다.

---

## 16. 최종 모델

경로:

models/tuned_20261204_161818_409579/

유지 파일:

- job_classifier.joblib
- model_metrics.json

| 평가 지표 | 결과 |
|---|---:|
| Accuracy | 87.35% |
| Macro F1 | 83.48% |
| 교차검증 점수 | 80.36% |

모델 학습 및 상세 평가 자료는 프로젝트 외부에 보관하였다.

팀원 환경에서 모델을 사용하려면 Python 및 scikit-learn 패키지 호환성을 확인해야 한다.

---

## 17. 데이터베이스 검증 방법

### 17.1 DB 무결성

```sql
PRAGMA integrity_check;
```

정상 결과: ok

### 17.2 외래키 검사

```sql
PRAGMA foreign_key_check;
```

정상 결과: 반환 행 없음.

### 17.3 핵심 데이터 건수

```sql
SELECT COUNT(*) FROM jobs;
SELECT COUNT(*) FROM job_postings;
SELECT COUNT(*) FROM posting_job_matrix;
SELECT COUNT(*) FROM skills;
SELECT COUNT(*) FROM competencies;
```

기준 결과:

- jobs: 5
- job_postings: 2,853
- posting_job_matrix: 3,391
- skills: 245
- competencies: 10

---

## 18. 팀원 연동 시 주의사항

1. 기존 최종 DB를 사용하고 불필요한 초기화 작업을 실행하지 않는다.
2. 공고별 직군은 posting_job_matrix를 기준으로 조회한다.
3. 현재 분석 결과는 candidate_ 테이블에서 조회한다.
4. 공고 수와 공고·직군 연결 수를 구분한다.
5. 기술명보다 skill_id를 우선 사용한다.
6. 기술 그룹 코드를 설문 및 추천 알고리즘과 통일한다.
7. NULL을 임의 점수로 대체하지 않는다.
8. 경력 결측률 및 분석 가능 표본 수를 함께 확인한다.
9. 후보 분석 결과를 확정된 전문가 평가로 설명하지 않는다.
10. API 인증정보를 소스코드에 직접 저장하지 않는다.
11. 사용자 데이터 삭제 기능은 실제 웹 환경에서 검증한다.
12. 추천 알고리즘 및 웹 코드와의 통합 실행 검증을 수행한다.

---

## 19. 관련 문서

| 문서 | 내용 |
|---|---|
| docs/design_decisions.md | 설계 결정 및 설정 근거 |
| docs/known_issues.md | 해결된 문제 및 미해결 사항 |
| docs/database_guide.md | DB 조회 및 연동 방법 |
| docs/algorithm_guide.md | 알고리즘 및 점수 계산 방식 |
| README.md | 프로젝트 사용 및 실행 안내 |
| database/schema.sql | 실제 DB 테이블 구조 |

---

## 20. 최종 상태

데이터베이스 구축 및 기본 무결성 검증은 완료하였다.

팀원 A 담당 분석 후보 데이터와 직군별 기술·역량·경력 기준 점수를 제공할 수 있는 상태이다.

다만 실제 추천 알고리즘 및 웹 서비스와의 통합 실행, 개별 분석 결과의 사람 검토, 최종 모델의 신규 환경 실행 검증은 별도로 수행해야 한다.

본 설명서의 SQL 예제는 확인된 테이블 및 컬럼 정보를 기반으로 작성하였으며, 모든 예제를 실제 DB에서 개별 실행하여 검증한 것은 아니다.

전체 테이블의 정확한 구조는 최종 schema.sql을 기준으로 한다.