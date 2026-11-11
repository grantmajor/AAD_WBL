from __future__ import annotations

from sqlalchemy import create_engine, text

from config_v2 import DATABASE_URL


def get_engine():
    return create_engine(DATABASE_URL, connect_args={"connect_timeout": 5})


def test_connection():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("SELECT 1")).scalar()


def initialize_schema() -> bool:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto;"))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS surveys (
                survey_id TEXT PRIMARY KEY,
                survey_family_key TEXT,
                survey_name TEXT,
                source_system TEXT,
                source_survey_id TEXT,
                brand_base_url TEXT,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
        """))
        for statement in [
            "ALTER TABLE surveys ADD COLUMN IF NOT EXISTS survey_family_key TEXT;",
            "ALTER TABLE surveys ADD COLUMN IF NOT EXISTS source_system TEXT;",
            "ALTER TABLE surveys ADD COLUMN IF NOT EXISTS source_survey_id TEXT;",
            "ALTER TABLE surveys ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;",
        ]:
            conn.execute(text(statement))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                survey_id TEXT NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
                source_system TEXT,
                started_at TIMESTAMPTZ,
                completed_at TIMESTAMPTZ,
                status TEXT NOT NULL DEFAULT 'started',
                raw_metadata_file TEXT,
                raw_response_file TEXT,
                clean_response_file TEXT,
                header_map_file TEXT,
                question_metadata_file TEXT,
                choice_metadata_file TEXT,
                quality_log_file TEXT,
                pipeline_log_file TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
        """))
        for statement in [
            "ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS source_system TEXT;",
            "ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS raw_metadata_file TEXT;",
            "ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS header_map_file TEXT;",
            "ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS choice_metadata_file TEXT;",
            "ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS pipeline_log_file TEXT;",
        ]:
            conn.execute(text(statement))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS survey_questions (
                survey_id TEXT NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
                question_id TEXT NOT NULL,
                source_system TEXT,
                source_survey_id TEXT,
                source_question_id TEXT,
                export_tag TEXT,
                source_export_tag TEXT,
                canonical_export_tag TEXT,
                parent_export_tag TEXT,
                question_text TEXT,
                question_type TEXT,
                question_order INTEGER,
                is_displayable BOOLEAN,
                is_multi_select BOOLEAN,
                analysis_category TEXT,
                analysis_name TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (survey_id, question_id)
            );
        """))
        for statement in [
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS source_system TEXT;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS source_survey_id TEXT;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS source_question_id TEXT;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS source_export_tag TEXT;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS canonical_export_tag TEXT;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS parent_export_tag TEXT;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS question_order INTEGER;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS is_displayable BOOLEAN;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS is_multi_select BOOLEAN;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS analysis_category TEXT;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS analysis_name TEXT;",
            "ALTER TABLE survey_questions ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();",
        ]:
            conn.execute(text(statement))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS question_choices (
                survey_id TEXT NOT NULL,
                question_id TEXT NOT NULL,
                source_system TEXT,
                source_survey_id TEXT,
                source_question_id TEXT,
                export_tag TEXT,
                source_export_tag TEXT,
                canonical_export_tag TEXT,
                choice_id TEXT NOT NULL,
                choice_text TEXT,
                text_entry BOOLEAN,
                choice_order INTEGER,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (survey_id, question_id, choice_id),
                FOREIGN KEY (survey_id, question_id)
                    REFERENCES survey_questions(survey_id, question_id)
                    ON DELETE CASCADE
            );
        """))
        for statement in [
            "ALTER TABLE question_choices ADD COLUMN IF NOT EXISTS source_system TEXT;",
            "ALTER TABLE question_choices ADD COLUMN IF NOT EXISTS source_survey_id TEXT;",
            "ALTER TABLE question_choices ADD COLUMN IF NOT EXISTS source_question_id TEXT;",
            "ALTER TABLE question_choices ADD COLUMN IF NOT EXISTS source_export_tag TEXT;",
            "ALTER TABLE question_choices ADD COLUMN IF NOT EXISTS canonical_export_tag TEXT;",
            "ALTER TABLE question_choices ADD COLUMN IF NOT EXISTS choice_order INTEGER;",
            "ALTER TABLE question_choices ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();",
        ]:
            conn.execute(text(statement))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS survey_responses (
                survey_id TEXT NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
                response_id TEXT NOT NULL,
                source_system TEXT,
                recorded_date TIMESTAMPTZ,
                finished BOOLEAN,
                duration_in_seconds INTEGER,
                distribution_channel TEXT,
                run_id UUID REFERENCES pipeline_runs(run_id) ON DELETE SET NULL,
                loaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (survey_id, response_id)
            );
        """))
        conn.execute(text("ALTER TABLE survey_responses ADD COLUMN IF NOT EXISTS source_system TEXT;"))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS survey_answers (
                survey_id TEXT NOT NULL,
                response_id TEXT NOT NULL,
                question_id TEXT,
                source_system TEXT,
                source_question_id TEXT,
                export_tag TEXT,
                source_export_tag TEXT,
                canonical_export_tag TEXT NOT NULL,
                answer_value TEXT,
                loaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (survey_id, response_id, canonical_export_tag),
                FOREIGN KEY (survey_id, response_id)
                    REFERENCES survey_responses(survey_id, response_id)
                    ON DELETE CASCADE
            );
        """))
        for statement in [
            "ALTER TABLE survey_answers ADD COLUMN IF NOT EXISTS question_id TEXT;",
            "ALTER TABLE survey_answers ADD COLUMN IF NOT EXISTS source_system TEXT;",
            "ALTER TABLE survey_answers ADD COLUMN IF NOT EXISTS source_question_id TEXT;",
            "ALTER TABLE survey_answers ADD COLUMN IF NOT EXISTS export_tag TEXT;",
            "ALTER TABLE survey_answers ADD COLUMN IF NOT EXISTS source_export_tag TEXT;",
            "ALTER TABLE survey_answers ADD COLUMN IF NOT EXISTS canonical_export_tag TEXT;",
        ]:
            conn.execute(text(statement))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS data_quality_logs (
                log_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                survey_id TEXT NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
                run_id UUID REFERENCES pipeline_runs(run_id) ON DELETE SET NULL,
                source_system TEXT,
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
        conn.execute(text("ALTER TABLE data_quality_logs ADD COLUMN IF NOT EXISTS source_system TEXT;"))

        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_pipeline_runs_survey_id ON pipeline_runs(survey_id);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_surveys_family_source ON surveys(survey_family_key, source_system);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_survey_questions_canonical ON survey_questions(survey_id, canonical_export_tag);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_question_choices_canonical ON question_choices(survey_id, canonical_export_tag);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_survey_responses_recorded_date ON survey_responses(survey_id, recorded_date);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_survey_answers_canonical ON survey_answers(survey_id, canonical_export_tag);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_survey_answers_export ON survey_answers(survey_id, export_tag);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_survey_answers_source_export ON survey_answers(survey_id, source_export_tag);"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_data_quality_logs_survey_id ON data_quality_logs(survey_id);"))
    return True


if __name__ == "__main__":
    print(f"Connection test returned: {test_connection()}")
    initialize_schema()
    print("Database schema initialized successfully.")
