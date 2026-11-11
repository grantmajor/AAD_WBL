from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, text

from config_v2 import DATABASE_URL, RESPONSE_SYSTEM_COLUMNS, canonical_choice_tag, choice_slug, parse_bool


def nullable(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(pd, "isna") and pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def load_csv(path: str | Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=object, keep_default_na=True)


def validate_inputs(
    responses: pd.DataFrame,
    questions: pd.DataFrame,
    choices: pd.DataFrame,
) -> None:
    required_response_columns = {"response_id", "recorded_date", "finished"}
    missing = required_response_columns - set(responses.columns)
    if missing:
        raise ValueError(f"Responses file is missing columns: {sorted(missing)}")
    if responses.empty:
        raise ValueError("Responses file is empty.")
    if questions.empty:
        raise ValueError("Questions file is empty.")
    if responses["response_id"].isna().any():
        raise ValueError("Responses file contains missing response IDs.")
    duplicate_ids = responses.loc[responses["response_id"].duplicated(keep=False), "response_id"].astype(str).unique().tolist()
    if duplicate_ids:
        raise ValueError(f"Responses file contains duplicate response IDs: {duplicate_ids[:10]}")


def upsert_survey(
    conn,
    survey_id: str,
    survey_name: str | None,
    survey_family_key: str | None,
    source_system: str,
    source_survey_id: str | None = None,
) -> None:
    conn.execute(
        text("""
            INSERT INTO surveys
                (survey_id, survey_name, survey_family_key, source_system, source_survey_id)
            VALUES
                (:survey_id, :survey_name, :survey_family_key, :source_system, :source_survey_id)
            ON CONFLICT (survey_id) DO UPDATE SET
                survey_name = COALESCE(EXCLUDED.survey_name, surveys.survey_name),
                survey_family_key = COALESCE(EXCLUDED.survey_family_key, surveys.survey_family_key),
                source_system = COALESCE(EXCLUDED.source_system, surveys.source_system),
                source_survey_id = COALESCE(EXCLUDED.source_survey_id, surveys.source_survey_id),
                updated_at = NOW()
        """),
        {
            "survey_id": survey_id,
            "survey_name": survey_name,
            "survey_family_key": survey_family_key,
            "source_system": source_system,
            "source_survey_id": source_survey_id or survey_id,
        },
    )


def insert_metadata(conn, survey_id: str, questions: pd.DataFrame, choices: pd.DataFrame) -> None:
    for row in questions.to_dict("records"):
        params = {key: nullable(value) for key, value in row.items()}
        params["survey_id"] = survey_id
        params["is_displayable"] = parse_bool(params.get("is_displayable"))
        params["is_multi_select"] = parse_bool(params.get("is_multi_select"))
        conn.execute(
            text("""
                INSERT INTO survey_questions
                    (survey_id, question_id, source_system, source_survey_id, source_question_id,
                     export_tag, source_export_tag, canonical_export_tag, parent_export_tag,
                     question_text, question_type, question_order, is_displayable,
                     is_multi_select, analysis_category, analysis_name, updated_at)
                VALUES
                    (:survey_id, :question_id, :source_system, :source_survey_id, :source_question_id,
                     :export_tag, :source_export_tag, :canonical_export_tag, :parent_export_tag,
                     :question_text, :question_type, :question_order, :is_displayable,
                     :is_multi_select, :analysis_category, :analysis_name, NOW())
                ON CONFLICT (survey_id, question_id) DO UPDATE SET
                    source_system = EXCLUDED.source_system,
                    source_survey_id = EXCLUDED.source_survey_id,
                    source_question_id = EXCLUDED.source_question_id,
                    export_tag = EXCLUDED.export_tag,
                    source_export_tag = EXCLUDED.source_export_tag,
                    canonical_export_tag = EXCLUDED.canonical_export_tag,
                    parent_export_tag = EXCLUDED.parent_export_tag,
                    question_text = EXCLUDED.question_text,
                    question_type = EXCLUDED.question_type,
                    question_order = EXCLUDED.question_order,
                    is_displayable = EXCLUDED.is_displayable,
                    is_multi_select = EXCLUDED.is_multi_select,
                    analysis_category = EXCLUDED.analysis_category,
                    analysis_name = EXCLUDED.analysis_name,
                    updated_at = NOW()
            """),
            params,
        )

    for row in choices.to_dict("records"):
        params = {key: nullable(value) for key, value in row.items()}
        params["survey_id"] = survey_id
        params["text_entry"] = parse_bool(params.get("text_entry"))
        conn.execute(
            text("""
                INSERT INTO question_choices
                    (survey_id, question_id, source_system, source_survey_id, source_question_id,
                     export_tag, source_export_tag, canonical_export_tag,
                     choice_id, choice_text, text_entry, choice_order, updated_at)
                VALUES
                    (:survey_id, :question_id, :source_system, :source_survey_id, :source_question_id,
                     :export_tag, :source_export_tag, :canonical_export_tag,
                     :choice_id, :choice_text, :text_entry, :choice_order, NOW())
                ON CONFLICT (survey_id, question_id, choice_id) DO UPDATE SET
                    source_system = EXCLUDED.source_system,
                    source_survey_id = EXCLUDED.source_survey_id,
                    source_question_id = EXCLUDED.source_question_id,
                    export_tag = EXCLUDED.export_tag,
                    source_export_tag = EXCLUDED.source_export_tag,
                    canonical_export_tag = EXCLUDED.canonical_export_tag,
                    choice_text = EXCLUDED.choice_text,
                    text_entry = EXCLUDED.text_entry,
                    choice_order = EXCLUDED.choice_order,
                    updated_at = NOW()
            """),
            params,
        )


def build_choice_source_lookup(choices: pd.DataFrame, questions: pd.DataFrame) -> dict[str, dict[str, str]]:
    question_rows = questions.to_dict("records")
    question_source = {row.get("question_id"): row.get("source_export_tag") for row in question_rows}
    question_native_id = {row.get("question_id"): row.get("source_question_id") for row in question_rows}
    lookup: dict[str, dict[str, str]] = {}
    for row in choices.to_dict("records"):
        parent_canonical = row.get("canonical_export_tag")
        choice_text = row.get("choice_text")
        source_system = row.get("source_system")
        parent_source = row.get("source_export_tag") or question_source.get(row.get("question_id"))
        parent_native_id = row.get("source_question_id") or question_native_id.get(row.get("question_id"))
        choice_id = row.get("choice_id")
        if not parent_canonical or not choice_text or not parent_source:
            continue
        canonical = canonical_choice_tag(str(parent_canonical), str(choice_text))
        if source_system == "qualtrics" and choice_id:
            source_export_tag = f"{parent_source}_{choice_id}"
        else:
            source_export_tag = f"{parent_source}__{choice_slug(choice_text)}"
        lookup[canonical] = {
            "source_export_tag": source_export_tag,
            "source_question_id": str(parent_native_id) if parent_native_id else None,
        }
    return lookup


def insert_responses(
    conn,
    survey_id: str,
    source_system: str,
    responses: pd.DataFrame,
    questions: pd.DataFrame,
    choices: pd.DataFrame,
    run_id: str,
) -> tuple[int, int]:
    question_rows = questions.to_dict("records")
    question_lookup = {
        str(row["canonical_export_tag"]): row
        for row in question_rows
        if row.get("canonical_export_tag")
    }
    choice_source_lookup = build_choice_source_lookup(choices, questions)

    response_rows: list[dict[str, Any]] = []
    answer_rows: list[dict[str, Any]] = []
    response_ids: list[str] = []

    for record in responses.to_dict("records"):
        response_id = nullable(record.get("response_id"))
        if response_id is None:
            continue
        response_id = str(response_id)
        response_ids.append(response_id)

        recorded = nullable(record.get("recorded_date"))
        if recorded is not None:
            recorded = pd.to_datetime(recorded, errors="coerce")
            recorded = None if pd.isna(recorded) else recorded.to_pydatetime()

        duration = nullable(record.get("duration_in_seconds"))
        try:
            duration = int(float(duration)) if duration is not None else None
        except (TypeError, ValueError):
            duration = None

        response_rows.append(
            {
                "survey_id": survey_id,
                "response_id": response_id,
                "source_system": source_system,
                "recorded_date": recorded,
                "finished": parse_bool(record.get("finished")),
                "duration_in_seconds": duration,
                "distribution_channel": nullable(record.get("distribution_channel")),
                "run_id": run_id,
            }
        )

        for column, answer in record.items():
            if column in RESPONSE_SYSTEM_COLUMNS:
                continue
            answer = nullable(answer)
            if answer is None or str(answer).strip() == "":
                continue

            parent = str(column).split("__", 1)[0]
            question_row = question_lookup.get(parent)
            if not question_row:
                continue

            choice_info = choice_source_lookup.get(str(column), {})
            source_export_tag = (
                choice_info.get("source_export_tag")
                or question_row.get("source_export_tag")
                or question_row.get("export_tag")
                or str(column)
            )
            source_question_id = (
                choice_info.get("source_question_id")
                or question_row.get("source_question_id")
                or question_row.get("question_id")
            )
            answer_rows.append(
                {
                    "survey_id": survey_id,
                    "response_id": response_id,
                    "question_id": question_row.get("question_id"),
                    "source_system": source_system,
                    "source_question_id": source_question_id,
                    "export_tag": source_export_tag,
                    "source_export_tag": source_export_tag,
                    "canonical_export_tag": str(column),
                    "answer_value": str(answer).strip(),
                }
            )

    if response_ids:
        conn.execute(
            text("""
                DELETE FROM survey_answers
                WHERE survey_id = :survey_id
                  AND response_id = ANY(CAST(:response_ids AS TEXT[]))
            """),
            {"survey_id": survey_id, "response_ids": response_ids},
        )

    if response_rows:
        conn.execute(
            text("""
                INSERT INTO survey_responses
                    (survey_id, response_id, source_system, recorded_date, finished,
                     duration_in_seconds, distribution_channel, run_id)
                VALUES
                    (:survey_id, :response_id, :source_system, :recorded_date, :finished,
                     :duration_in_seconds, :distribution_channel, :run_id)
                ON CONFLICT (survey_id, response_id) DO UPDATE SET
                    source_system = EXCLUDED.source_system,
                    recorded_date = EXCLUDED.recorded_date,
                    finished = EXCLUDED.finished,
                    duration_in_seconds = EXCLUDED.duration_in_seconds,
                    distribution_channel = EXCLUDED.distribution_channel,
                    run_id = EXCLUDED.run_id
            """),
            response_rows,
        )

    if answer_rows:
        conn.execute(
            text("""
                INSERT INTO survey_answers
                    (survey_id, response_id, question_id, source_system, source_question_id,
                     export_tag, source_export_tag, canonical_export_tag, answer_value)
                VALUES
                    (:survey_id, :response_id, :question_id, :source_system, :source_question_id,
                     :export_tag, :source_export_tag, :canonical_export_tag, :answer_value)
                ON CONFLICT (survey_id, response_id, canonical_export_tag) DO UPDATE SET
                    question_id = EXCLUDED.question_id,
                    source_system = EXCLUDED.source_system,
                    source_question_id = EXCLUDED.source_question_id,
                    export_tag = EXCLUDED.export_tag,
                    source_export_tag = EXCLUDED.source_export_tag,
                    answer_value = EXCLUDED.answer_value,
                    loaded_at = NOW()
            """),
            answer_rows,
        )

    return len(response_rows), len(answer_rows)


def insert_quality_log(conn, survey_id: str, source_system: str, run_id: str, path: str | None) -> None:
    if not path:
        return
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    conn.execute(
        text("""
            INSERT INTO data_quality_logs
                (survey_id, run_id, source_system, operation, total_rows, total_columns,
                 duplicate_response_ids, missing_response_ids, log_json, log_json_file)
            VALUES
                (:survey_id, :run_id, :source_system, :operation, :total_rows, :total_columns,
                 :duplicate_response_ids, :missing_response_ids, CAST(:log_json AS JSONB), :log_json_file)
        """),
        {
            "survey_id": survey_id,
            "run_id": run_id,
            "source_system": source_system,
            "operation": payload.get("operation", "quality_check"),
            "total_rows": payload.get("total_rows"),
            "total_columns": payload.get("total_columns") or len(payload.get("columns", [])),
            "duplicate_response_ids": payload.get("duplicate_response_ids"),
            "missing_response_ids": payload.get("missing_response_ids"),
            "log_json": json.dumps(payload),
            "log_json_file": path,
        },
    )


def ingest(
    *,
    survey_id: str,
    source_system: str,
    survey_name: str | None,
    survey_family_key: str | None,
    responses_path: str,
    questions_path: str,
    choices_path: str,
    raw_metadata_path: str | None = None,
    raw_responses_path: str | None = None,
    header_map_path: str | None = None,
    quality_log_path: str | None = None,
    pipeline_log_path: str | None = None,
) -> None:
    responses = load_csv(responses_path)
    questions = load_csv(questions_path)
    choices = load_csv(choices_path)
    validate_inputs(responses, questions, choices)

    source_survey_id = None
    if "source_survey_id" in questions.columns and not questions.empty:
        non_null = questions["source_survey_id"].dropna().astype(str)
        source_survey_id = non_null.iloc[0] if not non_null.empty else None

    engine = create_engine(DATABASE_URL, connect_args={"connect_timeout": 5})
    with engine.begin() as conn:
        upsert_survey(conn, survey_id, survey_name, survey_family_key, source_system, source_survey_id=source_survey_id)
        run_id = conn.execute(
            text("""
                INSERT INTO pipeline_runs
                    (survey_id, source_system, started_at, status,
                     raw_metadata_file, raw_response_file, clean_response_file,
                     header_map_file, question_metadata_file, choice_metadata_file,
                     quality_log_file, pipeline_log_file)
                VALUES
                    (:survey_id, :source_system, NOW(), 'started',
                     :raw_metadata_file, :raw_response_file, :clean_response_file,
                     :header_map_file, :question_metadata_file, :choice_metadata_file,
                     :quality_log_file, :pipeline_log_file)
                RETURNING run_id
            """),
            {
                "survey_id": survey_id,
                "source_system": source_system,
                "raw_metadata_file": raw_metadata_path,
                "raw_response_file": raw_responses_path,
                "clean_response_file": responses_path,
                "header_map_file": header_map_path,
                "question_metadata_file": questions_path,
                "choice_metadata_file": choices_path,
                "quality_log_file": quality_log_path,
                "pipeline_log_file": pipeline_log_path,
            },
        ).scalar_one()

    try:
        with engine.begin() as conn:
            insert_metadata(conn, survey_id, questions, choices)
            response_count, answer_count = insert_responses(
                conn=conn,
                survey_id=survey_id,
                source_system=source_system,
                responses=responses,
                questions=questions,
                choices=choices,
                run_id=str(run_id),
            )
            insert_quality_log(conn, survey_id, source_system, str(run_id), quality_log_path)
    except Exception:
        with engine.begin() as conn:
            conn.execute(
                text("""
                    UPDATE pipeline_runs
                    SET status = 'failed', completed_at = NOW()
                    WHERE run_id = :run_id
                """),
                {"run_id": run_id},
            )
        raise

    with engine.begin() as conn:
        conn.execute(
            text("""
                UPDATE pipeline_runs
                SET status = 'completed', completed_at = NOW()
                WHERE run_id = :run_id
            """),
            {"run_id": run_id},
        )

    print(f"Loaded {response_count} responses and {answer_count} answers; run_id={run_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Load standardized survey pipeline outputs into PostgreSQL.")
    parser.add_argument("--survey-id", required=True)
    parser.add_argument("--source-system", required=True)
    parser.add_argument("--survey-name")
    parser.add_argument("--survey-family-key")
    parser.add_argument("--responses", required=True)
    parser.add_argument("--questions", required=True)
    parser.add_argument("--choices", required=True)
    parser.add_argument("--raw-metadata")
    parser.add_argument("--raw-responses")
    parser.add_argument("--header-map")
    parser.add_argument("--quality-log")
    parser.add_argument("--pipeline-log")
    args = parser.parse_args()

    ingest(
        survey_id=args.survey_id,
        source_system=args.source_system,
        survey_name=args.survey_name,
        survey_family_key=args.survey_family_key,
        responses_path=args.responses,
        questions_path=args.questions,
        choices_path=args.choices,
        raw_metadata_path=args.raw_metadata,
        raw_responses_path=args.raw_responses,
        header_map_path=args.header_map,
        quality_log_path=args.quality_log,
        pipeline_log_path=args.pipeline_log,
    )


if __name__ == "__main__":
    main()
