from __future__ import annotations

import argparse

from google_pipeline_v2 import run_google_pipeline
from postgres_loader_v2 import ingest
from qualtrics_pipeline_v2 import run_qualtrics_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a standardized survey pipeline and load PostgreSQL.")
    parser.add_argument("--source-system", required=True, choices=["qualtrics", "google_forms"])
    parser.add_argument("--survey-id", help="Qualtrics survey ID.")
    parser.add_argument("--form-id", help="Google Form ID.")
    parser.add_argument("--spreadsheet-id", help="Google response Sheet ID.")
    parser.add_argument("--range-name")
    parser.add_argument("--range-key")
    parser.add_argument("--registry-path")
    parser.add_argument("--keep-unknown-columns", action="store_true")
    args = parser.parse_args()

    if args.source_system == "qualtrics":
        if not args.survey_id:
            raise ValueError("--survey-id is required for Qualtrics.")
        paths = run_qualtrics_pipeline(
            survey_id=args.survey_id,
            registry_path=args.registry_path,
            keep_unknown_columns=args.keep_unknown_columns,
        )
    else:
        if not args.form_id:
            raise ValueError("--form-id is required for Google Forms.")
        paths = run_google_pipeline(
            form_id=args.form_id,
            spreadsheet_id=args.spreadsheet_id,
            range_name=args.range_name,
            range_key=args.range_key,
            registry_path=args.registry_path,
            keep_unknown_columns=args.keep_unknown_columns,
        )

    ingest(
        survey_id=paths["survey_id"],
        source_system=paths["source_system"],
        survey_name=paths.get("survey_name"),
        survey_family_key=paths.get("survey_family_key"),
        responses_path=paths["responses"],
        questions_path=paths["questions"],
        choices_path=paths["choices"],
        raw_metadata_path=paths.get("raw_metadata"),
        raw_responses_path=paths.get("raw_responses"),
        header_map_path=paths.get("header_map"),
        quality_log_path=paths.get("quality_log"),
        pipeline_log_path=paths.get("pipeline_log"),
    )


if __name__ == "__main__":
    main()
