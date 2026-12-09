PRAGMA foreign_keys = ON;

CREATE TABLE assessment_competency_matrix (
    item_id INTEGER NOT NULL,
    competency_id INTEGER NOT NULL,
    connection_strength REAL
        CHECK (connection_strength BETWEEN 0 AND 1),

    PRIMARY KEY (item_id, competency_id),

    FOREIGN KEY (item_id)
        REFERENCES assessment_items(item_id),

    FOREIGN KEY (competency_id)
        REFERENCES competencies(competency_id)
);

CREATE TABLE assessment_items (
    item_id INTEGER PRIMARY KEY,
    dimension_id INTEGER NOT NULL,
    subdimension_code TEXT,
    question_text TEXT NOT NULL,
    response_type TEXT,
    scoring_rule TEXT,
    is_active INTEGER DEFAULT 1
        CHECK (is_active IN (0, 1)),

    FOREIGN KEY (dimension_id)
        REFERENCES competency_dimensions(dimension_id)
);

CREATE TABLE classification_history (
    classification_id INTEGER PRIMARY KEY,
    posting_id TEXT NOT NULL,
    predicted_job_id TEXT,
    confidence REAL
        CHECK (confidence BETWEEN 0 AND 1),
    confirmed_job_id TEXT,
    classification_method TEXT,
    model_version TEXT,
    classified_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (posting_id)
        REFERENCES job_postings(posting_id),

    FOREIGN KEY (predicted_job_id)
        REFERENCES jobs(job_id),

    FOREIGN KEY (confirmed_job_id)
        REFERENCES jobs(job_id)
);

CREATE TABLE competencies (
    competency_id INTEGER PRIMARY KEY,
    competency_name TEXT NOT NULL UNIQUE,
    competency_category TEXT,
    description TEXT
);

CREATE TABLE competency_dimensions (
    dimension_id INTEGER PRIMARY KEY,
    dimension_code TEXT UNIQUE NOT NULL,
    dimension_name TEXT NOT NULL,
    description TEXT,
    display_order INTEGER
);

CREATE TABLE job_competency_profiles (
    job_id TEXT NOT NULL,
    competency_id INTEGER NOT NULL,
    demand_count INTEGER,
    total_postings INTEGER,
    demand_ratio REAL,
    tfidf_score REAL,
    profile_score REAL,
    importance_weight REAL,

    PRIMARY KEY (job_id, competency_id),

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id),

    FOREIGN KEY (competency_id)
        REFERENCES competencies(competency_id)
);

CREATE TABLE job_dimension_profiles (
    job_id TEXT NOT NULL,
    dimension_id INTEGER NOT NULL,
    profile_score REAL
        CHECK (profile_score BETWEEN 1 AND 5),
    rationale TEXT,
    evidence_source TEXT,
    rubric_version TEXT,

    PRIMARY KEY (job_id, dimension_id),

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id),

    FOREIGN KEY (dimension_id)
        REFERENCES competency_dimensions(dimension_id)
);

CREATE TABLE job_keyword_matrix (
    job_id TEXT NOT NULL,
    keyword_id TEXT NOT NULL,
    weight REAL,
    demand_count INTEGER,
    total_postings INTEGER,
    demand_ratio REAL,
    data_period TEXT,

    PRIMARY KEY (job_id, keyword_id),

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id),

    FOREIGN KEY (keyword_id)
        REFERENCES keywords(keyword_id)
);

CREATE TABLE job_keyword_statistics (
    statistic_id INTEGER PRIMARY KEY,

    job_id TEXT NOT NULL,

    skill_type TEXT NOT NULL
        CHECK (
            skill_type IN (
                '하드스킬',
                '소프트스킬'
            )
        ),

    keyword TEXT NOT NULL,

    demand_count INTEGER NOT NULL
        CHECK (demand_count >= 0),

    total_postings INTEGER NOT NULL
        CHECK (total_postings > 0),

    demand_ratio REAL NOT NULL
        CHECK (demand_ratio BETWEEN 0 AND 1),

    source_file TEXT NOT NULL,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    CHECK (demand_count <= total_postings),

    UNIQUE (
        job_id,
        skill_type,
        keyword,
        source_file
    ),

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id)
);

CREATE TABLE job_postings (
    posting_id TEXT PRIMARY KEY NOT NULL,
    source_job_id TEXT,
    job_id TEXT,
    title TEXT NOT NULL,
    company TEXT,
    country TEXT,
    city TEXT,
    industry TEXT,
    job_description TEXT,
    experience_level TEXT,
    years_of_experience REAL,
    education_required TEXT,
    required_skills TEXT,
    salary_min REAL,
    salary_max REAL,
    currency TEXT,
    salary_period TEXT,
    posted_date TEXT,
    sub_field TEXT,
    source TEXT NOT NULL,
    raw_text TEXT,
    clean_text TEXT,
    content_hash TEXT,
    predicted_job_id TEXT,
    prediction_confidence REAL
        CHECK (prediction_confidence BETWEEN 0 AND 1),
    classification_status TEXT,
    classification_reason TEXT,
    processing_status TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id),

    FOREIGN KEY (predicted_job_id)
        REFERENCES jobs(job_id),

    UNIQUE (source, source_job_id)
);

CREATE TABLE job_skill_matrix (
    job_id TEXT NOT NULL,
    skill_id TEXT NOT NULL,
    data_period TEXT NOT NULL,
    demand_count INTEGER DEFAULT 0,
    total_postings INTEGER,
    demand_ratio REAL,
    importance_level INTEGER
        CHECK (importance_level BETWEEN 1 AND 5),

    PRIMARY KEY (job_id, skill_id, data_period),

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id),

    FOREIGN KEY (skill_id)
        REFERENCES skills(skill_id)
);

CREATE TABLE job_tasks (
    task_id INTEGER PRIMARY KEY,
    posting_id TEXT NOT NULL,
    task_sentence TEXT NOT NULL,
    action_verb TEXT,
    target_object TEXT,
    task_type TEXT,
    evidence TEXT,

    FOREIGN KEY (posting_id)
        REFERENCES job_postings(posting_id)
);

CREATE TABLE jobs (
    job_id TEXT PRIMARY KEY NOT NULL,
    job_name TEXT NOT NULL,
    job_family TEXT,
    industry TEXT,
    job_description TEXT,
    main_tasks TEXT,
    sub_field TEXT,
    core_skills TEXT,
    is_active INTEGER DEFAULT 1
        CHECK (is_active IN (0, 1))
);

CREATE TABLE keywords (
    keyword_id TEXT PRIMARY KEY NOT NULL,
    keyword_name TEXT NOT NULL,
    keyword_category TEXT NOT NULL,
    description TEXT
);

CREATE TABLE matching_results (
    matching_id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    job_id TEXT NOT NULL,
    fit_score REAL,
    recommendation_rank INTEGER,
    dimension_gap_json TEXT,
    algorithm_version TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id)
);

CREATE TABLE posting_analysis_results (

        analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,

        posting_id TEXT NOT NULL,

        content_hash TEXT NOT NULL,

        analysis_key TEXT NOT NULL,

        model_version TEXT,

        llm_model TEXT NOT NULL,

        prompt_version TEXT NOT NULL,

        extractor_version TEXT NOT NULL,

        validator_version TEXT NOT NULL,

        dictionary_version TEXT NOT NULL,

        result_json TEXT NOT NULL,

        validation_status TEXT NOT NULL
            CHECK (
                validation_status IN (
                    'auto_candidate',
                    'review_required'
                )
            ),

        confirmation_status TEXT NOT NULL
            DEFAULT 'pending'
            CHECK (
                confirmation_status IN (
                    'pending',
                    'confirmed',
                    'rejected'
                )
            ),

        test_data INTEGER NOT NULL DEFAULT 0
            CHECK (test_data = 0),

        created_at TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        confirmed_at TEXT,

        confirmed_by TEXT,

        FOREIGN KEY (posting_id)
            REFERENCES job_postings(posting_id)
            ON DELETE CASCADE,

        UNIQUE (posting_id, analysis_key)
    );

CREATE TABLE posting_analysis_reviews (

        analysis_review_id INTEGER
            PRIMARY KEY AUTOINCREMENT,

        analysis_id INTEGER NOT NULL,

        item_type TEXT NOT NULL
            CHECK (
                item_type IN (
                    'skill',
                    'task',
                    'competency',
                    'rejected',
                    'analysis'
                )
            ),

        item_key TEXT NOT NULL,

        item_json TEXT NOT NULL,

        review_reason TEXT NOT NULL,

        review_status TEXT NOT NULL
            DEFAULT 'pending'
            CHECK (
                review_status IN (
                    'pending',
                    'approved',
                    'rejected'
                )
            ),

        reviewer TEXT,

        review_note TEXT,

        created_at TEXT NOT NULL
            DEFAULT CURRENT_TIMESTAMP,

        reviewed_at TEXT,

        FOREIGN KEY (analysis_id)
            REFERENCES posting_analysis_results(analysis_id)
            ON DELETE CASCADE,

        UNIQUE (analysis_id, item_type, item_key)
    );

CREATE TABLE posting_job_matrix (
    posting_id TEXT NOT NULL,
    job_id TEXT NOT NULL,

    classification_status TEXT,
    classification_reason TEXT,
    classification_method TEXT,

    is_primary INTEGER
        CHECK (is_primary IN (0, 1)),

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (posting_id, job_id),

    FOREIGN KEY (posting_id)
        REFERENCES job_postings(posting_id)
        ON DELETE CASCADE,

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id)
);

CREATE TABLE posting_source_records (
    record_id TEXT PRIMARY KEY NOT NULL,

    posting_id TEXT NOT NULL,
    job_id TEXT NOT NULL,

    source TEXT NOT NULL,
    source_file TEXT NOT NULL,
    source_record_id TEXT,

    hard_skills TEXT,
    soft_skills TEXT,
    final_techs TEXT,

    preferences TEXT,
    culture_keywords TEXT,

    matched_tasks TEXT,
    matched_techs TEXT,

    original_data_json TEXT NOT NULL,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (posting_id, job_id)
        REFERENCES posting_job_matrix(
            posting_id, job_id
        )
        ON DELETE CASCADE
);

CREATE TABLE processing_logs (
    log_id INTEGER PRIMARY KEY,
    posting_id TEXT,
    source TEXT,
    source_job_id TEXT,
    process_type TEXT,
    process_status TEXT,
    previous_value TEXT,
    new_value TEXT,
    model_version TEXT,
    prompt_version TEXT,
    message TEXT,
    processed_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (posting_id)
        REFERENCES job_postings(posting_id)
);

CREATE TABLE review_queue (
    review_id INTEGER PRIMARY KEY,
    posting_id TEXT NOT NULL,
    classification_id INTEGER,
    review_reason TEXT,
    review_status TEXT,
    reviewer TEXT,
    review_note TEXT,
    reviewed_at TEXT,

    FOREIGN KEY (posting_id)
        REFERENCES job_postings(posting_id),

    FOREIGN KEY (classification_id)
        REFERENCES classification_history(classification_id)
);

CREATE TABLE skills (
    skill_id TEXT PRIMARY KEY NOT NULL,
    skill_name TEXT NOT NULL,
    skill_category TEXT,
    aliases TEXT,
    source TEXT
);

CREATE TABLE task_competency_matrix (
    task_id INTEGER NOT NULL,
    competency_id INTEGER NOT NULL,
    connection_strength REAL
        CHECK (connection_strength BETWEEN 0 AND 1),
    evidence TEXT,

    PRIMARY KEY (task_id, competency_id),

    FOREIGN KEY (task_id)
        REFERENCES job_tasks(task_id),

    FOREIGN KEY (competency_id)
        REFERENCES competencies(competency_id)
);

CREATE TABLE user_assessment_responses (
    response_id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    response_value REAL NOT NULL,
    answered_at TEXT DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (user_id, item_id),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,

    FOREIGN KEY (item_id)
        REFERENCES assessment_items(item_id)
);

CREATE TABLE user_career_profiles (
    career_id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL,
    job_id TEXT,
    related_years REAL,
    experience_type TEXT,
    description TEXT,

    FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,

    FOREIGN KEY (job_id)
        REFERENCES jobs(job_id)
);

CREATE TABLE user_competency_scores (
    user_id INTEGER NOT NULL,
    competency_id INTEGER NOT NULL,
    score REAL,
    scoring_version TEXT,
    calculated_at TEXT DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (user_id, competency_id),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,

    FOREIGN KEY (competency_id)
        REFERENCES competencies(competency_id)
);

CREATE TABLE user_dimension_scores (
    user_id INTEGER NOT NULL,
    dimension_id INTEGER NOT NULL,
    score REAL CHECK (score BETWEEN 1 AND 5),
    scoring_version TEXT,
    calculated_at TEXT DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (user_id, dimension_id),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,

    FOREIGN KEY (dimension_id)
        REFERENCES competency_dimensions(dimension_id)
);

CREATE TABLE user_job_postings (

    user_posting_id INTEGER PRIMARY KEY,

    user_id INTEGER NOT NULL,

    title TEXT,

    company TEXT,

    raw_text TEXT NOT NULL
        CHECK (length(trim(raw_text)) > 0),

    clean_text TEXT,

    content_hash TEXT NOT NULL,

    input_type TEXT NOT NULL DEFAULT 'text',

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (user_id, content_hash),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE CASCADE
);

CREATE TABLE user_posting_analysis (

    analysis_id INTEGER PRIMARY KEY,

    user_posting_id INTEGER NOT NULL,

    predicted_job_id TEXT,

    prediction_confidence REAL
        CHECK (
            prediction_confidence >= 0
            AND prediction_confidence <= 1
        ),

    second_job_id TEXT,

    second_confidence REAL
        CHECK (
            second_confidence >= 0
            AND second_confidence <= 1
        ),

    ai_relevance_status TEXT,

    classification_status TEXT,

    experience_level TEXT,

    required_years_min REAL
        CHECK (required_years_min >= 0),

    required_years_max REAL
        CHECK (required_years_max >= 0),

    job_summary TEXT,

    llm_result_json TEXT,

    analysis_status TEXT NOT NULL DEFAULT 'pending',

    review_required INTEGER NOT NULL DEFAULT 1
        CHECK (review_required IN (0, 1)),

    model_version TEXT,

    llm_provider TEXT,

    llm_model TEXT,

    prompt_version TEXT,

    error_message TEXT,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    CHECK (
        required_years_max IS NULL
        OR required_years_min IS NULL
        OR required_years_max >= required_years_min
    ),

    FOREIGN KEY (user_posting_id)
        REFERENCES user_job_postings(user_posting_id)
        ON DELETE CASCADE,

    FOREIGN KEY (predicted_job_id)
        REFERENCES jobs(job_id),

    FOREIGN KEY (second_job_id)
        REFERENCES jobs(job_id)
);

CREATE TABLE user_posting_comparisons (

    analysis_id INTEGER NOT NULL,

    competency_id INTEGER NOT NULL,

    user_score REAL
        CHECK (user_score >= 0 AND user_score <= 1),

    required_score REAL
        CHECK (
            required_score >= 0
            AND required_score <= 1
        ),

    gap_score REAL
        CHECK (gap_score >= -1 AND gap_score <= 1),

    comparison_status TEXT,

    recommendation TEXT,

    algorithm_version TEXT,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (
        analysis_id,
        competency_id
    ),

    FOREIGN KEY (analysis_id)
        REFERENCES user_posting_analysis(analysis_id)
        ON DELETE CASCADE,

    FOREIGN KEY (competency_id)
        REFERENCES competencies(competency_id)
);

CREATE TABLE user_posting_competencies (

    user_task_id INTEGER NOT NULL,

    competency_id INTEGER NOT NULL,

    connection_strength REAL
        CHECK (
            connection_strength >= 0
            AND connection_strength <= 1
        ),

    evidence TEXT,

    mapping_method TEXT,

    mapping_version TEXT,

    review_required INTEGER DEFAULT 1
        CHECK (review_required IN (0, 1)),

    PRIMARY KEY (
        user_task_id,
        competency_id
    ),

    FOREIGN KEY (user_task_id)
        REFERENCES user_posting_tasks(user_task_id)
        ON DELETE CASCADE,

    FOREIGN KEY (competency_id)
        REFERENCES competencies(competency_id)
);

CREATE TABLE user_posting_skills (

    posting_skill_id INTEGER PRIMARY KEY,

    analysis_id INTEGER NOT NULL,

    skill_id TEXT,

    extracted_skill_name TEXT NOT NULL,

    skill_type TEXT NOT NULL
        CHECK (
            skill_type IN ('hard', 'soft', 'unknown')
        ),

    requirement_type TEXT
        CHECK (
            requirement_type IN (
                'required',
                'preferred',
                'mentioned',
                'unknown'
            )
        ),

    evidence TEXT,

    dictionary_matched INTEGER DEFAULT 0
        CHECK (dictionary_matched IN (0, 1)),

    review_required INTEGER DEFAULT 1
        CHECK (review_required IN (0, 1)),

    UNIQUE (
        analysis_id,
        extracted_skill_name,
        skill_type,
        requirement_type
    ),

    FOREIGN KEY (analysis_id)
        REFERENCES user_posting_analysis(analysis_id)
        ON DELETE CASCADE,

    FOREIGN KEY (skill_id)
        REFERENCES skills(skill_id)
);

CREATE TABLE user_posting_tasks (

    user_task_id INTEGER PRIMARY KEY,

    analysis_id INTEGER NOT NULL,

    task_sentence TEXT NOT NULL,

    action_verb TEXT,

    target_object TEXT,

    task_type TEXT,

    evidence TEXT,

    review_required INTEGER DEFAULT 1
        CHECK (review_required IN (0, 1)),

    FOREIGN KEY (analysis_id)
        REFERENCES user_posting_analysis(analysis_id)
        ON DELETE CASCADE
);

CREATE TABLE user_skill_matrix (
    user_id INTEGER NOT NULL,
    skill_id TEXT NOT NULL,
    proficiency REAL
        CHECK (proficiency BETWEEN 1 AND 5),
    evidence_type TEXT,

    PRIMARY KEY (user_id, skill_id),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,

    FOREIGN KEY (skill_id)
        REFERENCES skills(skill_id)
);

CREATE TABLE user_subdimension_scores (
    user_id INTEGER NOT NULL,
    dimension_id INTEGER NOT NULL,
    subdimension_code TEXT NOT NULL,
    score REAL,
    scoring_version TEXT,

    PRIMARY KEY (
        user_id,
        dimension_id,
        subdimension_code
    ),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id) ON DELETE CASCADE,

    FOREIGN KEY (dimension_id)
        REFERENCES competency_dimensions(dimension_id)
);

CREATE TABLE users (
    user_id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE,
    profile_name TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_analysis_confirmation
    ON posting_analysis_results(confirmation_status)
    ;

CREATE INDEX idx_analysis_hash
    ON posting_analysis_results(content_hash)
    ;

CREATE INDEX idx_analysis_posting
    ON posting_analysis_results(posting_id)
    ;

CREATE INDEX idx_analysis_review_id
    ON posting_analysis_reviews(analysis_id)
    ;

CREATE INDEX idx_analysis_review_status
    ON posting_analysis_reviews(review_status)
    ;

CREATE INDEX idx_career_user
ON user_career_profiles(user_id);

CREATE INDEX idx_classification_posting
ON classification_history(posting_id);

CREATE INDEX idx_keyword_statistics_job
ON job_keyword_statistics(job_id, skill_type);

CREATE INDEX idx_logs_posting
ON processing_logs(posting_id);

CREATE INDEX idx_matching_user
ON matching_results(user_id);

CREATE INDEX idx_posting_job_job
ON posting_job_matrix(job_id);

CREATE INDEX idx_postings_hash
ON job_postings(content_hash);

CREATE INDEX idx_postings_job
ON job_postings(job_id);

CREATE INDEX idx_postings_status
ON job_postings(classification_status);

CREATE INDEX idx_review_status
ON review_queue(review_status);

CREATE INDEX idx_source_record_posting
ON posting_source_records(posting_id);

CREATE INDEX idx_tasks_posting
ON job_tasks(posting_id);

CREATE INDEX idx_user_analysis_posting
ON user_posting_analysis(user_posting_id);

CREATE INDEX idx_user_posting_competency_id
ON user_posting_competencies(competency_id);

CREATE INDEX idx_user_posting_skills_analysis
ON user_posting_skills(analysis_id);

CREATE INDEX idx_user_posting_tasks_analysis
ON user_posting_tasks(analysis_id);

CREATE INDEX idx_user_postings_hash
ON user_job_postings(content_hash);

CREATE INDEX idx_user_postings_user
ON user_job_postings(user_id);

-- KnowBoth V2 final analysis schema

CREATE TABLE posting_experience (

            posting_id TEXT PRIMARY KEY NOT NULL,

            experience_type TEXT NOT NULL,

            required_years_min REAL
                CHECK (required_years_min >= 0),

            required_years_max REAL
                CHECK (required_years_max >= 0),

            experience_score REAL
                CHECK (experience_score BETWEEN 1 AND 5),

            original_experience_level TEXT,

            original_years REAL,

            evidence TEXT,

            extraction_method TEXT NOT NULL,

            validation_status TEXT NOT NULL,

            review_required INTEGER NOT NULL
                CHECK (review_required IN (0, 1)),

            eligible_for_scoring INTEGER NOT NULL
                CHECK (eligible_for_scoring IN (0, 1)),

            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

            CHECK (
                required_years_min IS NULL
                OR required_years_max IS NULL
                OR required_years_min <= required_years_max
            ),

            FOREIGN KEY (posting_id)
                REFERENCES job_postings(posting_id)
                ON DELETE CASCADE
        );

CREATE TABLE "candidate_postings" (
                "posting_id" TEXT NOT NULL,
"job_id" TEXT NOT NULL,
"title" TEXT,
"source" TEXT,
"has_text" INTEGER,
"competency_analysis_available" INTEGER,
"career_type" TEXT,
"min_years" REAL,
"career_score" REAL,
"career_status" TEXT,
"original_experience_type" TEXT,
"over_five_years" INTEGER,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("posting_id", "job_id"),
FOREIGN KEY ("posting_id") REFERENCES job_postings("posting_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id")
            );

CREATE TABLE "candidate_job_tasks" (
                "task_id" TEXT NOT NULL,
"posting_id" TEXT,
"task_name" TEXT,
"action_verb" TEXT,
"target_object" TEXT,
"evidence" TEXT,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("task_id"),
FOREIGN KEY ("posting_id") REFERENCES job_postings("posting_id")
            );

CREATE TABLE "candidate_task_competency" (
                "task_id" TEXT NOT NULL,
"posting_id" TEXT,
"competency_id" INTEGER NOT NULL,
"competency_name" TEXT,
"connection_strength" REAL,
"evidence" TEXT,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("task_id", "competency_id"),
FOREIGN KEY ("posting_id") REFERENCES job_postings("posting_id"),
FOREIGN KEY ("competency_id") REFERENCES competencies("competency_id"),
FOREIGN KEY ("task_id") REFERENCES candidate_job_tasks("task_id")
            );

CREATE TABLE "candidate_posting_competencies" (
                "posting_id" TEXT NOT NULL,
"job_id" TEXT NOT NULL,
"competency_id" INTEGER NOT NULL,
"competency_name" TEXT,
"connection_strength" REAL,
"evidence" TEXT,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("posting_id", "job_id", "competency_id"),
FOREIGN KEY ("posting_id") REFERENCES job_postings("posting_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id"),
FOREIGN KEY ("competency_id") REFERENCES competencies("competency_id"),
FOREIGN KEY ("posting_id", "job_id") REFERENCES candidate_postings("posting_id", "job_id")
            );

CREATE TABLE "candidate_posting_skills" (
                "posting_id" TEXT NOT NULL,
"job_id" TEXT NOT NULL,
"skill_id" TEXT,
"skill_name" TEXT,
"group" TEXT,
"mentions" REAL,
"raw_mentions" REAL,
"strength" REAL,
"requirement_type" TEXT,
"requirement_score" REAL,
"dictionary_matched" INTEGER,
"evidence" TEXT,
"evidence_source" TEXT,
"review_status" TEXT,
"original_skill_name" TEXT,
"dictionary_status" TEXT,
"skill_scope" TEXT,
"dictionary_version" TEXT,
"skill_key" TEXT NOT NULL,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("posting_id", "job_id", "skill_key"),
FOREIGN KEY ("posting_id") REFERENCES job_postings("posting_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id"),
FOREIGN KEY ("skill_id") REFERENCES skills("skill_id"),
FOREIGN KEY ("posting_id", "job_id") REFERENCES candidate_postings("posting_id", "job_id")
            );

CREATE TABLE "candidate_job_competency_profiles" (
                "job_id" TEXT NOT NULL,
"job_name" TEXT,
"competency_id" INTEGER NOT NULL,
"competency_name" TEXT,
"demand_count" INTEGER,
"total_postings" INTEGER,
"demand_ratio" REAL,
"mean_connection_strength" REAL,
"weighted_demand_ratio" REAL,
"sample_warning" INTEGER,
"review_status" TEXT,
"profile_score" REAL,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("job_id", "competency_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id"),
FOREIGN KEY ("competency_id") REFERENCES competencies("competency_id")
            );

CREATE TABLE "candidate_job_soft_skill_profiles" (
                "job_id" TEXT NOT NULL,
"job_name" TEXT,
"problem_solving_score" REAL,
"systematic_score" REAL,
"collaboration_score" REAL,
"creativity_score" REAL,
"soft_skill_score" REAL,
"valid_competencies" INTEGER,
"missing_warning" INTEGER,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("job_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id")
            );

CREATE TABLE "candidate_job_skill_profiles" (
                "job_id" TEXT NOT NULL,
"job_name" TEXT,
"skill_id" TEXT NOT NULL,
"skill_name" TEXT,
"group" TEXT,
"demand_count" INTEGER,
"total_postings" INTEGER,
"F" REAL,
"M" REAL,
"R" REAL,
"I" REAL,
"Req" REAL,
"mention_sample_count" INTEGER,
"strength_sample_count" INTEGER,
"requirement_sample_count" INTEGER,
"mention_coverage" REAL,
"strength_coverage" REAL,
"importance_method" TEXT,
"eligible_for_scoring" INTEGER,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("job_id", "skill_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id"),
FOREIGN KEY ("skill_id") REFERENCES skills("skill_id")
            );

CREATE TABLE "candidate_job_skill_group_profiles" (
                "job_id" TEXT NOT NULL,
"job_name" TEXT,
"group" TEXT NOT NULL,
"group_score" REAL,
"eligible_skill_count" INTEGER,
"total_skill_count" INTEGER,
"importance_sum" REAL,
"available" INTEGER,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("job_id", "group"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id")
            );

CREATE TABLE "candidate_job_career_profiles" (
                "job_id" TEXT NOT NULL,
"job_name" TEXT,
"total_postings" INTEGER,
"valid_career_count" INTEGER,
"missing_career_count" INTEGER,
"missing_ratio" REAL,
"career_score" REAL,
"missing_warning" INTEGER,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("job_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id")
            );

CREATE TABLE "candidate_job_career_distribution" (
                "job_id" TEXT NOT NULL,
"job_name" TEXT,
"career_category" TEXT NOT NULL,
"count" INTEGER,
"total_postings" INTEGER,
"graph_denominator" INTEGER,
"graph_ratio" REAL,
"included_in_graph" INTEGER,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("job_id", "career_category"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id")
            );

CREATE TABLE "candidate_job_recommendation_profiles" (
                "job_id" TEXT NOT NULL,
"job_name" TEXT,
"interest_score" REAL,
"aptitude_score" REAL,
"work_values_score" REAL,
"hard_skill_score" REAL,
"soft_skill_score" REAL,
"career_score" REAL,
"common_group_count" INTEGER,
"common_groups" TEXT,
"expert_rating_required" INTEGER,
"recommendation_ready" INTEGER,
"profile_version" TEXT,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("job_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id")
            );

CREATE TABLE "candidate_job_analysis_coverage" (
                "job_id" TEXT NOT NULL,
"job_name" TEXT,
"total_postings" INTEGER,
"competency_analysis_postings" INTEGER,
"competency_unavailable_postings" INTEGER,
"skill_analysis_postings" INTEGER,
"competency_coverage" REAL,
"skill_coverage" REAL,
"competency_sample_warning" INTEGER,
"skill_sample_warning" INTEGER,
"review_status" TEXT,
"import_version" TEXT,
"imported_at" TEXT,
PRIMARY KEY ("job_id"),
FOREIGN KEY ("job_id") REFERENCES jobs("job_id")
            );

CREATE INDEX "idx_candidate_postings_posting_id"
                    ON "candidate_postings"
                    ("posting_id")
                ;

CREATE INDEX "idx_candidate_postings_job_id"
                    ON "candidate_postings"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_job_tasks_posting_id"
                    ON "candidate_job_tasks"
                    ("posting_id")
                ;

CREATE INDEX "idx_candidate_task_competency_posting_id"
                    ON "candidate_task_competency"
                    ("posting_id")
                ;

CREATE INDEX "idx_candidate_task_competency_competency_id"
                    ON "candidate_task_competency"
                    ("competency_id")
                ;

CREATE INDEX "idx_candidate_posting_competencies_posting_id"
                    ON "candidate_posting_competencies"
                    ("posting_id")
                ;

CREATE INDEX "idx_candidate_posting_competencies_job_id"
                    ON "candidate_posting_competencies"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_posting_competencies_competency_id"
                    ON "candidate_posting_competencies"
                    ("competency_id")
                ;

CREATE INDEX "idx_candidate_posting_skills_posting_id"
                    ON "candidate_posting_skills"
                    ("posting_id")
                ;

CREATE INDEX "idx_candidate_posting_skills_job_id"
                    ON "candidate_posting_skills"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_posting_skills_skill_id"
                    ON "candidate_posting_skills"
                    ("skill_id")
                ;

CREATE INDEX "idx_candidate_posting_skills_group"
                    ON "candidate_posting_skills"
                    ("group")
                ;

CREATE INDEX "idx_candidate_job_competency_profiles_job_id"
                    ON "candidate_job_competency_profiles"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_job_competency_profiles_competency_id"
                    ON "candidate_job_competency_profiles"
                    ("competency_id")
                ;

CREATE INDEX "idx_candidate_job_soft_skill_profiles_job_id"
                    ON "candidate_job_soft_skill_profiles"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_job_skill_profiles_job_id"
                    ON "candidate_job_skill_profiles"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_job_skill_profiles_skill_id"
                    ON "candidate_job_skill_profiles"
                    ("skill_id")
                ;

CREATE INDEX "idx_candidate_job_skill_profiles_group"
                    ON "candidate_job_skill_profiles"
                    ("group")
                ;

CREATE INDEX "idx_candidate_job_skill_group_profiles_job_id"
                    ON "candidate_job_skill_group_profiles"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_job_skill_group_profiles_group"
                    ON "candidate_job_skill_group_profiles"
                    ("group")
                ;

CREATE INDEX "idx_candidate_job_career_profiles_job_id"
                    ON "candidate_job_career_profiles"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_job_career_distribution_job_id"
                    ON "candidate_job_career_distribution"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_job_recommendation_profiles_job_id"
                    ON "candidate_job_recommendation_profiles"
                    ("job_id")
                ;

CREATE INDEX "idx_candidate_job_analysis_coverage_job_id"
                    ON "candidate_job_analysis_coverage"
                    ("job_id")
                ;
