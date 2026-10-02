from sqlalchemy import create_engine, text
from config import(DATABASE_URL)

def get_engine():
    return create_engine(DATABASE_URL, 
                         connect_args={"connect_timeout": 5})

def test_connection():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("SELECT 1")).scalar()

def initialize_schema():
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto;"))

        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS surveys (
        survey_id TEXT PRIMARY KEY,
        survey_name TEXT,
        brand_base_url TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
        """))


        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS pipeline_runs (
        run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        survey_id TEXT NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
        started_at TIMESTAMPTZ,
        completed_at TIMESTAMPTZ,
        status TEXT NOT NULL DEFAULT 'started',
        raw_response_file TEXT,
        clean_response_file TEXT,
        survey_headers_file TEXT,
        question_metadata_file TEXT,
        quality_log_file TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
        """))


        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS survey_questions (
        survey_id TEXT NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
        question_id TEXT NOT NULL,
        export_tag TEXT,
        question_text TEXT,
        question_type TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (survey_id, question_id),
        UNIQUE (survey_id, export_tag)
        );
        """))


        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS question_choices (
        survey_id TEXT NOT NULL,
        question_id TEXT NOT NULL,
        export_tag TEXT,
        choice_id TEXT NOT NULL,
        choice_text TEXT,
        text_entry BOOLEAN,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (survey_id, question_id, choice_id),
        FOREIGN KEY (survey_id, question_id)
            REFERENCES survey_questions(survey_id, question_id)
            ON DELETE CASCADE
        );
        """))


        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS survey_responses (
        survey_id TEXT NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
        response_id TEXT NOT NULL,
        recorded_date TIMESTAMPTZ,
        finished BOOLEAN,
        duration_in_seconds INTEGER,
        distribution_channel TEXT,
        run_id UUID REFERENCES pipeline_runs(run_id) on DELETE SET NULL,
        loaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (survey_id, response_id)
        );
        """))



        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS survey_answers (
        survey_id TEXT NOT NULL,
        response_id TEXT NOT NULL,
        export_tag TEXT NOT NULL,
        answer_value TEXT,
        loaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (survey_id, response_id, export_tag),
        FOREIGN KEY (survey_id, response_id)
            REFERENCES survey_responses(survey_id, response_id)
            ON DELETE CASCADE
        
        );
        """))


        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS data_quality_logs (
        log_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        survey_id TEXT NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
        run_id UUID REFERENCES pipeline_runs(run_id) ON DELETE SET NULL,
        log_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        operation TEXT,
        total_rows INTEGER,
        total_columns INTEGER,
        duplicate_response_ids INTEGER,
        missing_response_ids INTEGER,
        log_json JSONB,
        log_json_file TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

        );
        """))


        conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_pipeline_runs_survey_id
        ON pipeline_runs(survey_id);
        """))

        conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_survey_questions_export_tag
        ON survey_questions(survey_id, export_tag);
        """))

        conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_question_choices_export_tag
        ON question_choices(survey_id, export_tag);
        """))

        conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_survey_responses_recorded_date
        ON survey_responses(survey_id, recorded_date);
        """))

        conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_survey_answers_export_tag
        ON survey_answers(survey_id, export_tag);
        """))

        conn.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_data_quality_logs_survey_id
        ON data_quality_logs(survey_id);
        """))

    return True


if __name__ == '__main__':
    print(f"Connection test returned: {test_connection()}")
    initialize_schema()
    print("Database schema initialized successfully.")