# 신규 채용공고 분석 기능 적용 가이드

## 0. 팀 대시보드에서 쓰기 (2026-12-09 추가)

`frontend/dashboard.html` 은 팀 대시보드(KnowBoth_restored_skills v7)에 공고 분석 서버 연결을 더한 파일이다.

```bash
uv add "scikit-learn==1.9.1" joblib pandas     # 처음 한 번
uv run python frontend/server.py               # 브라우저에서 http://127.0.0.1:8000/dashboard
```

- 대시보드 > '공고 분석' 페이지에 공고 본문을 붙여넣고 '공고 분석하기'를 누르면 `POST /api/posting-fit` 으로 팀 직무 분류 모델(TF-IDF + 로지스틱 회귀)이 직무를 판단한다.
  화면에는 판단 직무, 5개 직무 분류 확률, 분류 상태(자동·반자동·수동 검토), 공고에서 찾은 기술·요구 경력, 확인 필요 문구가 나온다.
- 판단한 직무 기준과 사용자 6개 영역 점수 비교(예시 기준 일치도)는 대시보드 안의 기존 계산을 그대로 쓴다.
- 파일을 직접 열었거나(file://) 분류 모델 패키지·파일이 없으면, 화면 안 간이 판단(등록 공고의 직무별 기술 분포 비교)으로 자동 전환하고 그 사실을 화면에 적는다.
- 서버 쪽 코드: `services/posting_fit_service.py` (분류), `frontend/server.py` (`/dashboard`, `/api/posting-fit` 라우트).


새 채용공고(제목 + 본문)를 넣으면
1. 어떤 직무인지 판단하고 (기존 팀 직무 분류 모델 사용)
2. 그 직무의 기준 점수 6개(흥미·적성·가치관·소프트스킬·하드스킬·경력)와 사용자 점수의 차이를 보여 주는 기능이다.
   차이 = 사용자 점수 − 직무 기준 점수 (+ 는 기준보다 높음, − 는 부족)

## 1. 묶음에 들어 있는 파일

zip 안의 폴더 구조가 KnowBoth 저장소 구조와 같다. **저장소 맨 위 폴더(pyproject.toml 이 있는 곳)에 그대로 덮어써서 풀면 된다.**

| 파일 | 새 파일/수정 | 내용 |
|---|---|---|
| services/posting_fit_service.py | 새 파일 | 공고 분석 본체. `analyze_posting_fit(payload)` |
| services/recommendation_service.py | 새 파일(저장소에 없으면) | 직무 기준 점수 읽기, 사용자 6개 영역 점수 계산. posting_fit_service 가 사용 |
| frontend/server.py | 새 파일(저장소에 없으면) | 로컬 서버. `POST /api/posting-fit` 포함 |
| frontend/build_dashboard.py | 새 파일 | 팀 대시보드 원본 HTML 에 API 연결 코드를 넣어 index.html 생성. 공고 분석 화면은 `API-08` 주석 |
| frontend/source/KnowBoth_readable_deficit.html | 새 파일 | 팀 대시보드 원본 |
| frontend/index.html | 생성 결과 | build_dashboard.py 로 만든 대시보드 (바로 쓸 수 있음) |
| tests/test_posting_fit_service.py | 새 파일 | 공고 분석 테스트 |

## 2. 저장소에 이미 있어야 하는 파일 (묶음에 없음)

아래가 없으면 동작하지 않는다. 원래 KnowBoth 저장소에 있는 파일이다.

- `classification/check_ai_relevance.py` : AI 직무 관련성 규칙 검사
- `classification/predict_job.py` : 직무 분류 (TF-IDF + 로지스틱 회귀)
- `models/tuned_20261204_161818_409579/job_classifier.joblib`, `model_metrics.json` : 학습된 분류 모델
- `calculate_remaining_scores.py` : 흥미·적성·가치관 기준 잠정값
- `data/processed/job_profiles/job_recommendation_profiles.csv`, `job_soft_skill_profiles.csv`, `job_skill_profiles.csv` : 직무 기준 점수
- `data/processed/full_analysis/posting_skills_normalized.csv` : 기술 사전 (공고에서 기술 찾기)
- (선택) `data/processed/job_profiles/job_remaining_scores.csv` : 흥미·적성·가치관 기준(공고 환산 + 수동 평정). 있으면 우선 사용, 없으면 calculate_remaining_scores.py 값 사용

## 3. 실행 (uv)

저장소 맨 위 폴더에서:

```bash
uv add "scikit-learn==1.9.1" joblib pandas      # 처음 한 번. 모델이 scikit-learn 1.9.1 로 저장되어 버전 고정
uv run python frontend/server.py                 # http://127.0.0.1:8000
uv run python -m unittest tests.test_posting_fit_service -v   # 테스트
```

화면: 설문 완료 → 결과 화면 '나와 직무 기준 비교' → '비교할 직무와 공고 선택하기' 펼치기 → '새 채용공고 분석' 칸에 제목(선택)·본문 붙여넣기 → '직무 판단하고 비교하기'.

## 4. API

`POST /api/posting-fit`

요청
```json
{
  "title": "데이터 엔지니어 (경력 3년 이상)",
  "text": "Airflow, Spark 기반 데이터 파이프라인 구축 ... SQL, Python",
  "job_id": "JOB-04",
  "profile": {
    "subdimensions": {"I": 4, "R": 3, "C": 3, "MATH": 4, "LOGIC": 4, "APPLICATION": 3,
                      "GROWTH": 5, "ACHIEVEMENT": 4, "STABILITY": 3},
    "hard_levels": {"Python": 4, "SQL": 3, "PyTorch": 2},
    "soft": {"problem_solving": 4, "systematic": 3, "collaboration": 3, "creativity": 2},
    "career": 0
  }
}
```
- `text` 필수 (분류 모델은 제목만으로 판단하지 않음). `title` 선택.
- `job_id` 선택: 판단 결과 대신 다른 직무 기준으로 비교할 때.
- `profile` 선택: 없으면 직무 판단과 기준 점수만 돌려줌.

응답 주요 필드
- `classification.predicted_job_name`, `confidence`, `status_name`, `candidates`(5개 직무 확률), `ai_relevance_name`, `review_required`
- `compared_job` : 비교에 쓴 직무
- `evidence.skills` : 공고에서 찾은 기술, `evidence.career` : 공고 요구 경력(참고용, 0~5점)
- `baseline` : 비교 직무의 기준 점수 6개
- `comparison.axes.{interest|aptitude|work_values|soft_skill|hard_skill|career}` : `user`, `base`, `diff`(= user − base)
- `comparison.deficits` : diff < 0 인 영역 (부족한 순서)
- `notes` : 분류 확률이 낮거나 AI 관련성이 불확실할 때 확인 문구

오류: 입력 누락 400, 분류 모델 패키지·파일 없음 503 (메시지에 해결 방법 포함).

## 5. 처리 순서 (services/posting_fit_service.py)

1. `check_ai_relevance(title, text)` 로 AI 직무 관련성 확인
2. `predict_job(title, text)` 로 직무와 5개 직무별 확률 계산
3. `recommendation_service.load_reference()` 에서 판단 직무의 기준 점수 6개
4. `profile` 이 있으면 `recommendation_service.recommend()` 로 사용자 점수를 구해 직무 기준과 차이 계산
5. 공고 본문에서 기술(기술 사전 매칭)과 요구 경력(정규식)을 뽑아 근거로 함께 반환

`services/text_input_service.analyze_text_input()` 과 같은 순서지만 DB 파일 없이 돌도록 중복 공고 검사와 DB 저장은 하지 않는다.

## 6. 자주 나는 문제

| 증상 | 원인 | 해결 |
|---|---|---|
| "classification 폴더가 없어요" | classification 폴더 없음 | 원래 저장소에서 classification/ 복사 |
| "직무 분류에 필요한 패키지(...)가 없어요" | scikit-learn·joblib·pandas 미설치 | `uv add "scikit-learn==1.9.1" joblib pandas` |
| "직무 분류 모델 파일이 없어요" | models 폴더 없음 | 원래 저장소에서 models/ 복사 |
| FileNotFoundError ... job_profiles | 기준 점수 CSV 없음 | data/processed/job_profiles/ 복사 |
| 서버 시작 시 OSError (포트) | 이미 8000번 사용 중 | 기존 서버 Ctrl+C 또는 `--port 8080` |
| 공고 분석 칸에 "서버로 실행해야" 문구 | index.html 을 파일로 직접 엶 | `uv run python frontend/server.py` 로 실행 후 주소로 접속 |

## 7. 알려진 한계

- 흥미·적성·가치관 직무 기준은 잠정값(PENDING)이다.
- 하드스킬 직무 기준은 공고 요구 강도(필수 4·우대 3·언급 2) 기반이라 사용자 숙련도 1~5점과 의미가 다르다.
- 대시보드의 등록 공고 100건은 원문이 없어 제목·기술 목록·경력만으로 분류한다.
- 6개 영역 비교 기준은 공고 한 건이 아니라 판단 직무의 직군 평균 기준 점수다. 공고 요구 경력은 참고로 따로 보여 준다.
