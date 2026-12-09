# KnowBoth V2

AI 직무 탐색 및 개인 맞춤형 직무 적합도 분석 대시보드

---

## 1. 프로젝트 개요

KnowBoth는 실제 채용공고에서 AI 직군별 요구 기술, 직무행동, 공통 역량 및 경력 조건을 분석하고, 사용자의 설문 결과와 비교하여 적합한 AI 직군을 탐색할 수 있도록 지원하는 서비스이다.

### 프로젝트 정보

| 항목 | 내용 |
|---|---|
| 프로젝트명 | KnowBoth V2 |
| 개발 기간 | 2026-12-01 ~ 2026-12-10 |
| 개발 인원 | 3명 |
| 대상 사용자 | AI 분야 취업 준비생 및 전공생 |
| 개발 언어 | Python |
| 데이터베이스 | SQLite |
| 데이터 분석 | Pandas, NumPy |
| 머신러닝 | Scikit-learn |
| 웹 대시보드 | Streamlit |
| LLM 분석 | Google Gemini API |
| 전체 공고 분석 | 규칙 기반 분석 |

본 프로젝트는 O*NET 데이터 및 알고리즘을 사용하지 않는다.

---

## 2. 주요 기능

### 2.1 AI 직군 탐색

- AI 관련 5개 직군 정보 제공.
- 직군별 채용공고 분석.
- 주요 요구 기술 확인.
- 직무행동 및 공통 역량 비교.
- 직군별 경력 요구사항 확인.

### 2.2 개인 맞춤형 직군 추천

- 사용자 흥미 분석.
- 사용자 적성 분석.
- 사용자 가치관 분석.
- 하드스킬 분석.
- 소프트스킬 분석.
- 경력 분석.
- 적합도 기반 TOP3 직군 추천.

### 2.3 기술 격차 분석

- 사용자 보유 기술과 직군 요구 기술 비교.
- 부족한 기술 확인.
- 기술 중요도 기반 학습 우선순위 제공.

### 2.4 신규 채용공고 처리

- 신규 데이터 입력.
- 데이터 정규화.
- 중복 검사.
- AI 관련성 검사.
- 직군 자동 및 반자동 분류.
- 채용공고 내용 분석.
- 검토 기록 및 처리 이력 관리.

### 2.5 사용자 결과 관리

- 회원가입 및 로그인 없이 서비스 이용.
- 사용자 분석 결과 임시 저장.
- 웹 이탈 시 사용자 기록 삭제.
- 분석 결과 PDF 다운로드.

위 기능은 전체 프로젝트의 목표 기능이며, 모든 기능의 통합 실행 검증이 완료되었다는 의미는 아니다.

---

## 3. AI 직군 분류

| ID | 직군 | 주요 업무 |
|---|---|---|
| JOB-01 | ML Engineer | 머신러닝 모델 개발 및 성능 개선 |
| JOB-02 | DL Engineer | 딥러닝 모델 설계 및 학습 |
| JOB-03 | Data Scientist | 데이터 분석, 통계 및 예측 |
| JOB-04 | Data Engineer | 데이터 수집, 처리 및 파이프라인 구축 |
| JOB-05 | LLM Engineer | 생성형 AI, RAG 및 AI Agent 개발 |

하나의 채용공고가 여러 직군에 해당할 수 있으므로 공고와 직군의 다대다 관계를 지원한다.

---

## 4. 팀원 A 담당 범위

담당: 박구열

### 데이터베이스

- SQLite 데이터베이스 설계 및 구축.
- 직군, 기술, 역량 마스터 관리.
- 채용공고 원본 및 정제 데이터 관리.
- 공고와 직군 연결 구조 구축.
- 사용자 임시 데이터 저장 구조 구축.
- 분석 결과 및 검토 이력 저장 구조 구축.

### 데이터 전처리

- 출처별 데이터 구조 통합.
- 결측값 확인.
- 기술 목록 정규화.
- 중복 데이터 검사.
- 경력 정보 정규화.
- 채용공고 본문 정제.

### 머신러닝

- TF-IDF 기반 텍스트 특성 추출.
- Logistic Regression 직군 분류.
- 모델 학습 및 성능 평가.
- 하이퍼파라미터 튜닝.
- 자동 및 반자동 분류 기준 설정.

### 채용공고 분석

- 직무행동 추출.
- 공통 역량 연결.
- 기술 추출 및 기술 사전 확장.
- 직군별 기술 수요 분석.
- 기술 중요도 계산.
- 소프트스킬 기준 점수 계산.
- 경력 기준 점수 계산.

### 팀원 연동

- 최종 SQLite DB 제공.
- 분석 결과 CSV 제공.
- 직군별 기준 점수 제공.
- 데이터베이스 및 알고리즘 설명서 제공.
- 설계 결정 및 미해결 사항 문서화.

---

## 5. 데이터 구축 현황

### 5.1 데이터 출처

| 출처 | 고유 공고 수 |
|---|---:|
| AI Job Market 2025-2026 | 1,151 |
| 사람인 | 730 |
| 원티드 | 972 |
| 합계 | 2,853 |

팀 초기 확정 기준인 2,385건과 실제 DB의 2,853건은 집계 기준 차이가 확인되지 않은 상태이다.

실제 DB 적재 건수는 출처별 원본 고유 공고 수와 일치하므로 데이터를 임의로 삭제하지 않았다.

### 5.2 직군별 공고 수

| 직군 | 공고 수 |
|---|---:|
| ML | 565 |
| DL | 837 |
| DS | 443 |
| DE | 581 |
| LLM | 965 |
| 합계 | 3,391 |

복수 직군 공고를 포함하므로 직군별 공고 수 합계는 고유 공고 수보다 많다.

### 5.3 데이터베이스 구축 결과

| 항목 | 수량 |
|---|---:|
| 전체 DB 테이블 | 50 |
| 고유 채용공고 | 2,853 |
| 공고·직군 연결 | 3,391 |
| 기술 사전 | 245 |
| 공통 역량 | 10 |
| 직무행동 | 11,195 |
| 직무행동·역량 연결 | 22,065 |
| 공고·직군·역량 연결 | 11,151 |
| 공고·직군·기술 연결 | 30,909 |
| 분석 후보 테이블 | 13 |
| 분석 후보 전체 행 수 | 79,366 |

---

## 6. 프로젝트 폴더 구조

주요 폴더 및 파일 기준:

```text
KnowBoth V2/
│
├── classification/
│   ├── batch_predict.py
│   ├── check_ai_relevance.py
│   └── predict_job.py
│
├── config/
│   └── algorithm_config.json
│
├── data/
│   ├── raw/
│   ├── incoming/
│   ├── processing/
│   ├── archive/
│   ├── failed/
│   ├── review/
│   └── processed/
│       ├── full_analysis/
│       ├── job_profiles/
│       ├── market_analysis/
│       ├── ingestion/
│       └── validation/
│
├── database/
│   ├── knowboth_v2.db
│   ├── schema.sql
│   ├── create_db.py
│   ├── extend_schema.py
│   ├── extend_analysis_schema.py
│   ├── extend_user_analysis.py
│   ├── import_data.py
│   ├── import_job_profiles.py
│   ├── normalize_experience.py
│   ├── seed_db.py
│   ├── seed_assessment.py
│   ├── inspect_db.py
│   ├── export_schema.py
│   └── export_team_package.py
│
├── docs/
│   ├── design_decisions.md
│   ├── known_issues.md
│   ├── database_guide.md
│   └── algorithm_guide.md
│
├── extraction/
│   ├── build_analysis_sample.py
│   ├── build_full_analysis.py
│   ├── calculate_job_profiles.py
│   ├── finalize_skill_dictionary.py
│   ├── keyword_extractor.py
│   ├── posting_extractor.py
│   └── result_validator.py
│
├── models/
│   └── tuned_20261204_161818_409579/
│       ├── job_classifier.joblib
│       └── model_metrics.json
│
├── pipeline/
│   ├── file_loader.py
│   ├── run_ingestion.py
│   ├── run_market_analysis.py
│   └── run_pipeline.py
│
├── preprocessing/
│   ├── check_columns.py
│   ├── check_duplicates.py
│   ├── clean_posting_text.py
│   ├── inspect_data.py
│   └── normalize_columns.py
│
├── services/
│   ├── analysis_repository.py
│   ├── classification_review_service.py
│   ├── ingestion_service.py
│   ├── posting_analysis_service.py
│   ├── posting_repository.py
│   ├── review_service.py
│   ├── text_input_service.py
│   ├── user_analysis_repository.py
│   ├── user_analysis_service.py
│   └── user_session_service.py
│
├── validate_all_data.py
├── .gitignore
└── README.md
```

로컬 환경의 .env 파일은 API 인증정보 보호를 위해 전달 대상에서 제외한다.

---

## 7. 개발 환경

팀원 A 개발 환경:

| 항목 | 환경 |
|---|---|
| 운영체제 | Windows 11 |
| Python | 3.14 |
| 개발 도구 | Visual Studio Code |
| 데이터베이스 | SQLite |
| 머신러닝 | Scikit-learn |
| 모델 저장 | Joblib |

주요 사용 라이브러리:

- pandas
- numpy
- scikit-learn
- joblib
- sqlite3
- google-genai 관련 Gemini SDK

sqlite3는 Python 표준 라이브러리이다.

전체 패키지 버전 및 팀원 환경과의 호환성은 실제 통합 실행 시 확인해야 한다.

특히 저장된 머신러닝 모델은 학습 환경과 호환되는 scikit-learn 버전을 사용하는 것을 권장한다.

---

## 8. 데이터베이스 사용 방법

### 8.1 최종 DB 위치

```text
database/knowboth_v2.db
```

이미 데이터 적재 및 분석 결과 반영이 완료된 DB를 제공한다.

팀원은 DB를 다시 생성하거나 전체 공고 분석을 다시 실행할 필요가 없다.

### 8.2 Python 연결

```python
import sqlite3
import pandas as pd
from pathlib import Path

db_path = Path(
    "database/knowboth_v2.db"
).resolve()

with sqlite3.connect(
    db_path.as_uri() + "?mode=ro",
    uri=True
) as conn:

    df = pd.read_sql_query(
        "SELECT * FROM jobs",
        conn
    )

print(df)
```

프로젝트 루트에서 실행하는 것을 기준으로 작성하였다.

### 8.3 직군별 추천 기준 조회

```python
import sqlite3
import pandas as pd
from pathlib import Path

db_path = Path(
    "database/knowboth_v2.db"
).resolve()

with sqlite3.connect(
    db_path.as_uri() + "?mode=ro",
    uri=True
) as conn:

    profiles = pd.read_sql_query(
        """
        SELECT *
        FROM candidate_job_recommendation_profiles
        ORDER BY job_id
        """,
        conn
    )

print(profiles)
```

---

## 9. 팀원별 데이터 연동

### 9.1 추천 알고리즘 담당

주요 사용 테이블:

| 테이블 | 사용 목적 |
|---|---|
| candidate_job_recommendation_profiles | 직군별 추천 기준 점수 |
| candidate_job_skill_group_profiles | 하드스킬 그룹 비교 |
| candidate_job_skill_profiles | 기술 중요도 및 요구 수준 |
| candidate_job_soft_skill_profiles | 소프트스킬 비교 |
| candidate_job_career_profiles | 경력 기준 점수 |
| candidate_posting_competencies | 공고별 역량 분석 |
| candidate_posting_skills | 공고별 기술 분석 |
| candidate_postings | 공고별 경력 및 직군 정보 |

흥미, 적성, 가치관 기준 점수는 담당 팀원의 평가 결과와 연동해야 한다.

### 9.2 웹 대시보드 담당

| 테이블 | 사용 목적 |
|---|---|
| jobs | 직군 목록 |
| job_postings | 채용공고 정보 |
| posting_job_matrix | 직군별 공고 조회 |
| candidate_job_competency_profiles | 역량 비교 그래프 |
| candidate_job_skill_profiles | 요구 기술 순위 |
| candidate_job_skill_group_profiles | 기술 그룹 비교 |
| candidate_job_career_distribution | 경력 분포 그래프 |
| candidate_job_analysis_coverage | 분석 범위 표시 |

전체 테이블 및 컬럼 사용 방법은 docs/database_guide.md를 참고한다.

---

## 10. CSV 데이터 사용 방법

### 10.1 공고별 분석 데이터

경로:

```text
data/processed/full_analysis/
```

주요 파일:

- postings.csv
- job_task.csv
- competency.csv
- task_competency.csv
- posting_competencies.csv
- posting_skills.csv
- posting_skills_normalized.csv
- analysis_summary.csv
- job_analysis_counts.csv

기술 데이터는 최종 정규화된 posting_skills_normalized.csv 사용을 권장한다.

### 10.2 직군별 기준 데이터

경로:

```text
data/processed/job_profiles/
```

주요 파일:

- job_competency_profiles.csv
- job_soft_skill_profiles.csv
- job_skill_profiles.csv
- job_skill_group_profiles.csv
- job_career_profiles.csv
- job_career_distribution.csv
- job_recommendation_profiles.csv
- job_analysis_coverage.csv

### 10.3 CSV 조회 예시

```python
import pandas as pd

df = pd.read_csv(
    "data/processed/job_profiles/"
    "job_recommendation_profiles.csv"
)

print(df)
```

---

## 11. 직군 분류 모델

### 11.1 사용 알고리즘

- 단어 TF-IDF: ngram 1~2.
- 문자 TF-IDF: ngram 2~5.
- Logistic Regression.
- Stratified 5-Fold 교차검증.
- 하이퍼파라미터 튜닝.

### 11.2 모델 평가 결과

| 지표 | 초기 모델 | 최종 모델 |
|---|---:|---:|
| Accuracy | 84.90% | 87.35% |
| Macro F1 | 80.07% | 83.48% |
| 교차검증 점수 | 77.52% | 80.36% |

- 전체 실험 데이터: 1,221건.
- 학습 데이터: 976건.
- 평가 데이터: 245건.
- 최종 모델 오분류: 31건.

### 11.3 분류 기준

| 예측 확률 | 처리 방향 |
|---|---|
| 0.90 이상 | 자동 분류 후보 |
| 0.70 이상~0.90 미만 | 반자동 검토 후보 |
| 0.70 미만 | 수동 검토 대상 |

현재 확률 기준은 초기 평가 결과를 기반으로 설정하였다.

신규 데이터에 대한 일반화 성능 및 확률 보정은 추가 검증이 필요하다.

### 11.4 최종 모델 위치

```text
models/tuned_20261204_161818_409579/
```

- job_classifier.joblib
- model_metrics.json

---

## 12. 채용공고 분석 알고리즘

### 전체 분석 흐름

```text
채용공고 데이터
    ↓
데이터 정규화
    ↓
공고·직군 연결
    ↓
본문 및 경력 정규화
    ↓
직무행동 추출
    ↓
공통 역량 연결
    ↓
기술 추출 및 정규화
    ↓
직군별 수요 계산
    ↓
직군별 기준 점수 계산
    ↓
SQLite 및 CSV 저장
    ↓
추천 알고리즘 연동
```

### 주요 계산 방식

기술 중요도:

I = 0.5F + 0.2M + 0.3R

- F: 기술 출현 비율.
- M: 정규화된 기술 언급 횟수.
- R: 기술 요구 강도.

소프트스킬:

직군별 역량 수요를 1~5점으로 환산한 후 지정된 4개 역량의 평균을 사용한다.

하드스킬:

기술 중요도를 반영한 기술 그룹별 요구 수준의 가중평균을 사용한다.

경력:

최소 요구 경력을 점수로 환산한 후 직군별 중앙값을 사용한다.

상세 계산식과 설정 근거는 docs/algorithm_guide.md를 참고한다.

---

## 13. 직군별 추천 기준 점수

| 직군 | 흥미 | 적성 | 가치관 | 하드스킬 | 소프트스킬 | 경력 |
|---|---|---|---|---:|---:|---:|
| ML | NULL | NULL | NULL | 3.059714 | 4.033341 | 1.0 |
| DL | NULL | NULL | NULL | 3.031931 | 3.847400 | 1.0 |
| DS | NULL | NULL | NULL | 3.115495 | 3.951407 | 1.5 |
| DE | NULL | NULL | NULL | 2.893312 | 4.607261 | 1.0 |
| LLM | NULL | NULL | NULL | 3.182646 | 4.414887 | 1.0 |

현재 하드스킬 점수는 공통 기술 그룹 9개 기준의 참고값이다.

실제 추천에서는 사용자 응답과 전체 직군에서 공통으로 비교 가능한 기술 그룹을 사용해야 한다.

흥미, 적성, 가치관은 담당 팀원과 연동하기 전까지 NULL 상태로 유지한다.

---

## 14. 데이터베이스 검증 결과

| 검증 항목 | 결과 |
|---|---|
| DB 무결성 | 정상 |
| 외래키 오류 | 0건 |
| 테스트 분석 데이터 | 0건 |
| 사용자 데이터 | 0건 |
| 공고·직군 연결 불일치 | 0건 |
| 핵심 테이블 21개 데이터 건수 | 일치 |
| 필수 파일 25개 | 통과 |
| Python 코드 40개 문법 검사 | 통과 |
| 스키마 50개 테이블 재생성 | 통과 |
| 컬럼 구조 불일치 | 0건 |
| 외래키 구조 불일치 | 0건 |

기본 통합 검증을 통과하였다.

단, Python 문법 검사 및 DB 무결성 검사는 실제 서비스 전체의 실행 정상 여부와 분석 정확성을 보장하지 않는다.

---

## 15. 현재 알려진 한계

### 15.1 데이터 한계

- 원문 미보유 공고 1,151건.
- 직무행동 미검출 공고 42건.
- 경력 정보 충돌 840건.
- 기술 사전 미연결 항목 존재.
- 팀 확정 공고 수와 실제 DB 공고 수의 집계 기준 차이.

### 15.2 경력 결측률

| 직군 | 결측률 |
|---|---:|
| ML | 47.61% |
| DL | 47.55% |
| DS | 45.82% |
| DE | 22.89% |
| LLM | 51.61% |

LLM 직군은 경력 결측률 50% 이상으로 경고 대상이다.

### 15.3 분석 한계

- Gemini API 일일 호출 한도 미확정.
- 전체 공고 분석은 규칙 기반으로 수행.
- 직무행동과 공통 역량 연결 강도의 전문가 검증 미완료.
- 기술 중요도 가중치의 민감도 분석 미완료.
- 분석 결과의 개별 사람 검토 미완료.
- 분류 모델의 신규 데이터 검증 필요.

### 15.4 서비스 통합 한계

- 흥미·적성·가치관 기준 점수 연동 필요.
- 최종 추천 알고리즘 통합 실행 필요.
- 신규 공고 처리 파이프라인 재실행 검증 필요.
- 웹 이탈 시 사용자 데이터 삭제 검증 필요.
- PDF 다운로드 기능 연동 검증 필요.

전체 문제점 및 개선 방향은 docs/known_issues.md를 참고한다.

---

## 16. API 인증정보 관리

Gemini API를 사용하는 기능은 별도의 API 인증정보가 필요하다.

인증정보 관리 원칙:

- .env 파일을 외부에 공유하지 않는다.
- API 인증키를 소스코드에 직접 입력하지 않는다.
- API 인증키를 GitHub에 업로드하지 않는다.
- 팀원별 실행 환경에서 필요한 환경변수를 설정한다.

이미 구축된 DB 및 분석 CSV를 조회하는 작업에는 Gemini API 호출이 필요하지 않다.

---

## 17. 사용자 데이터 관리

사용자 데이터 관리 요구사항:

- 회원가입 및 로그인 없음.
- 사용자 설문 및 결과 임시 저장.
- 웹 이탈 시 사용자 데이터 삭제.
- 무활동 시간 기준 삭제 방식 제외.
- PDF 다운로드 기능 유지.

사용자 관련 서비스 코드:

```text
services/user_session_service.py
services/user_analysis_service.py
services/user_analysis_repository.py
```

현재 최종 DB에는 사용자 데이터가 존재하지 않는다.

실제 브라우저 종료 및 네트워크 연결 종료 시 데이터 삭제가 정상적으로 수행되는지는 웹 서비스 연동 후 검증해야 한다.

---

## 18. 실행 및 데이터 변경 주의사항

팀원은 전달받은 최종 DB를 우선 사용한다.

다음 작업은 기존 DB 또는 분석 결과를 변경할 수 있으므로 불필요하게 실행하지 않는다.

- 초기 DB 생성.
- DB 스키마 확장.
- 마스터 데이터 재등록.
- 원본 채용공고 재적재.
- 전체 공고 재분석.
- 기술 사전 재정규화.
- 직군별 기준 점수 재계산.
- 분석 후보 테이블 재생성.

DB 조회만 필요한 경우 읽기 전용 연결을 권장한다.

기존 데이터 변경이 필요한 경우 반드시 백업 후 실행한다.

현재 프로젝트의 전체 웹 서비스 실행 명령은 팀원 코드 통합 후 확정한다.

---

## 19. 이전 작업 및 백업 자료

프로젝트 정리 과정에서 다음 자료를 외부 작업기록 폴더로 이동하였다.

- 이전 DB 백업.
- 테스트 데이터.
- 테스트 코드.
- 초기 분류 모델.
- 모델 학습 및 튜닝 코드.
- 상세 모델 평가 결과.
- 샘플 분석 결과.
- 이전 검토 기록.
- 중간 처리 결과.

팀원 A 로컬 보관 위치:

```text
C:\Users\human\Desktop\KnowBoth_V2_작업기록
```

해당 자료는 영구 삭제하지 않았다.

모델 재학습 또는 이전 검토 작업 재개가 필요한 경우 외부 보관 자료를 복구해야 한다.

현재 프로젝트 폴더만으로 기존 모델 학습 실험 전체를 재현할 수 있는 것은 아니다.

---

## 20. 프로젝트 문서

| 문서 | 설명 |
|---|---|
| README.md | 프로젝트 개요 및 사용 안내 |
| docs/design_decisions.md | 설계 결정 및 설정 근거 |
| docs/known_issues.md | 해결된 문제 및 미해결 사항 |
| docs/database_guide.md | 데이터베이스 구조 및 조회 방법 |
| docs/algorithm_guide.md | 분석 알고리즘 및 계산식 |
| database/schema.sql | 전체 DB 스키마 |

### 권장 확인 순서

1. README.md
2. docs/database_guide.md
3. docs/algorithm_guide.md
4. docs/known_issues.md
5. docs/design_decisions.md

---

## 21. 최종 개발 상태

| 작업 | 상태 |
|---|---|
| 데이터베이스 설계 | 완료 |
| 채용공고 데이터 적재 | 완료 |
| 데이터 전처리 | 완료 |
| 경력 정보 정규화 | 완료 |
| 직군 분류 모델 학습 | 완료 |
| 전체 공고 분석 | 후보 분석 완료 |
| 직무행동 및 역량 연결 | 후보 데이터 구축 완료 |
| 기술 사전 정규화 | 완료 |
| 직군별 기준 점수 계산 | 후보 점수 산출 완료 |
| 분석 결과 DB 반영 | 완료 |
| 테스트 데이터 정리 | 완료 |
| 프로젝트 파일 정리 | 완료 |
| DB 및 스키마 기본 검증 | 완료 |
| 분석 결과 의미적 검증 | 추가 검토 필요 |
| 팀원 추천 알고리즘 연동 | 통합 검증 필요 |
| 웹 대시보드 연동 | 통합 검증 필요 |
| 사용자 데이터 삭제 | 실제 웹 환경 검증 필요 |
| PDF 다운로드 | 통합 검증 필요 |

---

## 22. 최종 안내

본 프로젝트는 실제 채용공고를 기반으로 AI 직군별 요구사항을 분석하고 사용자 직군 추천에 활용할 수 있는 데이터 기반을 구축하였다.

팀원 A 담당 데이터베이스, 전처리, 직군 분류 및 직군별 기준 데이터 구축은 팀원에게 제공할 수 있는 후보 데이터 단계까지 완료하였다.

현재 분석 결과는 규칙 기반 분석과 초기 설계 기준을 적용한 후보 데이터이다.

따라서 추천 점수를 실제 취업 성공 확률이나 검증된 직무 적성 검사 결과로 해석하지 않는다.

데이터베이스 구조 및 기본 무결성 검증은 완료하였으며, 최종 서비스의 완성 여부는 팀원 코드 통합 및 실제 실행 검증을 통해 확인한다.

---

KnowBoth V2

데이터베이스 및 채용공고 분석 담당: 박구열

최종 문서 작성일: 2026-12-07