import sqlite3
import shutil
import hashlib
import json
import zipfile

from pathlib import Path
from datetime import datetime
from tempfile import TemporaryDirectory


# ==================================================
# 1. 기본 경로 설정
# ==================================================

ROOT = Path(__file__).resolve().parents[1]

DB_PATH = ROOT / "database" / "knowboth_v2.db"

STAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

PACKAGE_NAME = f"KnowBoth_V2_Team_A_{STAMP}"

OUTPUT_DIR = ROOT.parent / "KnowBoth_V2_전달용"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

ZIP_PATH = OUTPUT_DIR / f"{PACKAGE_NAME}.zip"


# ==================================================
# 2. 전달 대상 파일 및 폴더
# ==================================================

REQUIRED_FILES = [
    "README.md",
    ".gitignore",
    "database/schema.sql",
    "database/knowboth_v2.db",
    "docs/design_decisions.md",
    "docs/known_issues.md",
    "docs/database_guide.md",
    "docs/algorithm_guide.md",
    "config/algorithm_config.json",
    "validate_all_data.py",
    "models/tuned_20261204_161818_409579/job_classifier.joblib",
    "models/tuned_20261204_161818_409579/model_metrics.json",
]

INCLUDE_DIRS = [
    "classification",
    "config",
    "database",
    "docs",
    "extraction",
    "models",
    "pipeline",
    "preprocessing",
    "services",
    "data/raw",
    "data/incoming",
    "data/processed/full_analysis",
    "data/processed/job_profiles",
    "data/processed/validation",
]

EMPTY_DIRS = [
    "data/processing",
    "data/archive",
    "data/failed",
    "data/review",
    "data/processed/ingestion",
]

EXCLUDE_DIRS = {
    "__pycache__",
    ".git",
    ".venv",
    "venv",
    ".vscode",
    "backup",
    "backups",
    "tests",
    "test",
    ".pytest_cache",
}

EXCLUDE_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".bak",
    ".tmp",
    ".zip",
    ".log",
    ".db",
    ".sqlite",
    ".sqlite3",
}

EXCLUDE_FILES = {
    ".env",
    "credentials.json",
    "secrets.json",
    "api_key.txt",
    "export_team_package.py",
}


# ==================================================
# 3. 필수 파일 확인
# ==================================================

print("=" * 70)
print("KnowBoth V2 팀원 전달용 패키지 제작")
print("=" * 70)

missing = []

for relative_path in REQUIRED_FILES:
    path = ROOT / relative_path

    if not path.is_file() or path.stat().st_size == 0:
        missing.append(relative_path)

if missing:
    print("\n[필수 파일 누락 또는 빈 파일]")

    for path in missing:
        print(f" - {path}")

    raise SystemExit(1)

print("\n필수 파일 확인 완료")


# ==================================================
# 4. 파일 제외 조건
# ==================================================

def should_exclude(path):

    relative = path.relative_to(ROOT)

    if any(part.lower() in EXCLUDE_DIRS
           for part in relative.parts):
        return True

    name = path.name.lower()

    if name in EXCLUDE_FILES:
        return True

    if name.startswith(".env"):
        return True

    if name.startswith("test_"):
        return True

    if "_test_" in name:
        return True

    if name.endswith("_test.py"):
        return True

    if path.suffix.lower() in EXCLUDE_SUFFIXES:
        return True

    if name.endswith(("-wal", "-shm", "-journal")):
        return True

    return False


# ==================================================
# 5. 파일 복사 함수
# ==================================================

def copy_project_file(source, package_root):

    relative = source.relative_to(ROOT)

    destination = package_root / relative

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    shutil.copy2(source, destination)


# ==================================================
# 6. SHA256 계산
# ==================================================

def calculate_sha256(path):

    sha256 = hashlib.sha256()

    with path.open("rb") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):
            sha256.update(chunk)

    return sha256.hexdigest()


# ==================================================
# 7. 패키지 제작
# ==================================================

with TemporaryDirectory() as temp:

    package_root = Path(temp) / PACKAGE_NAME

    package_root.mkdir()

    print("\n[1/5] 프로젝트 파일 복사")

    for relative_path in INCLUDE_DIRS:

        source_dir = ROOT / relative_path

        if not source_dir.exists():
            continue

        for source in source_dir.rglob("*"):

            if not source.is_file():
                continue

            if source.is_symlink():
                continue

            if should_exclude(source):
                continue

            copy_project_file(
                source,
                package_root
            )

    for filename in [
        "README.md",
        ".gitignore",
        "validate_all_data.py",
    ]:

        copy_project_file(
            ROOT / filename,
            package_root
        )

    for relative_path in EMPTY_DIRS:

        (package_root / relative_path).mkdir(
            parents=True,
            exist_ok=True
        )

    print("프로젝트 파일 복사 완료")


    # ==============================================
    # 8. SQLite DB 안전 복사
    # ==============================================

    print("\n[2/5] 최종 데이터베이스 복사")

    target_db = (
        package_root
        / "database"
        / "knowboth_v2.db"
    )

    target_db.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    source_conn = sqlite3.connect(
        DB_PATH.resolve().as_uri() + "?mode=ro",
        uri=True
    )

    target_conn = sqlite3.connect(target_db)

    try:

        source_conn.backup(target_conn)

    finally:

        target_conn.close()
        source_conn.close()

    print("데이터베이스 복사 완료")
    print("원본 데이터베이스 변경 없음")


    # ==============================================
    # 9. 전달용 DB 기본 확인
    # ==============================================

    print("\n[3/5] 전달용 데이터베이스 확인")

    conn = sqlite3.connect(
        target_db.resolve().as_uri() + "?mode=ro",
        uri=True
    )

    expected_counts = {
        "jobs": 5,
        "job_postings": 2853,
        "posting_job_matrix": 3391,
        "skills": 245,
        "competencies": 10,
        "posting_analysis_results": 2853,
        "posting_analysis_reviews": 2853,
        "candidate_postings": 3391,
        "candidate_job_tasks": 11195,
        "candidate_task_competency": 22065,
        "candidate_posting_competencies": 11151,
        "candidate_posting_skills": 30909,
        "candidate_job_competency_profiles": 50,
        "candidate_job_soft_skill_profiles": 5,
        "candidate_job_skill_profiles": 510,
        "candidate_job_skill_group_profiles": 45,
        "candidate_job_career_profiles": 5,
        "candidate_job_career_distribution": 30,
        "candidate_job_recommendation_profiles": 5,
        "candidate_job_analysis_coverage": 5,
    }

    user_tables = [
        "users",
        "user_assessment_responses",
        "user_dimension_scores",
        "user_subdimension_scores",
        "user_skill_matrix",
        "user_career_profiles",
        "user_competency_scores",
        "matching_results",
        "user_job_postings",
        "user_posting_analysis",
        "user_posting_skills",
        "user_posting_tasks",
        "user_posting_competencies",
        "user_posting_comparisons",
    ]

    actual_counts = {}

    try:

        integrity = conn.execute(
            "PRAGMA integrity_check"
        ).fetchall()

        foreign_key_errors = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        table_count = conn.execute(
            """
            SELECT COUNT(*)
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            """
        ).fetchone()[0]

        if integrity != [("ok",)]:
            raise RuntimeError("DB 무결성 오류")

        if foreign_key_errors:
            raise RuntimeError("외래키 오류")

        if table_count != 50:
            raise RuntimeError(
                f"테이블 수 불일치: {table_count}"
            )

        for table, expected in expected_counts.items():

            actual = conn.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]

            actual_counts[table] = actual

            if actual != expected:
                raise RuntimeError(
                    f"{table}: 예상 {expected}, 실제 {actual}"
                )

        for table in user_tables:

            count = conn.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]

            if count != 0:
                raise RuntimeError(
                    f"사용자 데이터 존재: {table}"
                )

        print(f"전체 테이블: {table_count}")
        print("DB 무결성: 정상")
        print("외래키 오류: 0건")
        print("사용자 데이터: 0건")
        print("핵심 데이터 건수: 일치")

    finally:

        conn.close()


    # ==============================================
    # 10. 패키지 구성 기록
    # ==============================================

    print("\n[4/5] 패키지 구성 기록 생성")

    manifest = {
        "project": "KnowBoth V2",
        "developer": "박구열",
        "role": "Team Member A",
        "created_at": datetime.now().isoformat(),
        "database_tables": table_count,
        "database_integrity": "ok",
        "foreign_key_errors": 0,
        "user_data_count": 0,
        "table_counts": actual_counts,
        "analysis_status": "pending",
        "analysis_method": "rule_based",
        "gemini_api_used_for_export": False,
        "files": [],
    }

    for path in sorted(package_root.rglob("*")):

        if not path.is_file():
            continue

        manifest["files"].append({
            "path": path.relative_to(
                package_root
            ).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": calculate_sha256(path),
        })

    manifest["file_count"] = len(
        manifest["files"]
    )

    manifest_path = (
        package_root / "package_manifest.json"
    )

    manifest_path.write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print(
        f"전달 파일 수: "
        f"{manifest['file_count'] + 1}"
    )


    # ==============================================
    # 11. ZIP 압축
    # ==============================================

    print("\n[5/5] ZIP 압축 파일 생성")

    try:

        with zipfile.ZipFile(
            ZIP_PATH,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6
        ) as zip_file:

            for path in sorted(
                package_root.rglob("*")
            ):

                archive_name = (
                    Path(PACKAGE_NAME)
                    / path.relative_to(package_root)
                ).as_posix()

                if path.is_file():

                    zip_file.write(
                        path,
                        archive_name
                    )

                elif path.is_dir():

                    zip_file.write(
                        path,
                        archive_name + "/"
                    )

        with zipfile.ZipFile(
            ZIP_PATH,
            mode="r"
        ) as zip_file:

            damaged_file = zip_file.testzip()

            if damaged_file is not None:
                raise RuntimeError(
                    f"압축 파일 오류: {damaged_file}"
                )

    except Exception:

        ZIP_PATH.unlink(missing_ok=True)
        raise


# ==================================================
# 12. 최종 결과
# ==================================================

size_mb = ZIP_PATH.stat().st_size / (1024 ** 2)

print("\n" + "=" * 70)
print("KnowBoth V2 팀원 전달용 패키지 제작 완료")
print("=" * 70)

print(f"\n파일명: {ZIP_PATH.name}")
print(f"저장 위치: {ZIP_PATH}")
print(f"압축 크기: {size_mb:.2f} MB")

print("\n[최종 결과]")
print("DB 복사 완료")
print("분석 데이터 포함")
print("최종 모델 포함")
print("프로젝트 소스코드 포함")
print("최종 문서 포함")
print("파일 무결성 기록 포함")
print("ZIP 무결성 정상")
print("원본 DB 변경 없음")
print("Gemini API 사용 없음")
print(".env 파일 제외")
print("테스트 및 백업 파일 제외")

print("\n팀원에게 생성된 ZIP 파일을 전달하면 됩니다.")