import sqlite3
from pathlib import Path

# 데이터베이스 연결
db_path = Path(__file__).resolve().parent / "knowboth.db"
conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys = ON")
cursor = conn.cursor()


# 1. AI 직무 정보
cursor.execute("""
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    job_name TEXT NOT NULL,
    job_description TEXT,
    main_tasks TEXT,
    sub_field TEXT,
    core_skills TEXT
)
""")


# 2. 기술 정보
cursor.execute("""
CREATE TABLE IF NOT EXISTS skills (
    skill_id TEXT PRIMARY KEY,
    skill_name TEXT NOT NULL UNIQUE,
    skill_category TEXT,
    aliases TEXT
)
""")


# 3. 직무별 기술 요구 수준
cursor.execute("""
CREATE TABLE IF NOT EXISTS job_skill_matrix (
    job_id TEXT NOT NULL,
    skill_id TEXT NOT NULL,
    demand_count INTEGER DEFAULT 0,
    demand_ratio REAL,
    importance_level INTEGER CHECK (
        importance_level BETWEEN 1 AND 5
    ),
    data_period TEXT NOT NULL,
    PRIMARY KEY (job_id, skill_id, data_period),
    FOREIGN KEY (job_id) REFERENCES jobs(job_id),
    FOREIGN KEY (skill_id) REFERENCES skills(skill_id)
)
""")


# 4. 채용공고 및 트렌드 데이터
cursor.execute("""
CREATE TABLE IF NOT EXISTS job_postings (
    posting_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    company TEXT,
    country TEXT,
    job_description TEXT,
    experience_level TEXT,
    salary_min REAL,
    salary_max REAL,
    currency TEXT,
    salary_period TEXT,
    posted_date TEXT,
    job_id TEXT,
    sub_field TEXT,
    skills TEXT,
    source TEXT NOT NULL,
    is_synthetic INTEGER CHECK (
        is_synthetic IN (0, 1)
    ),
    FOREIGN KEY (job_id) REFERENCES jobs(job_id)
)
""")


# 5. 테스트용 사용자 정보
cursor.execute("""
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id TEXT PRIMARY KEY,
    interests TEXT,
    aptitude TEXT,
    values_text TEXT,
    skills TEXT,
    skill_levels TEXT,
    target_field TEXT
)
""")


# 6. 직무 추천 결과
cursor.execute("""
CREATE TABLE IF NOT EXISTS matching_results (
    result_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    job_id TEXT NOT NULL,
    competency_score REAL,
    skill_score REAL,
    interest_score REAL,
    aptitude_score REAL,
    total_score REAL,
    rank INTEGER,
    gap_skills TEXT,
    FOREIGN KEY (user_id) REFERENCES user_profiles(user_id),
    FOREIGN KEY (job_id) REFERENCES jobs(job_id)
)
""")


# 7. 추천용 키워드 정보
cursor.execute("""
CREATE TABLE IF NOT EXISTS keywords (
    keyword_id TEXT PRIMARY KEY,
    keyword_name TEXT NOT NULL,
    keyword_category TEXT NOT NULL,
    description TEXT,
    UNIQUE (keyword_name, keyword_category)
)
""")


# 8. 직무별 키워드 관련도
cursor.execute("""
CREATE TABLE IF NOT EXISTS job_keyword_matrix (
    job_id TEXT NOT NULL,
    keyword_id TEXT NOT NULL,
    weight REAL CHECK (weight BETWEEN 0 AND 1),
    PRIMARY KEY (job_id, keyword_id),
    FOREIGN KEY (job_id) REFERENCES jobs(job_id),
    FOREIGN KEY (keyword_id) REFERENCES keywords(keyword_id)
)
""")


# 변경사항 저장 및 연결 종료
conn.commit()
conn.close()

print("KnowBoth 데이터베이스 테이블 8개 생성 완료!")