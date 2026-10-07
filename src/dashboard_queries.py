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


def _date_params(start_date: date | None, end_date: date | None) -> dict[str, Any]:
    return {"start_date": start_date, "end_date": end_date}


def get_surveys() -> pd.DataFrame:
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
    query = text("""
        SELECT
            recorded_date::date AS response_date,
            COUNT(*) AS response_count,
            COUNT(*) FILTER (WHERE finished IS TRUE) AS completed_count,
            ROUND(AVG(duration_in_seconds)::numeric, 1)
                AS average_duration_seconds
        FROM survey_responses
        WHERE survey_id = :survey_id
          AND (CAST(:start_date AS date) IS NULL
               OR recorded_date >= CAST(:start_date AS date))
          AND (CAST(:end_date AS date) IS NULL
               OR recorded_date < CAST(:end_date AS date) + INTERVAL '1 day')
        GROUP BY recorded_date::date
        ORDER BY response_date
    """)
    params = {"survey_id": survey_id, **_date_params(start_date, end_date)}
    with engine.connect() as conn:
        return pd.read_sql(query, conn, params=params)


def get_question_catalog(survey_id: str) -> pd.DataFrame:
    """Return concrete answer columns that contain loaded answer data."""
    query = text("""
        WITH answer_tags AS (
            SELECT DISTINCT survey_id, export_tag
            FROM survey_answers
            WHERE survey_id = :survey_id
              AND NULLIF(TRIM(answer_value), '') IS NOT NULL
        )
        SELECT
            COALESCE(q.question_id, tags.export_tag) AS question_id,
            tags.export_tag,
            CASE
                WHEN q.export_tag IS NOT NULL
                 AND LOWER(TRIM(q.export_tag)) <> LOWER(TRIM(tags.export_tag))
                THEN CONCAT(
                    COALESCE(NULLIF(TRIM(q.question_text), ''), q.export_tag),
                    ' [', tags.export_tag, ']'
                )
                ELSE COALESCE(
                    NULLIF(TRIM(q.question_text), ''),
                    tags.export_tag
                )
            END AS question_text,
            q.question_type
        FROM answer_tags AS tags
        LEFT JOIN LATERAL (
            SELECT
                sq.question_id,
                sq.export_tag,
                sq.question_text,
                sq.question_type
            FROM survey_questions AS sq
            WHERE sq.survey_id = tags.survey_id
              AND NULLIF(TRIM(sq.export_tag), '') IS NOT NULL
              AND (
                    LOWER(TRIM(tags.export_tag)) = LOWER(TRIM(sq.export_tag))
                    OR LEFT(
                        LOWER(TRIM(tags.export_tag)),
                        LENGTH(TRIM(sq.export_tag)) + 1
                    ) = LOWER(TRIM(sq.export_tag)) || '_'
                  )
            ORDER BY LENGTH(TRIM(sq.export_tag)) DESC
            LIMIT 1
        ) AS q ON TRUE
        ORDER BY question_text, tags.export_tag
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn, params={"survey_id": survey_id})


def get_question_options(survey_id: str) -> pd.DataFrame:
    return get_question_catalog(survey_id)


def get_question_distribution(
    survey_id: str,
    export_tag: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    """Aggregate one concrete answer column selected by the dashboard."""
    query = text("""
        SELECT
            COALESCE(q.question_id, a.export_tag) AS question_id,
            a.export_tag,
            COALESCE(NULLIF(TRIM(q.question_text), ''), a.export_tag)
                AS question_text,
            q.question_type,
            TRIM(a.answer_value) AS answer_value,
            COUNT(*) AS answer_count
        FROM survey_answers AS a
        JOIN survey_responses AS r
          ON r.survey_id = a.survey_id
         AND r.response_id = a.response_id
        LEFT JOIN LATERAL (
            SELECT
                sq.question_id,
                sq.export_tag,
                sq.question_text,
                sq.question_type
            FROM survey_questions AS sq
            WHERE sq.survey_id = a.survey_id
              AND NULLIF(TRIM(sq.export_tag), '') IS NOT NULL
              AND (
                    LOWER(TRIM(a.export_tag)) = LOWER(TRIM(sq.export_tag))
                    OR LEFT(
                        LOWER(TRIM(a.export_tag)),
                        LENGTH(TRIM(sq.export_tag)) + 1
                    ) = LOWER(TRIM(sq.export_tag)) || '_'
                  )
            ORDER BY LENGTH(TRIM(sq.export_tag)) DESC
            LIMIT 1
        ) AS q ON TRUE
        WHERE a.survey_id = :survey_id
          AND LOWER(TRIM(a.export_tag)) = LOWER(TRIM(:export_tag))
          AND NULLIF(TRIM(a.answer_value), '') IS NOT NULL
          AND (CAST(:start_date AS date) IS NULL
               OR r.recorded_date >= CAST(:start_date AS date))
          AND (CAST(:end_date AS date) IS NULL
               OR r.recorded_date < CAST(:end_date AS date) + INTERVAL '1 day')
        GROUP BY q.question_id, a.export_tag, q.question_text,
                 q.question_type, TRIM(a.answer_value)
        ORDER BY answer_count DESC, answer_value
    """)
    params = {
        "survey_id": survey_id,
        "export_tag": export_tag,
        **_date_params(start_date, end_date),
    }
    with engine.connect() as conn:
        return pd.read_sql(query, conn, params=params)


def get_question_summary(
    survey_id: str,
    export_tag: str,
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    return get_question_distribution(survey_id, export_tag, start_date, end_date)


def get_geography_candidates(survey_id: str) -> pd.DataFrame:
    """Return loaded answer values with their nearest metadata question."""
    query = text("""
        SELECT DISTINCT
            COALESCE(q.question_id, a.export_tag) AS question_id,
            a.export_tag,
            COALESCE(NULLIF(TRIM(q.question_text), ''), a.export_tag)
                AS question_text,
            q.question_type,
            TRIM(a.answer_value) AS answer_value
        FROM survey_answers AS a
        LEFT JOIN LATERAL (
            SELECT
                sq.question_id,
                sq.export_tag,
                sq.question_text,
                sq.question_type
            FROM survey_questions AS sq
            WHERE sq.survey_id = a.survey_id
              AND NULLIF(TRIM(sq.export_tag), '') IS NOT NULL
              AND (
                    LOWER(TRIM(a.export_tag)) = LOWER(TRIM(sq.export_tag))
                    OR LEFT(
                        LOWER(TRIM(a.export_tag)),
                        LENGTH(TRIM(sq.export_tag)) + 1
                    ) = LOWER(TRIM(sq.export_tag)) || '_'
                  )
            ORDER BY LENGTH(TRIM(sq.export_tag)) DESC
            LIMIT 1
        ) AS q ON TRUE
        WHERE a.survey_id = :survey_id
          AND NULLIF(TRIM(a.answer_value), '') IS NOT NULL
        ORDER BY question_id, answer_value
    """)
    with engine.connect() as conn:
        return pd.read_sql(query, conn, params={"survey_id": survey_id})


def get_latest_pipeline_run(survey_id: str) -> pd.DataFrame:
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
