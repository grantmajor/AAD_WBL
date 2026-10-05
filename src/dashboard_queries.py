from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text

from config import DATABASE_URL


engine = create_engine(
    DATABASE_URL,
    connect_args={"connect_timeout": 5},
    pool_pre_ping=True,
)


def get_surveys() -> pd.DataFrame:
    """Return surveys available to the dashboard."""
    query = text("""
        SELECT survey_id, survey_name, created_at, updated_at
        FROM surveys
        ORDER BY COALESCE(survey_name, survey_id), survey_id
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


def get_response_summary(
    survey_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    """Return daily response and completion counts for one survey."""
    query = text("""
        SELECT
            recorded_date::date AS response_date,
            COUNT(*) AS response_count,
            COUNT(*) FILTER (WHERE finished IS TRUE) AS completed_count,
            ROUND(AVG(duration_in_seconds)::numeric, 1)
                AS average_duration_seconds
        FROM survey_responses
        WHERE survey_id = :survey_id
          AND (CAST(:start_date AS date) IS NULL OR recorded_date >= CAST(:start_date AS date))
          AND (CAST(:end_date AS date) IS NULL OR recorded_date < (CAST(:end_date AS date) + INTERVAL '1 day'))
        GROUP BY recorded_date::date
        ORDER BY response_date
    """)
    params: dict[str, Any] = {
        "survey_id": survey_id,
        "start_date": start_date,
        "end_date": end_date,
    }
    with engine.connect() as conn:
        return pd.read_sql(query, conn, params=params)

def get_question_summary(
        survey_id: str,
        export_tag: str,
        start_date: date | None = None,
        end_date: date | None = None,
) -> pd.DataFrame:
    """"
    Return answer counts for one question, optionally filtered by date.
    """

    query = text("""
        SELECT
            q.question_id,
            q.export_tag,
            q.question_text,
            a.answer_value,
            COUNT(*) AS answer_count
        FROM survey_answers as a
        JOIN survey_questions as q
        ON q.survey_id = a.survey_id AND q.export_tag = a.export_tag
        JOIN survey_responses as r
        ON r.survey_id = a.survey_id AND r.response_id = a.response_id
        WHERE a.survey_id = :survey_id
        AND a.export_tag = :export_tag
        AND (CAST(:start_date AS date) IS NULL OR r.recorded_date >= CAST(:start_date AS date))
        AND (CAST(:end_date AS date) IS NULL OR r.recorded_date < CAST(:end_date AS date) + INTERVAL '1 day')
        GROUP BY q.question_id, q.export_tag, q.question_text, a.answer_value
        ORDER BY answer_count DESC, a.answer_value NULLS LAST
    """)
    params = dict[str, Any] = {
        'survey_id': survey_id, 
        'export_tag': export_tag,
        'start_date': start_date, 
        'end_date': end_date,
    }

    with engine.connect as conn:
        return pd.read_sql(query, conn, params=params)

def get_latest_pipeline_run(survey_id: str) -> pd.DataFrame:
    """Return the most recent pipeline run for one survey."""
    query = text("""
        SELECT run_id, status, started_at, completed_at,
               clean_response_file, question_metadata_file,
               quality_log_file
        FROM pipeline_runs
        WHERE survey_id = :survey_id
        ORDER BY started_at DESC NULLS LAST, created_at DESC
        LIMIT 1
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn, params={"survey_id": survey_id})


if __name__ == "__main__":
    print(get_surveys().to_string(index=False))
