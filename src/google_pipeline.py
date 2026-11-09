from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from typing import Any

from google_forms import (
    RANGES,
    get_form_definition,
    get_forms_service,
    get_google_credentials,
    get_sheet_values,
    get_sheets_service,
)
from google_forms_metadata import (
    export_metadata,
    get_survey_id,
    get_survey_name,
    monthly_directory,
)
from google_forms_responses import (
    clean_response_data,
    export_responses,
    log_data_quality,
    sheet_values_to_frame,
)

RAW_METADATA_DIR = "data/raw/google_forms/metadata"
PROCESSED_METADATA_DIR = "data/processed/google_forms/metadata"
RAW_RESPONSE_DIR = "data/raw/google_forms/responses"
PROCESSED_RESPONSE_DIR = "data/processed/google_forms/responses"
SURVEY_HEADERS_DIR = "data/processed/google_forms/headers"
LOG_DATA_QUALITY_DIR = "data/logs/google_forms/quality"
LOG_PIPELINE_DIR = "data/logs/google_forms/pipeline"

SHOW_STATUS = False


def resolve_range_name(
    range_name: str | None = None,
    range_key: str | None = None,
) -> str:
    """Resolve a Sheets API range from an explicit name, key, or environment variable."""
    if range_name:
        return range_name

    env_range_name = os.getenv("GOOGLE_SHEET_RANGE")
    if env_range_name:
        return env_range_name

    selected_key = range_key or os.getenv("GOOGLE_SHEET_RANGE_KEY")
    if selected_key:
        if selected_key not in RANGES:
            valid = ", ".join(sorted(RANGES))
            raise ValueError(
                f"Unknown Google Forms range key '{selected_key}'. Valid keys: {valid}"
            )
        return RANGES[selected_key]

    if len(RANGES) == 1:
        return next(iter(RANGES.values()))

    valid = ", ".join(sorted(RANGES))
    raise ValueError(
        "A Google Sheets range is required. Provide range_name, range_key, "
        f"GOOGLE_SHEET_RANGE, or GOOGLE_SHEET_RANGE_KEY. Valid keys: {valid}"
    )


def write_pipeline_log(
    log_entry: dict[str, Any],
    output_dir: str = LOG_PIPELINE_DIR,
    run_time: datetime | None = None,
) -> str:
    """Write a compact pipeline-run log JSON file."""
    out_dir = monthly_directory(output_dir, run_time)
    timestamp = (run_time or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    filepath = out_dir / f"pipeline_log_{timestamp}.json"

    with open(filepath, "w", encoding="utf-8") as file:
        json.dump(log_entry, file, indent=4, default=str)

    return str(filepath)


def run_google_pipeline(
    form_id: str | None = None,
    spreadsheet_id: str | None = None,
    range_name: str | None = None,
    range_key: str | None = None,
    keep_unknown_columns: bool = False,
    run_time: datetime | None = None,
) -> dict[str, str]:
    """Fetch Google Form metadata + linked Sheet responses and export normalized files."""
    print("Starting Google Forms data pipeline...")

    run_time = run_time or datetime.now()
    start_time = run_time.isoformat()

    form_id = form_id or os.getenv("FORM_ID")
    spreadsheet_id = spreadsheet_id or os.getenv("SHEET_ID")
    resolved_range = resolve_range_name(range_name=range_name, range_key=range_key)

    if not form_id:
        raise ValueError("A Google Form ID is required. Set FORM_ID or pass form_id.")
    if not spreadsheet_id:
        raise ValueError(
            "A Google Spreadsheet ID is required. Set SHEET_ID or pass spreadsheet_id."
        )

    creds = get_google_credentials()
    forms_service = get_forms_service(creds)
    sheets_service = get_sheets_service(creds)

    form_json = get_form_definition(forms_service, form_id)
    survey_id = get_survey_id(form_json) or form_id
    survey_name = get_survey_name(form_json)

    values = get_sheet_values(sheets_service, spreadsheet_id, resolved_range)
    raw_df, _ = sheet_values_to_frame(values)

    question_path, choice_path = export_metadata(
        form_json,
        raw_out_dir=RAW_METADATA_DIR,
        clean_out_dir=PROCESSED_METADATA_DIR,
        run_time=run_time,
    )

    question_rows = [
        {
            "survey_id": survey_id,
            "question_id": row.get("question_id"),
            "question_text": row.get("question_text"),
            "export_tag": row.get("export_tag"),
            "question_type": row.get("question_type"),
            "question_order": row.get("question_order"),
            "is_displayable": row.get("is_displayable"),
            "is_multi_select": row.get("is_multi_select"),
            "analysis_category": row.get("analysis_category"),
            "analysis_name": row.get("analysis_name"),
        }
        for row in __import__("google_forms_metadata").extract_question_rows(form_json)
    ]

    headers, clean_df = clean_response_data(
        values,
        question_rows=question_rows,
        keep_unknown_columns=keep_unknown_columns,
        date_cols=["recorded_date"],
        bool_cols=["finished"],
    )

    raw_path = export_responses(
        raw_df,
        survey_id=survey_id,
        output_dir=RAW_RESPONSE_DIR,
        file_name="raw_responses",
        run_time=run_time,
    )
    header_path = export_responses(
        headers,
        survey_id=survey_id,
        output_dir=SURVEY_HEADERS_DIR,
        file_name="survey_headers",
        run_time=run_time,
    )
    clean_path = export_responses(
        clean_df,
        survey_id=survey_id,
        output_dir=PROCESSED_RESPONSE_DIR,
        file_name="clean_responses",
        run_time=run_time,
    )
    log_path = log_data_quality(
        clean_df,
        survey_id=survey_id,
        output_dir=LOG_DATA_QUALITY_DIR,
        run_time=run_time,
    )

    end_time = datetime.now().isoformat()
    pipeline_log_path = write_pipeline_log(
        {
            "survey_id": survey_id,
            "survey_name": survey_name,
            "source_system": "google_forms",
            "form_id": form_id,
            "spreadsheet_id": spreadsheet_id,
            "sheet_range": resolved_range,
            "started_at": start_time,
            "completed_at": end_time,
            "raw_response_filepath": raw_path,
            "survey_headers_filepath": header_path,
            "clean_response_filepath": clean_path,
            "question_metadata_filepath": question_path,
            "choice_metadata_filepath": choice_path,
            "quality_log_filepath": log_path,
        },
        output_dir=LOG_PIPELINE_DIR,
        run_time=run_time,
    )

    print("Google Forms data extraction and cleaning completed successfully.")
    return {
        "responses": str(clean_path),
        "questions": str(question_path),
        "choices": str(choice_path),
        "headers": str(header_path),
        "quality_log": str(log_path),
        "pipeline_log": str(pipeline_log_path),
        "survey_name": survey_name,
        "survey_id": survey_id,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download and process Google Forms survey data from Forms + Sheets APIs."
    )
    parser.add_argument("--form-id", help="Google Form ID. Defaults to FORM_ID from .env.")
    parser.add_argument(
        "--spreadsheet-id",
        help="Linked response spreadsheet ID. Defaults to SHEET_ID from .env.",
    )
    parser.add_argument(
        "--range-name",
        help="Explicit Sheets A1 range, e.g. \"'Final Semester Survey'!A:Z\".",
    )
    parser.add_argument(
        "--range-key",
        help="Key from google_forms.RANGES, e.g. final_semester_survey.",
    )
    parser.add_argument(
        "--keep-unknown-columns",
        action="store_true",
        help="Keep normalized response columns that do not match metadata export tags.",
    )
    args = parser.parse_args()

    run_google_pipeline(
        form_id=args.form_id,
        spreadsheet_id=args.spreadsheet_id,
        range_name=args.range_name,
        range_key=args.range_key,
        keep_unknown_columns=args.keep_unknown_columns,
    )


if __name__ == "__main__":
    main()
