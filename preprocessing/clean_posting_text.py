import sqlite3
import re
import json
import unicodedata

from pathlib import Path
from datetime import datetime
from collections import Counter


# ============================================================
# 1. 기본 설정
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"
BACKUP_DIR = ROOT_DIR / "database" / "backups"
OUTPUT_DIR = ROOT_DIR / "data" / "processed" / "validation"

BACKUP_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S_%f")

BACKUP_PATH = BACKUP_DIR / f"before_text_cleaning_{TIMESTAMP}.db"

REPORT_PATH = OUTPUT_DIR / f"text_cleaning_{TIMESTAMP}.json"

if not DB_PATH.is_file():
    raise FileNotFoundError(DB_PATH)


# ============================================================
# 2. 결측치 확인
# ============================================================

def is_missing(value):

    return value is None or str(value).strip().lower() in {
        "", "none", "null", "nan", "n/a", "[]", "{}"
    }


# ============================================================
# 3. 원문 전처리 함수
# ============================================================

def clean_posting_text(raw_text):

    if is_missing(raw_text):
        return None

    text = str(raw_text)

    # 유니코드 표준화
    text = unicodedata.normalize("NFC", text)

    # 줄바꿈 통일
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # 특수 공백 정리
    text = text.replace("\u00a0", " ")
    text = text.replace("\u3000", " ")

    # 보이지 않는 문자 제거
    text = text.replace("\u200b", "")
    text = text.replace("\ufeff", "")
    text = text.replace("\u00ad", "")

    # 불필요한 제어문자 제거
    # 줄바꿈과 탭은 유지
    text = re.sub(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]",
        "",
        text
    )

    # 연속 공백 및 탭 정리
    text = re.sub(r"[ \t]+", " ", text)

    # 줄 앞뒤 공백 정리
    text = "\n".join(
        line.strip()
        for line in text.split("\n")
    )

    # 과도한 줄바꿈 정리
    text = re.sub(r"\n{3,}", "\n\n", text)

    text = text.strip()

    return text if text else None


# ============================================================
# 4. DB 연결 및 백업
# ============================================================

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

conn.execute("PRAGMA foreign_keys = ON")

with sqlite3.connect(BACKUP_PATH) as backup_conn:
    conn.backup(backup_conn)

print("=" * 70)
print("KnowBoth V2 채용공고 원문 전처리")
print("=" * 70)

print("DB 백업:", BACKUP_PATH)

statistics = Counter()
source_statistics = {}
samples = []

try:

    conn.execute("BEGIN IMMEDIATE")

    rows = conn.execute("""
        SELECT
            posting_id,
            source,
            raw_text,
            clean_text
        FROM job_postings
        ORDER BY posting_id
    """).fetchall()

    total_before = len(rows)

    original_raw = {
        row["posting_id"]: row["raw_text"]
        for row in rows
    }

    # ========================================================
    # 5. 공고별 전처리
    # ========================================================

    for row in rows:

        posting_id = row["posting_id"]
        source = row["source"]
        raw_text = row["raw_text"]
        existing_clean = row["clean_text"]

        counts = source_statistics.setdefault(
            source,
            Counter()
        )

        statistics["total"] += 1
        counts["total"] += 1

        if is_missing(raw_text):

            statistics["missing_raw_text"] += 1
            counts["missing_raw_text"] += 1

            continue

        statistics["raw_text_available"] += 1
        counts["raw_text_available"] += 1

        # 기존 전처리 결과가 있다면 보존

        if not is_missing(existing_clean):

            statistics["already_cleaned"] += 1
            counts["already_cleaned"] += 1

            continue

        cleaned = clean_posting_text(raw_text)

        if cleaned is None:

            statistics["cleaning_failed"] += 1
            counts["cleaning_failed"] += 1

            continue

        conn.execute("""
            UPDATE job_postings
            SET clean_text = ?
            WHERE posting_id = ?
        """, (
            cleaned,
            posting_id
        ))

        statistics["cleaned"] += 1
        counts["cleaned"] += 1

        statistics["original_characters"] += len(raw_text)
        statistics["cleaned_characters"] += len(cleaned)

        if cleaned == raw_text:

            statistics["unchanged_text"] += 1

        else:

            statistics["normalized_text"] += 1

        if len(samples) < 10:

            samples.append({
                "posting_id": posting_id,
                "source": source,
                "original_length": len(raw_text),
                "cleaned_length": len(cleaned),
                "original_sample": raw_text[:500],
                "cleaned_sample": cleaned[:500]
            })

    # ========================================================
    # 6. 최종 검증
    # ========================================================

    final_rows = conn.execute("""
        SELECT
            posting_id,
            raw_text,
            clean_text
        FROM job_postings
    """).fetchall()

    total_after = len(final_rows)

    raw_modified = 0
    remaining_uncleaned = 0
    clean_available = 0

    for row in final_rows:

        posting_id = row["posting_id"]

        if original_raw.get(posting_id) != row["raw_text"]:
            raw_modified += 1

        if not is_missing(row["clean_text"]):
            clean_available += 1

        if (
            not is_missing(row["raw_text"])
            and is_missing(row["clean_text"])
        ):
            remaining_uncleaned += 1

    integrity = [
        row[0]
        for row in conn.execute("PRAGMA integrity_check")
    ]

    foreign_key_errors = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if total_before != total_after:
        raise RuntimeError("공고 수 변경 발생")

    if raw_modified:
        raise RuntimeError("원본 텍스트 변경 발생")

    if remaining_uncleaned:
        raise RuntimeError("전처리되지 않은 원문 존재")

    if integrity != ["ok"]:
        raise RuntimeError("DB 무결성 검사 실패")

    if foreign_key_errors:
        raise RuntimeError("외래키 오류 발생")

    conn.commit()

except Exception:

    conn.rollback()

    print("오류 발생: DB 변경 롤백")

    raise

finally:

    conn.close()


# ============================================================
# 7. 보고서 저장
# ============================================================

report = {
    "created_at": datetime.now().isoformat(),
    "total_before": total_before,
    "total_after": total_after,
    "statistics": dict(statistics),
    "source_statistics": {
        source: dict(counts)
        for source, counts in source_statistics.items()
    },
    "clean_text_available": clean_available,
    "remaining_uncleaned": remaining_uncleaned,
    "raw_text_modified": raw_modified,
    "integrity": integrity,
    "foreign_key_errors": len(foreign_key_errors),
    "samples": samples,
    "backup_path": str(BACKUP_PATH),
    "posting_deleted": False,
    "gemini_api_called": False
}

with open(REPORT_PATH, "w", encoding="utf-8") as file:

    json.dump(
        report,
        file,
        ensure_ascii=False,
        indent=2
    )


# ============================================================
# 8. 결과 출력
# ============================================================

print("\n" + "=" * 70)
print("출처별 전처리 결과")
print("=" * 70)

for source, counts in source_statistics.items():

    print(f"\n[{source}]")

    for key, value in counts.items():
        print(f"{key}: {value:,}건")


print("\n" + "=" * 70)
print("전체 전처리 결과")
print("=" * 70)

print("전체 공고:", total_before)
print("원문 보유:", statistics["raw_text_available"])
print("원문 결측:", statistics["missing_raw_text"])
print("신규 전처리:", statistics["cleaned"])
print("기존 전처리:", statistics["already_cleaned"])
print("텍스트 정규화:", statistics["normalized_text"])
print("내용 동일:", statistics["unchanged_text"])
print("전처리 실패:", statistics["cleaning_failed"])

print(
    "원본 문자 수:",
    statistics["original_characters"]
)

print(
    "전처리 문자 수:",
    statistics["cleaned_characters"]
)


print("\n" + "=" * 70)
print("최종 검증")
print("=" * 70)

print("처리 전 공고:", total_before)
print("처리 후 공고:", total_after)
print("clean_text 보유:", clean_available)
print("미처리 원문:", remaining_uncleaned)
print("원본 변경:", raw_modified)
print("DB 무결성:", integrity)
print("외래키 오류:", len(foreign_key_errors))

print("\n백업 파일:", BACKUP_PATH)
print("결과 보고서:", REPORT_PATH)

print("\n채용공고 원문 전처리 완료")
print("기존 공고 삭제 없음")
print("원본 raw_text 변경 없음")
print("Gemini API 사용 없음")