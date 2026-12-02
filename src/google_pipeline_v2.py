from __future__ import annotations

import argparse
import json
from datetime import datetime
from typing import Any

from config_v2 import (
    LOG_ROOT,
    PROCESSED_ROOT,
    RAW_ROOT,
    SHEET_ID,
    SOURCE_GOOGLE_FORMS,
    build_output_path,
    env_str,
    survey_family_key,
)
from google_forms_v2 import (
    RANGES,
    get_form_definition,
    get_forms_service,
    get_google_credentials,
    get_sheet_values,
    get_sheets_service,
)
from google_forms_metadata_v2 import export_metadata, extract_choice_rows, extract_question_rows, get_survey_id, get_survey_name
from google_forms_responses_v2 import clean_response_data, export_frame, log_data_quality


def resolve_range_name(range_name: str | None = None, range_key: str | None = None) -> str:
    if range_name:
        return range_name
    env_range = env_str("GOOGLE_SHEET_RANGE")
    if env_range:
        return env_range

    selected_key = range_key or env_str("GOOGLE_SHEET_RANGE_KEY")
    if selected_key:
        if selected_key not in RANGES:
            valid = ", ".join(sorted(RANGES))
            raise ValueError(f"Unknown Google Sheets range key '{selected_key}'. Valid keys: {valid}")
        return RANGES[selected_key]
    if len(RANGES) == 1:
        return next(iter(RANGES.values()))
    valid = ", ".join(sorted(RANGES))
    raise ValueError(f"A Google Sheets range is required. Valid keys: {valid}")


def write_pipeline_log(payload: dict[str, Any], survey_id: str, run_time: datetime | None = None) -> str:
    path = build_output_path(LOG_ROOT, SOURCE_GOOGLE_FORMS, "pipeline", survey_id, "pipeline_log", "json", run_time)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return str(path)


def run_google_pipeline(
    *,
    form_id: str | None = None,
    spreadsheet_id: str | None = None,
    range_name: str | None = None,
    range_key: str | None = None,
    registry_path: str | None = None,
    keep_unknown_columns: bool = False,
    run_time: datetime | None = None,
) -> dict[str, str]:
    run_time = run_time or datetime.now()
    started_at = run_time.isoformat()

    form_id = form_id or env_str("FORM_ID")
    spreadsheet_id = spreadsheet_id or env_str("SHEET_ID") or SHEET_ID
    resolved_range = resolve_range_name(range_name=range_name, range_key=range_key)

    if not form_id:
        raise ValueError("A Google Form ID is required.")
    if not spreadsheet_id:
        raise ValueError("A Google Sheet ID is required.")

    creds = get_google_credentials()
    forms_service = get_forms_service(creds)
    sheets_service = get_sheets_service(creds)

    form_json = get_form_definition(forms_service, form_id)
    survey_id = get_survey_id(form_json) or form_id
    survey_name = get_survey_name(form_json)
    family_key = survey_family_key(survey_id, survey_name)

    values = get_sheet_values(sheets_service, spreadsheet_id, resolved_range)
    question_rows = extract_question_rows(form_json, registry_path=registry_path)
    choice_rows = extract_choice_rows(form_json, question_rows=question_rows, registry_path=registry_path)

    question_path, choice_path, raw_metadata_path = export_metadata(
        form_json=form_json,
        run_time=run_time,
        registry_path=registry_path,
    )
    header_map, clean_df = clean_response_data(
        values=values,
        question_rows=question_rows,
        choice_rows=choice_rows,
        survey_id=survey_id,
        survey_family_key=family_key,
        keep_unknown_columns=keep_unknown_columns,
    )

    raw_response_path = export_frame(clean_df.copy(), survey_id, "raw_responses", RAW_ROOT, run_time)
    header_map_path = export_frame(header_map, survey_id, "header_map", PROCESSED_ROOT, run_time)
    clean_response_path = export_frame(clean_df, survey_id, "clean_responses", PROCESSED_ROOT, run_time)
    quality_log_path = log_data_quality(clean_df, survey_id, family_key, run_time)

    payload = {
        "source_system": SOURCE_GOOGLE_FORMS,
        "survey_id": survey_id,
        "survey_family_key": family_key,
        "survey_name": survey_name,
        "status": "completed",
        "started_at": started_at,
        "completed_at": datetime.now().isoformat(),
        "files": {
            "raw_metadata": raw_metadata_path,
            "raw_responses": raw_response_path,
            "questions": question_path,
            "choices": choice_path,
            "header_map": header_map_path,
            "clean_responses": clean_response_path,
            "quality_log": quality_log_path,
        },
        "counts": {
            "question_rows": len(question_rows),
            "choice_rows": len(choice_rows),
            "response_rows": len(clean_df),
        },
    }
    pipeline_log_path = write_pipeline_log(payload, survey_id, run_time)

    return {
        "source_system": SOURCE_GOOGLE_FORMS,
        "survey_id": survey_id,
        "survey_family_key": family_key,
        "survey_name": survey_name,
        "raw_metadata": raw_metadata_path,
        "raw_responses": raw_response_path,
        "questions": question_path,
        "choices": choice_path,
        "header_map": header_map_path,
        "responses": clean_response_path,
        "quality_log": quality_log_path,
        "pipeline_log": pipeline_log_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the standardized Google Forms pipeline.")
    parser.add_argument("--form-id")
    parser.add_argument("--spreadsheet-id")
    parser.add_argument("--range-name")
    parser.add_argument("--range-key")
    parser.add_argument("--registry-path")
    parser.add_argument("--keep-unknown-columns", action="store_true")
    args = parser.parse_args()

    result = run_google_pipeline(
        form_id=args.form_id,
        spreadsheet_id=args.spreadsheet_id,
        range_name=args.range_name,
        range_key=args.range_key,
        registry_path=args.registry_path,
        keep_unknown_columns=args.keep_unknown_columns,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
