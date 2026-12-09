import sys
import json
import time
import sqlite3
import hashlib

from pathlib import Path
from datetime import datetime


# ============================================================
# 1. 프로젝트 경로 및 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT_DIR))

from extraction.posting_extractor import analyze_posting, analyze_postings_batch, BatchFormatError
from extraction.result_validator import validate_result


DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"

OUTPUT_DIR = (
    ROOT_DIR / "data" / "processed" / "market_analysis"
)

PILOT_DIR = (
    ROOT_DIR / "data" / "processed" / "market_analysis_test"
)

ANALYSIS_DIR = OUTPUT_DIR / "analyses"

SUMMARY_PATH = OUTPUT_DIR / "summary.json"

FAILED_PATH = OUTPUT_DIR / "failed_postings.json"

# 기존 분석 결과와 호환되는 버전 유지
VERSION = "1.0.0"

# 실행 코드 버전
RUNNER_VERSION = "1.4.0"
BATCH_SIZE = 5
MAX_BATCH_CHARS = 18000


# API 요청 최소 간격
REQUEST_INTERVAL = 15

# 최초 요청 실패 후 최대 재시도 횟수
MAX_RETRIES = 2

# 재시도 대기 시간
RETRY_DELAY = 30


# ============================================================
# 2. 공통 함수
# ============================================================

def now():

    return datetime.now().isoformat(timespec="seconds")


def get_db_hash():

    return hashlib.sha256(
        DB_PATH.read_bytes()
    ).hexdigest()


def save_json(path, data):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_path = path.with_suffix(".tmp")

    with temp_path.open("w", encoding="utf-8") as f:

        json.dump(
            data,
            f,
            ensure_ascii=False,
            indent=2,
            allow_nan=False
        )

    temp_path.replace(path)


def load_json(path):

    with path.open(encoding="utf-8") as f:

        return json.load(f)


# ============================================================
# 3. 분석 대상 조회
# ============================================================

def load_postings():

    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    conn.row_factory = sqlite3.Row

    try:

        rows = conn.execute("""
            SELECT
                p.posting_id,
                p.title,
                p.source,
                p.raw_text,
                p.content_hash,

                (
                    SELECT GROUP_CONCAT(m.job_id)
                    FROM posting_job_matrix m
                    WHERE m.posting_id = p.posting_id
                ) AS job_ids

            FROM job_postings p

            WHERE p.raw_text IS NOT NULL
              AND LENGTH(TRIM(p.raw_text)) > 0

            ORDER BY p.posting_id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:

        conn.close()


# ============================================================
# 4. 원문 해시 기준 그룹화
# ============================================================

def group_postings(postings):

    groups = {}

    for posting in postings:

        raw_text = posting["raw_text"]

        content_hash = hashlib.sha256(
            raw_text.strip().encode("utf-8")
        ).hexdigest()

        if posting["content_hash"] != content_hash:

            raise ValueError(
                "원문 해시 불일치: "
                + posting["posting_id"]
            )

        if content_hash not in groups:

            groups[content_hash] = []

        groups[content_hash].append(posting)

    return groups


def get_related_postings(postings):

    return [
        {
            "posting_id": p["posting_id"],
            "title": p["title"],
            "source": p["source"],
            "job_ids": (
                p["job_ids"].split(",")
                if p["job_ids"]
                else []
            )
        }
        for p in postings
    ]


# ============================================================
# 5. 기존 분석 결과 검증
# ============================================================

def valid_cached_result(result, content_hash):

    if not isinstance(result, dict):

        return False

    if result.get("content_hash") != content_hash:

        return False

    raw_text = result.get("raw_text")

    if not isinstance(raw_text, str):

        return False

    actual_hash = hashlib.sha256(
        raw_text.strip().encode("utf-8")
    ).hexdigest()

    if actual_hash != content_hash:

        return False

    analysis = result.get("analysis")

    if not isinstance(analysis, dict):

        return False

    if not isinstance(analysis.get("skills"), list):

        return False

    if not isinstance(analysis.get("job_tasks"), list):

        return False

    return True


# ============================================================
# 6. 기존 샘플 분석 결과 가져오기
# ============================================================

def import_pilot_results(groups):

    imported_count = 0

    if not PILOT_DIR.exists():

        return imported_count

    for path in sorted(PILOT_DIR.glob("JOB-*.json")):

        result = load_json(path)

        content_hash = result.get("content_hash")

        if content_hash not in groups:

            continue

        if result.get("test_version") != "pilot_v1":

            continue

        if not valid_cached_result(
            result,
            content_hash
        ):

            continue

        output_path = (
            ANALYSIS_DIR / f"{content_hash}.json"
        )

        if output_path.exists():

            continue

        result["market_analysis_version"] = VERSION

        result["related_postings"] = (
            get_related_postings(
                groups[content_hash]
            )
        )

        result["reused_from_pilot"] = True

        result["database_modified"] = False

        result["is_confirmed"] = False

        result["imported_at"] = now()

        save_json(output_path, result)

        imported_count += 1

    return imported_count


# ============================================================
# 7. 완료된 분석 결과 확인
# ============================================================

def get_completed_hashes(groups):

    completed = set()

    for content_hash in groups:

        path = ANALYSIS_DIR / f"{content_hash}.json"

        if not path.exists():

            continue

        result = load_json(path)

        if not valid_cached_result(
            result,
            content_hash
        ):

            raise ValueError(
                "저장된 분석 결과 검증 실패: "
                + path.name
            )

        if result.get(
            "market_analysis_version"
        ) != VERSION:

            raise ValueError(
                "분석 버전 불일치: "
                + path.name
            )

        completed.add(content_hash)

    return completed


# ============================================================
# 8. API 오류 유형 확인
# ============================================================

def get_error_code(error):

    code = getattr(error, "code", None)

    if code is None:

        code = getattr(error, "status_code", None)

    if code is None:

        response = getattr(error, "response", None)

        if response is not None:

            code = getattr(
                response,
                "status_code",
                None
            )

    try:

        return int(code)

    except (TypeError, ValueError):

        return None


def is_quota_error(error):

    code = get_error_code(error)

    message = str(error).lower()

    return (
        code == 429
        or "resource_exhausted" in message
        or "quota exceeded" in message
        or "rate limit" in message
    )


def is_retryable_error(error):

    if is_quota_error(error):

        return False

    code = get_error_code(error)

    # HTTP 서버 오류
    if code in {500, 502, 503, 504}:

        return True

    # 인증 및 잘못된 요청 오류는 재시도하지 않음
    if code is not None and 400 <= code < 500:

        return False

    return type(error).__name__ in {
        "ServerError",
        "JSONDecodeError",
        "TimeoutError",
        "ReadTimeout",
        "ConnectTimeout",
        "ConnectionError",
        "ConnectError",
        "RemoteProtocolError"
    }


def print_error(error):

    print("오류 유형:", type(error).__name__)

    code = get_error_code(error)

    if code is not None:

        print("HTTP 오류 코드:", code)

    if isinstance(error, json.JSONDecodeError):

        print("JSON 오류 위치:", error.pos)
        print("JSON 오류 내용:", error.msg)


# ============================================================
# 9. 자동 재시도 기능
# ============================================================


def call_with_quota_retry(func, on_attempt, *args):
    for quota_attempt in range(3):
        on_attempt()

        try:
            return func(*args)

        except Exception as error:
            if not is_quota_error(error):
                raise

            message = str(error).lower()
            details = str(getattr(error, "details", "")).lower()
            message += " " + details

            daily_limit = any(
                marker in message
                for marker in (
                    "perday",
                    "per_day",
                    "per day",
                    "daily limit",
                    "daily quota",
                    "requests/day",
                    "tokens/day"
                )
            )

            if daily_limit:
                print("[QUOTA] Daily limit reached.")
                raise

            if quota_attempt >= 2:
                print("[QUOTA] Retry limit reached.")
                raise

            wait = 65 * (quota_attempt + 1)

            print(
                f"[QUOTA] HTTP 429: waiting {wait}s "
                f"({quota_attempt + 1}/2)"
            )

            time.sleep(wait)


def analyze_with_retry(raw_text, on_attempt):

    for attempt in range(MAX_RETRIES + 1):

        try:

            # 모든 요청과 재시도에 요청 간격 적용
            extracted = call_with_quota_retry(
                analyze_posting, on_attempt, raw_text
            )

            validated = validate_result(extracted)

            return extracted, validated

        except Exception as error:

            # API 한도 초과는 즉시 중단
            if is_quota_error(error):

                raise

            # 재시도 대상이 아닌 오류는 즉시 중단
            if not is_retryable_error(error):

                raise

            print_error(error)

            # 최대 재시도 횟수 초과
            if attempt >= MAX_RETRIES:

                raise

            print(
                f"{RETRY_DELAY}초 후 재시도 "
                f"({attempt + 1}/{MAX_RETRIES})"
            )

            time.sleep(RETRY_DELAY)


# ============================================================
# 10. 실패 공고 관리
# ============================================================

def load_failed_postings():

    if not FAILED_PATH.exists():

        return {}

    failures = load_json(FAILED_PATH)

    if not isinstance(failures, dict):

        raise ValueError(
            "실패 공고 목록의 형식이 잘못되었습니다."
        )

    return failures


def save_failed_posting(posting, error):

    failures = load_failed_postings()

    content_hash = posting["content_hash"]

    previous = failures.get(content_hash, {})

    failures[content_hash] = {

        "posting_id": posting["posting_id"],

        "title": posting["title"],

        "source": posting["source"],

        "content_hash": content_hash,

        "error_type": type(error).__name__,

        "error_code": get_error_code(error),

        "failure_count": (
            previous.get("failure_count", 0) + 1
        ),

        "failed_at": now()
    }

    save_json(FAILED_PATH, failures)


def remove_failed_posting(content_hash):

    failures = load_failed_postings()

    if content_hash in failures:

        del failures[content_hash]

        save_json(FAILED_PATH, failures)


def get_failed_count(groups, completed):

    failures = load_failed_postings()

    return sum(
        1
        for content_hash in failures
        if content_hash in groups
        and content_hash not in completed
    )


# ============================================================
# 11. 전체 진행 현황 저장
# ============================================================

def save_summary(
    groups,
    completed,
    run_attempts,
    run_success,
    run_tokens,
    status,
    error_type=None,
    error_code=None,
    current_posting_id=None
):

    total_postings = sum(
        len(group)
        for group in groups.values()
    )

    completed_postings = sum(
        len(groups[content_hash])
        for content_hash in completed
    )

    summary = {

        "version": VERSION,

        "runner_version": RUNNER_VERSION,

        "status": status,

        "total_postings": total_postings,

        "unique_contents": len(groups),

        "duplicate_contents": (
            total_postings - len(groups)
        ),

        "completed_unique_contents": len(completed),

        "completed_postings": completed_postings,

        "remaining_unique_contents": (
            len(groups) - len(completed)
        ),

        "failed_unique_contents": get_failed_count(
            groups,
            completed
        ),

        "progress_percent": round(
            len(completed) / max(len(groups), 1) * 100,
            2
        ),

        "current_run_api_attempts": run_attempts,

        "current_run_success": run_success,

        "current_run_tokens": run_tokens,

        "error_type": error_type,

        "error_code": error_code,

        "current_posting_id": current_posting_id,

        "updated_at": now(),

        "database_modified": False,

        "is_confirmed": False
    }

    save_json(SUMMARY_PATH, summary)

    return summary


# ============================================================
# 12. 전체 분석 실행
# ============================================================

def run_market_analysis():

    print("=" * 65)
    print("KnowBoth V2 전체 채용공고 자동 분석")
    print("실행 버전:", RUNNER_VERSION)
    print("=" * 65)

    if not DB_PATH.exists():

        raise FileNotFoundError(
            "데이터베이스를 찾을 수 없습니다."
        )

    before_hash = get_db_hash()

    postings = load_postings()

    groups = group_postings(postings)

    ANALYSIS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    imported = import_pilot_results(groups)

    completed = get_completed_hashes(groups)

    total = len(groups)

    print("원문 보유 공고:", len(postings))
    print("고유 원문:", total)
    print("중복 원문:", len(postings) - total)
    print("가져온 샘플 결과:", imported)
    print("기존 분석 완료:", len(completed))
    print("남은 분석 대상:", total - len(completed))

    print(
        "기존 실패 공고:",
        get_failed_count(groups, completed)
    )

    print("\n실행당 자체 요청 제한: 없음 (API 한도 기반 중단)")
    print("최대 묶음 크기:", BATCH_SIZE)
    print("API 요청 최소 간격:", REQUEST_INTERVAL, "초")
    print("최대 재시도:", MAX_RETRIES, "회")
    print("재시도 대기 시간:", RETRY_DELAY, "초")
    print("API 429: retry after 65s / 130s")
    print("반복 실패 시: 실패 목록 저장 후 계속")
    print("재실행 시: 이어서 분석")
    print("실제 DB 변경: 없음")

    if len(completed) == total:

        print("\n모든 원문 분석이 완료되었습니다.")
        return

    answer = input(
        "\n전체 분석을 시작하시겠습니까? (y/n): "
    ).strip().lower()

    if answer != "y":

        print("분석을 취소했습니다.")
        return

    ledger_path = OUTPUT_DIR / "batch_request_ledger.json"
    ledger = load_json(ledger_path) if ledger_path.exists() else []
    if not isinstance(ledger, list):
        raise ValueError("API 호출 기록 파일 오류")
    run_attempts = 0

    run_success = 0

    run_tokens = 0

    status = "running"

    error_type = None

    error_code = None

    current_posting_id = None

    last_request_started = None

    # --------------------------------------------------------
    # API 요청 횟수 및 요청 간격 관리
    # --------------------------------------------------------

    def count_attempt():

        nonlocal run_attempts
        nonlocal last_request_started

        ledger[:] = [t for t in ledger if time.time() - t < 86400]

        if last_request_started is not None:

            elapsed = (
                time.monotonic()
                - last_request_started
            )

            remaining = (
                REQUEST_INTERVAL - elapsed
            )

            if remaining > 0:

                time.sleep(remaining)

        last_request_started = time.monotonic()

        ledger.append(time.time())
        save_json(ledger_path, ledger)
        run_attempts += 1

        print(
            "Gemini 분석 요청:",
            run_attempts
        )

    # --------------------------------------------------------
    # 전체 공고 순차 분석
    # --------------------------------------------------------

    try:

        pending = [(h, r) for h, r in groups.items() if h not in completed]
        prefetched = {}
        for index, (content_hash, related) in enumerate(pending):

            # 완료된 원문은 다시 분석하지 않음
            if content_hash in completed:

                continue

            posting = related[0]

            raw_text = posting["raw_text"]

            current_posting_id = posting["posting_id"]

            print("\n" + "=" * 65)

            print(
                f"전체 완료: {len(completed)}/{total}"
            )

            print("공고 ID:", current_posting_id)
            print("제목:", posting["title"])
            print("연결된 공고:", len(related))
            print("원문 길이:", len(raw_text))

            # ------------------------------------------------
            # Gemini 분석 및 자동 재시도
            # ------------------------------------------------

            try:

                if content_hash not in prefetched:
                    batch = []
                    chars = 0
                    for h, r in pending[index:index + BATCH_SIZE]:
                        t = r[0]["raw_text"]
                        if batch and chars + len(t) > MAX_BATCH_CHARS:
                            break
                        batch.append((h, t))
                        chars += len(t)
                    if len(batch) > 1:
                        for attempt in range(MAX_RETRIES + 1):
                            try:
                                outputs = call_with_quota_retry(
                                    analyze_postings_batch,
                                    count_attempt,
                                    [t for _, t in batch]
                                )
                                prefetched.update({h: (x, validate_result(x)) for (h, _), x in zip(batch, outputs)})
                                break
                            except (BatchFormatError, json.JSONDecodeError, ValueError) as error:
                                print("묶음 형식 오류: 단건 분석으로 전환", error)
                                break
                            except Exception as error:
                                if not is_retryable_error(error):
                                    raise
                                if attempt == MAX_RETRIES:
                                    break
                                time.sleep(RETRY_DELAY)
                if content_hash in prefetched:
                    extracted, validated = prefetched.pop(content_hash)
                else:
                    extracted, validated = analyze_with_retry(raw_text, count_attempt)

            except Exception as error:

                # API 한도 초과는 전체 중단
                if is_quota_error(error):

                    raise

                # 인증 오류 등은 전체 중단
                if not is_retryable_error(error):

                    raise

                # 재시도까지 실패한 공고는 별도 저장
                save_failed_posting(
                    posting,
                    error
                )

                print("최대 재시도 횟수 초과")
                print("실패 공고 목록에 저장했습니다.")
                print("다음 공고 분석을 진행합니다.")

                save_summary(
                    groups,
                    completed,
                    run_attempts,
                    run_success,
                    run_tokens,
                    "running",
                    type(error).__name__,
                    get_error_code(error),
                    current_posting_id
                )

                continue

            # ------------------------------------------------
            # 토큰 사용량 기록
            # ------------------------------------------------

            token_usage = (
                extracted.get("token_usage") or {}
            )

            run_tokens += int(
                token_usage.get("total_tokens") or 0
            )

            # ------------------------------------------------
            # 분석 결과 구성
            # ------------------------------------------------

            result = {

                "market_analysis_version": VERSION,

                "runner_version": RUNNER_VERSION,

                "posting_id": posting["posting_id"],

                "title": posting["title"],

                "source": posting["source"],

                "content_hash": content_hash,

                "raw_text": raw_text,

                "related_postings": (
                    get_related_postings(related)
                ),

                "token_usage": token_usage,

                "llm_model": extracted.get("llm_model"),

                "prompt_version": extracted.get(
                    "prompt_version"
                ),

                "analysis": validated,

                "reused_from_pilot": False,

                "database_modified": False,

                "is_confirmed": False,

                "analyzed_at": now()
            }

            output_path = (
                ANALYSIS_DIR / f"{content_hash}.json"
            )

            # ------------------------------------------------
            # 분석 결과 즉시 저장
            # ------------------------------------------------

            save_json(output_path, result)

            completed.add(content_hash)

            run_success += 1

            # 기존 실패 공고가 성공하면 실패 목록에서 제거
            remove_failed_posting(content_hash)

            summary = save_summary(
                groups,
                completed,
                run_attempts,
                run_success,
                run_tokens,
                "running",
                current_posting_id=current_posting_id
            )

            # ------------------------------------------------
            # 분석 결과 출력
            # ------------------------------------------------

            skills = validated.get("skills", [])

            tasks = validated.get("job_tasks", [])

            links = sum(
                len(task.get("competencies", []))
                for task in tasks
            )

            unmapped_tasks = sum(
                1
                for task in tasks
                if not task.get("competencies")
            )

            print("\n[분석 결과]")

            print("추출 기술:", len(skills))
            print("직무행동:", len(tasks))
            print("역량 연결:", links)
            print("역량 미연결 직무행동:", unmapped_tasks)

            print(
                "사용 토큰:",
                token_usage.get("total_tokens")
            )

            print(
                "전체 진행률:",
                summary["progress_percent"],
                "%"
            )

            print(
                "이번 실행 누적 토큰:",
                run_tokens
            )

            print(
                "현재 실패 공고:",
                summary["failed_unique_contents"]
            )

            print("JSON 저장 완료")

        # ----------------------------------------------------
        # 전체 완료 여부 확인
        # ----------------------------------------------------

        if len(completed) == total:

            status = "completed"

        else:

            status = "completed_with_failures"

    # ========================================================
    # 13. 프로그램 종료 및 오류 처리
    # ========================================================

    except KeyboardInterrupt:

        status = "user_stopped"

        print("\n사용자가 분석을 중단했습니다.")

    except Exception as error:

        error_type = type(error).__name__

        error_code = get_error_code(error)

        if is_quota_error(error):

            status = "quota_exceeded"

            print("\n" + "=" * 65)

            print("Gemini API 사용 한도 도달")

            print_error(error)

            print("자동으로 분석을 중단합니다.")
            print("과금 여부는 Google Cloud 프로젝트의 결제 설정에 따릅니다.")
            print("한도 초기화 후 다시 실행해 주세요.")

        else:

            status = "error"

            print("\n분석 중 오류 발생")

            print_error(error)

            print("추가 API 호출 없이 중단합니다.")

    finally:

        # ----------------------------------------------------
        # 최종 진행 현황 저장
        # ----------------------------------------------------

        summary = save_summary(
            groups,
            completed,
            run_attempts,
            run_success,
            run_tokens,
            status,
            error_type,
            error_code,
            current_posting_id
        )

        after_hash = get_db_hash()

        print("\n" + "=" * 65)
        print("최종 진행 현황")
        print("=" * 65)

        print("종료 상태:", status)
        print("전체 고유 원문:", total)
        print("전체 분석 완료:", len(completed))
        print("남은 원문:", total - len(completed))

        print(
            "실패 공고:",
            summary["failed_unique_contents"]
        )

        print("이번 실행 API 시도:", run_attempts)
        print("이번 실행 분석 성공:", run_success)
        print("이번 실행 확인된 사용 토큰:", run_tokens)

        print(
            "전체 진행률:",
            summary["progress_percent"],
            "%"
        )

        print(
            "결과 저장 위치:",
            ANALYSIS_DIR
        )

        print(
            "진행 현황 파일:",
            SUMMARY_PATH
        )

        print(
            "실패 공고 파일:",
            FAILED_PATH
        )

        # ----------------------------------------------------
        # 실제 DB 변경 여부 확인
        # ----------------------------------------------------

        if before_hash != after_hash:

            raise RuntimeError(
                "실행 중 DB 파일 변경이 감지되었습니다."
            )

        print("실제 DB 변경 없음")

        # ----------------------------------------------------
        # 종료 상태별 안내
        # ----------------------------------------------------

        if status == "completed":

            print("\n전체 분석 완료")

        elif status == "completed_with_failures":

            print("\n전체 순회 완료")
            print("일부 실패 공고가 남아 있습니다.")
            print("재실행하면 미완료 공고를 분석합니다.")

        else:

            print("\n완료된 분석 결과는 보존됩니다.")

            print(
                "동일한 명령어를 실행하면 "
                "남은 공고부터 분석합니다."
            )


# ============================================================
# 14. 프로그램 실행
# ============================================================

if __name__ == "__main__":

    run_market_analysis()

