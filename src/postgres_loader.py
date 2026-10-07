from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from typing import Any
import pandas as pd
from sqlalchemy import create_engine, text
from config import DATABASE_URL, FINAL_SYS_COLS, normalize_export_tag, question_parent_tag


# USAGE: In the terminal run this cmd: 
# python src/postgres_loader.py --survey-id <survey_id> --responses "<path to processed response .csv>" --questions "<path to processed metadata - questions .csv>" --choices "<path to processed metadata - choices>" --quality_log "<path to data quality log .json>"



def nullable(value: Any) -> Any:
    if value is None or pd.isna(value):
        return None

    return value.item() if hasattr(value, 'item') else value

def parse_bool(value: Any) -> bool | None:
    value = nullable(value)

    if value is None:
        return None
    if isinstance(value, bool):
        return value

    value = str(value).strip().lower()

    if value in {"true", "1", "yes", "y"}:
        return True

    if value in {"false", "0", "no", "n"}:
        return False

def load_csv(path: str | Path) -> pd.DataFrame:
    return pd.read_csv(
        path,
        dtype=object,
        keep_default_na=True,
    )

def validate_inputs(responses: pd.DataFrame, questions: pd.DataFrame, choices: pd.DataFrame) -> None:
    required_response_cols = {'response_id',
                              'recorded_date',
                              'finished'}

    missing = required_response_cols - set(responses.columns)

    if missing:
        raise ValueError(f"Responses file is missing columns: {sorted(missing)}")

    if responses.empty:
        raise ValueError("Responses file is empty")

    if questions.empty:
        raise ValueError("Questions file is empty")

    if choices.empty:
        print("WARNING: choices file is empty")
        
    if responses['response_id'].isna().any():
        raise ValueError("Responses File contains missing response IDs.")

    duplicate_ids = responses.loc[
        responses['response_id'].duplicated(keep=False),
        'response_id'
    ].astype(str).unique().tolist()

    if duplicate_ids:
        preview = duplicate_ids[:10]
        suffix = '...' if len(duplicate_ids) > 10 else ''
        raise ValueError(f"Responses file contains duplicate response IDs: {preview}{suffix}")

def upsert_survey(conn, survey_id: str, survey_name: str | None = None,) -> None:
    conn.execute(
        text("""
            INSERT INTO surveys (survey_id, survey_name)
            VALUES (:survey_id, :survey_name)
            ON CONFLICT (survey_id) DO UPDATE
            SET survey_name = COALESCE(
                    EXCLUDED.survey_name,
                    surveys.survey_name
                    ),
                    updated_at = NOW()
        """),
        {
            "survey_id": survey_id,
            "survey_name": survey_name,
        },
    )

def insert_metadata(conn, survey_id: str, questions: pd.DataFrame, choices: pd.DataFrame) -> None:
    for row in questions.to_dict("records"):
        params = {
            key: nullable(value)
            for key, value in row.items()
        }
        params['survey_id'] = survey_id
        params['export_tag'] = (
            normalize_export_tag(params['export_tag'])
            if params.get('export_tag')
            else None
        )
    
        conn.execute(
            text("""
                INSERT INTO survey_questions
                    (survey_id, question_id, export_tag, question_text, question_type)
                VALUES
                    (:survey_id, :question_id, :export_tag, :question_text, :question_type)
                ON CONFLICT (survey_id, question_id)
                DO UPDATE SET
                    export_tag = EXCLUDED.export_tag,
                    question_text = EXCLUDED.question_text,
                    question_type = EXCLUDED.question_type
            """),
            params,
        )

    for row in choices.to_dict("records"):
        params = {
            key: nullable(value)
            for key, value in row.items()
        }

        params['survey_id'] = survey_id
        params['export_tag'] = (
            normalize_export_tag(params['export_tag'])
            if params.get('export_tag')
            else None
        )
        params['text_entry'] = parse_bool(params.get('text_entry'))

        conn.execute(
            text("""
            INSERT INTO question_choices
                (survey_id, question_id, export_tag,
                choice_id, choice_text, text_entry)
            VALUES
                (:survey_id, :question_id, :export_tag,
                :choice_id, :choice_text, :text_entry)
            ON CONFLICT (survey_id, question_id, choice_id)
            DO UPDATE SET
                export_tag = EXCLUDED.export_tag,
                choice_text = EXCLUDED.choice_text,
                text_entry = EXCLUDED.text_entry
        """),
        params,
    )

def insert_responses(
    conn,
    survey_id: str,
    responses: pd.DataFrame,
    run_id: str,
    questions: pd.DataFrame,
) -> tuple[int, int]:
    """Upsert response records and their metadata-matched answer columns."""
    export_tags = questions["export_tag"].dropna().astype(str).tolist()
    matched_columns = [
        column
        for column in responses.columns
        if column not in FINAL_SYS_COLS
        and question_parent_tag(column, export_tags) is not None
    ]

    if not matched_columns:
        raise ValueError(
            "No cleaned response columns match the question metadata export tags. "
            "Inspect the processed responses and questions CSV files."
        )

    response_rows: list[dict[str, Any]] = []
    answer_rows: list[dict[str, Any]] = []
    response_ids: set[str] = set()

    for record in responses.to_dict("records"):
        response_id = nullable(record.get("response_id"))
        if response_id is None:
            continue

        response_id = str(response_id)
        response_ids.add(response_id)

        recorded = nullable(record.get("recorded_date"))
        if recorded is not None:
            recorded = pd.to_datetime(recorded, errors="coerce")
            recorded = None if pd.isna(recorded) else recorded.to_pydatetime()

        duration = nullable(record.get("duration_in_seconds"))
        try:
            duration = int(float(duration)) if duration is not None else None
        except (TypeError, ValueError):
            duration = None

        response_rows.append({
            "survey_id": survey_id,
            "response_id": response_id,
            "recorded_date": recorded,
            "finished": parse_bool(record.get("finished")),
            "duration_in_seconds": duration,
            "distribution_channel": nullable(record.get("distribution_channel")),
            "run_id": run_id,
        })

        for response_column in matched_columns:
            answer = nullable(record.get(response_column))
            if answer is None or not str(answer).strip():
                continue

            answer_rows.append({
                "survey_id": survey_id,
                "response_id": response_id,
                # Preserve the concrete exported column, such as q5_2. The
                # dashboard maps it back to the longest matching parent tag.
                "export_tag": normalize_export_tag(response_column),
                "answer_value": str(answer).strip(),
            })

    if response_ids:
        conn.execute(
            text("""
                DELETE FROM survey_responses
                WHERE survey_id = :survey_id
                  AND NOT (response_id = ANY(CAST(:response_ids AS TEXT[])))
            """),
            {"survey_id": survey_id, "response_ids": list(response_ids)},
        )
        conn.execute(
            text("""
                DELETE FROM survey_answers
                WHERE survey_id = :survey_id
                  AND response_id = ANY(CAST(:response_ids AS TEXT[]))
            """),
            {"survey_id": survey_id, "response_ids": list(response_ids)},
        )

    if response_rows:
        conn.execute(
            text("""
                INSERT INTO survey_responses
                    (survey_id, response_id, recorded_date, finished,
                     duration_in_seconds, distribution_channel, run_id)
                VALUES
                    (:survey_id, :response_id, :recorded_date, :finished,
                     :duration_in_seconds, :distribution_channel, :run_id)
                ON CONFLICT (survey_id, response_id)
                DO UPDATE SET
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
                    (survey_id, response_id, export_tag, answer_value)
                VALUES
                    (:survey_id, :response_id, :export_tag, :answer_value)
                ON CONFLICT (survey_id, response_id, export_tag)
                DO UPDATE SET
                    answer_value = EXCLUDED.answer_value,
                    loaded_at = NOW()
            """),
            answer_rows,
        )

    return len(response_rows), len(answer_rows)


def insert_quality_log(conn, survey_id: str, run_id: str, path: str | None) -> None:
    if not path:
        return

    data = json.loads(Path(path).read_text(encoding='utf-8'))
    missing = data.get('missing_values_by_column', {})
    conn.execute(
        text("""
            INSERT INTO data_quality_logs
                (survey_id, run_id, operation, total_rows, total_columns, duplicate_response_ids, missing_response_ids, log_json, log_json_file)
            VALUES
                (:survey_id, :run_id, :operation, :total_rows, :total_columns, :duplicate_response_ids, :missing_response_ids, CAST (:log_json as JSONB), :log_json_file)

        """),

        {
            'survey_id': survey_id,
            'run_id': run_id,
            'operation': data.get('operation', 'quality check'),
            'total_rows': data.get('total_rows'),
            'total_columns': len(data.get('columns', [])),
            'duplicate_response_ids': data.get('duplicate_response_ids'),
            'missing_response_ids': missing.get('response_id', 0),
            'log_json': json.dumps(data),
            'log_json_file': str(path),
        },
    )

def ingest(
    survey_id: str,
    responses_path: str,
    questions_path: str,
    choices_path: str,
    quality_log_path: str | None = None) -> None:

    responses = load_csv(responses_path)
    questions = load_csv(questions_path)
    choices = load_csv(choices_path)
    validate_inputs(responses, questions, choices)

    engine = create_engine(
        DATABASE_URL,
        connect_args={"connect_timeout": 5},
    )

    # Commit the run record separately so it survives a later load failure.
    with engine.begin() as conn:
        upsert_survey(conn, survey_id)
        run_id = conn.execute(
            text("""
                INSERT INTO pipeline_runs
                    (survey_id, started_at, status,
                     clean_response_file, question_metadata_file,
                     quality_log_file)
                VALUES
                    (:survey_id, NOW(), 'started',
                     :responses, :questions, :quality_log)
                RETURNING run_id
            """),
            {
                "survey_id": survey_id,
                "responses": responses_path,
                "questions": questions_path,
                "quality_log": quality_log_path,
            },
        ).scalar_one()

    try:
        with engine.begin() as conn:
            insert_metadata(conn, survey_id, questions, choices)
            response_count, answer_count = insert_responses(
                conn, survey_id, responses, run_id, questions
            )
            insert_quality_log(conn, survey_id, str(run_id), quality_log_path)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--survey-id', required=True)
    parser.add_argument('--responses', required=True)
    parser.add_argument('--questions', required=True)
    parser.add_argument('--choices', required=True)
    parser.add_argument('--quality-log')
    args = parser.parse_args()

    ingest(
        survey_id=args.survey_id,
        responses_path=args.responses,
        questions_path=args.questions,
        choices_path=args.choices,
        quality_log_path=args.quality_log
    )

if __name__ == '__main__':
    main()
