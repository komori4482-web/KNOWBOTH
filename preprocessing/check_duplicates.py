import sqlite3
import hashlib
import json
import pandas as pd

from pathlib import Path
from datetime import datetime
from collections import Counter


# ==========================================
# 1. 경로 설정
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = ROOT_DIR / "database" / "knowboth_v2.db"

NORMALIZED_DIR = (
    ROOT_DIR / "data" / "processed" / "normalized"
)

OUTPUT_DIR = (
    ROOT_DIR / "data" / "processed" / "duplicates"
)


# ==========================================
# 2. 최근 표준화 결과 불러오기
# ==========================================

def load_normalized_data():

    summaries = list(
        NORMALIZED_DIR.rglob(
            "normalization_summary.json"
        )
    )

    if not summaries:
        raise FileNotFoundError(
            "표준화 결과가 없습니다."
        )

    latest = max(
        summaries,
        key=lambda p: p.stat().st_mtime
    )

    summary = json.loads(
        latest.read_text(encoding="utf-8")
    )

    if summary["error_count"] != 0:
        raise ValueError(
            "표준화 과정에 오류가 있습니다."
        )

    files = sorted(
        latest.parent.glob("*_normalized.csv")
    )

    if not files:
        raise FileNotFoundError(
            "표준화 CSV 파일이 없습니다."
        )

    datasets = []

    for file_path in files:

        df = pd.read_csv(
            file_path,
            encoding="utf-8-sig",
            dtype=str,
            keep_default_na=False
        )

        datasets.append(df)

    result = pd.concat(
        datasets,
        ignore_index=True
    )

    if len(result) != summary["normalized_count"]:
        raise ValueError(
            "표준화 데이터 건수 불일치"
        )

    print(f"표준화 실행 ID: {summary['run_id']}")
    print(f"검사 대상: {len(result):,}행")

    return result, summary["run_id"]


# ==========================================
# 3. 본문 해시 생성
# ==========================================

def create_hash(text):

    text = str(text).strip()

    if not text:
        return None

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


# ==========================================
# 4. 기존 DB 데이터 조회
# ==========================================

def load_existing_postings():

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"DB 파일 없음: {DB_PATH}"
        )

    # 읽기 전용 연결
    conn = sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        df = pd.read_sql_query(
            """
            SELECT
                posting_id,
                source,
                source_job_id,
                raw_text
            FROM job_postings
            """,
            conn
        )

    finally:

        conn.close()

    existing_ids = {}

    existing_hashes = {}

    for _, row in df.iterrows():

        source = row["source"]
        source_job_id = row["source_job_id"]

        raw_text = row["raw_text"]

        if pd.isna(raw_text):
            raw_text = ""

        content_hash = create_hash(raw_text)

        key = (
            str(source),
            str(source_job_id)
        )

        existing_ids[key] = {

            "posting_id": row["posting_id"],

            "content_hash": content_hash

        }

        if content_hash:

            existing_hashes.setdefault(
                content_hash,
                []
            ).append(row["posting_id"])

    print(f"기존 DB 공고: {len(df):,}건")

    return existing_ids, existing_hashes


# ==========================================
# 5. 중복 및 변경 검사
# ==========================================

def check_duplicates(
    df,
    existing_ids,
    existing_hashes
):

    result = df.copy()

    statuses = []

    reasons = []

    matched_ids = []

    content_hashes = []

    for _, row in result.iterrows():

        source = str(row["source"]).strip()

        source_job_id = str(
            row["source_job_id"]
        ).strip()

        raw_text = str(
            row["raw_text"]
        ).strip()

        content_hash = create_hash(raw_text)

        key = (source, source_job_id)

        matched_id = ""

        # 필수 데이터 검사

        if not source or not source_job_id or not raw_text:

            status = "review_required"

            reason = "필수 데이터 누락"

        # 기존 공고 ID 확인

        elif key in existing_ids:

            existing = existing_ids[key]

            matched_id = existing["posting_id"]

            old_hash = existing["content_hash"]

            if old_hash is None:

                status = "review_required"

                reason = "기존 공고 본문 확인 불가"

            elif old_hash == content_hash:

                status = "existing_duplicate"

                reason = "기존 공고 ID 및 본문 동일"

            else:

                status = "changed_posting"

                reason = "기존 공고 ID 동일, 본문 변경"

        # 공고 ID는 다르지만 본문 동일

        elif content_hash in existing_hashes:

            status = "duplicate_candidate"

            reason = "다른 공고 ID에 동일한 본문 존재"

            matched_id = json.dumps(
                existing_hashes[content_hash],
                ensure_ascii=False
            )

        # 기존 DB에 없는 신규 공고

        else:

            status = "new_posting"

            reason = "기존 DB에 동일 공고 없음"

        statuses.append(status)

        reasons.append(reason)

        matched_ids.append(matched_id)

        content_hashes.append(content_hash)

    result["duplicate_status"] = statuses

    result["duplicate_reason"] = reasons

    result["matched_posting_id"] = matched_ids

    result["content_hash"] = content_hashes

    return result


# ==========================================
# 6. 신규 파일 내부 중복 검사
# ==========================================

def check_batch_duplicates(df):

    result = df.copy()

    result["batch_status"] = "unique"

    # 동일 출처, ID, 본문 조합 확인

    duplicate_mask = result.duplicated(

        subset=[
            "source",
            "source_job_id",
            "content_hash"
        ],

        keep=False

    )

    result.loc[
        duplicate_mask,
        "batch_status"
    ] = "same_posting_group"

    # 동일 ID에 서로 다른 본문이 있는 경우

    hash_counts = result.groupby(
        ["source", "source_job_id"]
    )["content_hash"].transform("nunique")

    result.loc[
        hash_counts > 1,
        "batch_status"
    ] = "conflicting_content"

    # 다른 ID에 동일 본문이 존재하는 경우

    posting_keys = list(zip(
        result["source"],
        result["source_job_id"]
    ))

    hash_groups = {}

    for key, content_hash in zip(
        posting_keys,
        result["content_hash"]
    ):

        if content_hash:

            hash_groups.setdefault(
                content_hash,
                set()
            ).add(key)

    cross_id_mask = result["content_hash"].map(
        lambda h: len(hash_groups.get(h, set())) > 1
    )

    result["batch_cross_id_duplicate"] = (
        cross_id_mask
    )

    return result


# ==========================================
# 7. 검사 결과 저장
# ==========================================

def save_results(df, normalization_run_id):

    run_id = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output_dir = OUTPUT_DIR / run_id

    output_dir.mkdir(
        parents=True,
        exist_ok=False
    )

    # 전체 검사 결과

    df.to_csv(

        output_dir / "duplicate_check_results.csv",

        index=False,

        encoding="utf-8-sig"

    )

    status_names = {

        "existing_duplicate": "기존 중복 공고",

        "changed_posting": "변경 공고",

        "duplicate_candidate": "중복 후보",

        "new_posting": "신규 공고",

        "review_required": "검토 대상"

    }

    counts = Counter(
        df["duplicate_status"]
    )

    print("\n" + "=" * 60)

    print("기존 DB 중복 검사 결과")

    print("=" * 60)

    for status, name in status_names.items():

        subset = df[
            df["duplicate_status"] == status
        ]

        subset.to_csv(

            output_dir / f"{status}.csv",

            index=False,

            encoding="utf-8-sig"

        )

        print(f"{name}: {len(subset):,}행")

    batch_counts = Counter(
        df["batch_status"]
    )

    print("\n[파일 내부 중복 검사]")

    print(
        "동일 공고 그룹 포함 행: "
        f"{batch_counts['same_posting_group']:,}행"
    )

    print(
        "동일 ID 본문 충돌 행: "
        f"{batch_counts['conflicting_content']:,}행"
    )

    print(
        "다른 ID 동일 본문 행: "
        f"{df['batch_cross_id_duplicate'].sum():,}행"
    )

    unique_postings = len(

        df[
            ["source", "source_job_id"]
        ].drop_duplicates()

    )

    print(f"\n전체 데이터 행: {len(df):,}행")

    print(f"출처별 고유 공고 ID: {unique_postings:,}개")

    # 건수 검증

    if sum(counts.values()) != len(df):

        raise ValueError(
            "중복 검사 전후 건수 불일치"
        )

    summary = {

        "run_id": run_id,

        "normalization_run_id": normalization_run_id,

        "total_rows": len(df),

        "unique_posting_ids": unique_postings,

        "status_counts": dict(counts),

        "batch_status_counts": dict(batch_counts),

        "batch_cross_id_duplicate_count": int(
            df["batch_cross_id_duplicate"].sum()
        ),

        "database_modified": False,

        "rows_deleted": 0

    }

    with open(

        output_dir / "duplicate_summary.json",

        "w",

        encoding="utf-8"

    ) as f:

        json.dump(

            summary,

            f,

            ensure_ascii=False,

            indent=4

        )

    print(f"\n결과 저장 경로: {output_dir}")

    print("원본 파일 변경 없음")

    print("기존 데이터베이스 변경 없음")

    print("데이터 삭제 없음")

    print("중복 검사 완료")


# ==========================================
# 8. 전체 실행
# ==========================================

def main():

    print("=" * 60)

    print("KnowBoth V2 신규 데이터 중복 검사")

    print("=" * 60)

    df, normalization_run_id = (
        load_normalized_data()
    )

    existing_ids, existing_hashes = (
        load_existing_postings()
    )

    result = check_duplicates(

        df,

        existing_ids,

        existing_hashes

    )

    result = check_batch_duplicates(result)

    save_results(

        result,

        normalization_run_id

    )


if __name__ == "__main__":

    main()