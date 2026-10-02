from qualtrics import get_survey_responses, get_survey_definition
from metadata import export_metadata
from responses import clean_response_data, export_responses, log_data_quality
from postgres_loader import ingest
from datetime import datetime
import argparse
import json
from pathlib import Path
from config import(
    DROP_INCOMPLETE_RESPONSES,
    DROP_TEST_RESPONSES,
    DATE_COLS,
    BOOL_COLS,
    SURVEY_HEADERS_DIR,
    PROCESSED_RESPONSE_DIR,
    PROCESSED_METADATA_DIR,
    RAW_RESPONSE_DIR,
    LOG_PIPELINE_DIR
)

SHOW_STATUS = False




def run_pipeline(survey_id: str) -> dict[str, str]:
    print("Starting data pipeline...")
    start_time = datetime.now().isoformat()
    raw_df = get_survey_responses(survey_id)

    survey_metadata = get_survey_definition(survey_id)


    raw_path = export_responses(raw_df,
                                survey_id=survey_id,
                                output_dir=RAW_RESPONSE_DIR,
                                file_name='raw_responses')
    if SHOW_STATUS:print("Saved raw data...")


    question_path, choice_path = export_metadata(survey_metadata, clean_out_dir=PROCESSED_METADATA_DIR)
    if SHOW_STATUS: print("Exported survey metadata...")


    headers, clean_df = clean_response_data(raw_df, 
                                drop_incomplete_responses=DROP_INCOMPLETE_RESPONSES, 
                                drop_test_responses=DROP_TEST_RESPONSES,
                                date_cols=DATE_COLS,
                                bool_cols=BOOL_COLS)
    if SHOW_STATUS: print("Cleaned survey data...")


    header_path = export_responses(headers, 
                                survey_id=survey_id,
                                output_dir=SURVEY_HEADERS_DIR,
                                file_name='survey_headers')

    clean_path = export_responses(clean_df,
                                survey_id=survey_id,
                                output_dir=PROCESSED_RESPONSE_DIR, 
                                file_name='clean_responses')
    if SHOW_STATUS: print("Saved cleaned data and survey headers...")

    log_path = log_data_quality(
        clean_df,
        survey_id=survey_id
    )
    if SHOW_STATUS: print("Data quality log successfully created...")
    print("Data pipeline succesfully executed.")

    end_time = datetime.now().isoformat()

    log_entry = {
        "survey_id": survey_id,
        "started_at": start_time,
        "completed_at": end_time,
        "raw_response_filepath": str(raw_path),
        "clean_response_filepath": str(clean_path),
        "quality_log_filepath": str(log_path)
    }

    timestamp = datetime.now()
    timestamp = timestamp.strftime("%Y-%m-%d_%H-%M-%S")

    log_dir = Path(LOG_PIPELINE_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)

    pipeline_log_dir = log_dir / f"pipeline_log_{timestamp}.json"

    with open(pipeline_log_dir, 'w', encoding='utf-8') as file:
        json.dump(log_entry, file, indent=4)

    paths = {
        'raw': str(raw_path),
        'headers': str(header_path),
        'responses': str(clean_path),
        'questions': str(question_path),
        'choices': str(choice_path),
        'quality_log': str(log_path)
    }

    return {
        "responses": str(clean_path),
        "questions": str(question_path),
        "choices": str(choice_path),
        "quality_log": str(log_path)
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and process Qualtrics survey data.")
    parser.add_argument('--survey-id', required=True, help="Qualtrics survey ID, such as SV_5aenseI24akQLY2")
    args = parser.parse_args()
    paths = run_pipeline(args.survey_id)

    
if __name__ == '__main__':
    main()
