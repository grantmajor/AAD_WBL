from __future__ import annotations

import argparse
import json
from datetime import datetime
from typing import Any

from config_v2 import (
    DROP_INCOMPLETE_RESPONSES,
    DROP_TEST_RESPONSES,
    LOG_ROOT,
    PROCESSED_ROOT,
    RAW_ROOT,
    SOURCE_QUALTRICS,
    build_output_path,
    survey_family_key,
)
from qualtrics_metadata_v2 import export_metadata, extract_choice_rows, extract_question_rows, get_survey_name
from qualtrics_responses_v2 import clean_response_data, export_frame, log_data_quality
from qualtrics_v2 import get_survey_definition, get_survey_responses


def write_pipeline_log(payload: dict[str, Any], survey_id: str, run_time: datetime | None = None) -> str:
    path = build_output_path(LOG_ROOT, SOURCE_QUALTRICS, "pipeline", survey_id, "pipeline_log", "json", run_time)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return str(path)


def run_qualtrics_pipeline(
    survey_id: str,
    registry_path: str | None = None,
    keep_unknown_columns: bool = False,
    run_time: datetime | None = None,
) -> dict[str, str]:
    run_time = run_time or datetime.now()
    started_at = run_time.isoformat()

    raw_df = get_survey_responses(survey_id, run_time=run_time)
    survey_json = get_survey_definition(survey_id)
    survey_name = get_survey_name(survey_json)
    family_key = survey_family_key(survey_id, survey_name)

    question_rows = extract_question_rows(survey_json, registry_path=registry_path)
    choice_rows = extract_choice_rows(survey_json, question_rows=question_rows, registry_path=registry_path)
    question_path, choice_path, raw_metadata_path = export_metadata(
        survey_json=survey_json,
        run_time=run_time,
        registry_path=registry_path,
    )

    header_map, clean_df = clean_response_data(
        raw_df=raw_df,
        question_rows=question_rows,
        choice_rows=choice_rows,
        survey_id=survey_id,
        survey_family_key=family_key,
        drop_incomplete_responses=DROP_INCOMPLETE_RESPONSES,
        drop_test_responses=DROP_TEST_RESPONSES,
        keep_unknown_columns=keep_unknown_columns,
    )

    raw_response_path = export_frame(raw_df, survey_id, "raw_responses", RAW_ROOT, run_time)
    header_map_path = export_frame(header_map, survey_id, "header_map", PROCESSED_ROOT, run_time)
    clean_response_path = export_frame(clean_df, survey_id, "clean_responses", PROCESSED_ROOT, run_time)
    quality_log_path = log_data_quality(clean_df, survey_id, family_key, run_time)

    payload = {
        "source_system": SOURCE_QUALTRICS,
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
        "source_system": SOURCE_QUALTRICS,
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
    parser = argparse.ArgumentParser(description="Run the standardized Qualtrics pipeline.")
    parser.add_argument("--survey-id", required=True)
    parser.add_argument("--registry-path")
    parser.add_argument("--keep-unknown-columns", action="store_true")
    args = parser.parse_args()

    result = run_qualtrics_pipeline(
        survey_id=args.survey_id,
        registry_path=args.registry_path,
        keep_unknown_columns=args.keep_unknown_columns,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
