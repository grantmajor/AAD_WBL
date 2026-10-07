from qualtrics import get_survey_responses, get_survey_definition
from metadata import export_metadata, extract_question_rows
from responses import clean_response_data, export_responses, log_data_quality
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




def run_pipeline(surveyId: str) -> dict[str, str]:
    """
    Takes survey_id, retrieves survey data from Qualtrics, cleans, logs, and stores data.

    Args:
        surveyId (str): string representing qualtrics surveyId

    Returns:
        dict[str, str]: returns dictionary with paths to data and log files.
    """

    print("Starting data pipeline...")
    start_time = datetime.now().isoformat()

    # get raw data from survey
    raw_df = get_survey_responses(surveyId)

    # get metadata from survey
    survey_metadata = get_survey_definition(surveyId)

    # saves raw data to disk
    raw_path = export_responses(raw_df,
                                surveyId=surveyId,
                                output_dir=RAW_RESPONSE_DIR,
                                file_name='raw_responses')
    if SHOW_STATUS:print("Saved raw data...")

    # save metadata to disk
    question_path, choice_path = export_metadata(survey_metadata, clean_out_dir=PROCESSED_METADATA_DIR)
    export_tags = [
        row['export_tag']
        for row in extract_question_rows(survey_metadata)
        if row.get('export_tag')
    ]
    if SHOW_STATUS: print("Exported survey metadata...")

    # clean response data, store df headers
    headers, clean_df = clean_response_data(raw_df, 
                                drop_incomplete_responses=DROP_INCOMPLETE_RESPONSES, 
                                drop_test_responses=DROP_TEST_RESPONSES,
                                date_cols=DATE_COLS,
                                bool_cols=BOOL_COLS,
                                export_tags=export_tags)
    if SHOW_STATUS: print("Cleaned survey data...")

    # save df headers on disk
    header_path = export_responses(headers, 
                                surveyId=surveyId,
                                output_dir=SURVEY_HEADERS_DIR,
                                file_name='survey_headers')
    # save clean data on disk
    clean_path = export_responses(clean_df,
                                surveyId=surveyId,
                                output_dir=PROCESSED_RESPONSE_DIR, 
                                file_name='clean_responses')
    if SHOW_STATUS: print("Saved cleaned data and survey headers...")

    # log quality of data
    log_path = log_data_quality(
        clean_df,
        surveyId=surveyId
    )
    if SHOW_STATUS: print("Data quality log successfully created...")
    print("Data extraction and cleaning completed successfully.")

    end_time = datetime.now().isoformat()

    log_entry = {
        "survey_id": surveyId,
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

    # log pipeline execution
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

    # return relevant filepaths
    return {
        "responses": str(clean_path),
        "questions": str(question_path),
        "choices": str(choice_path),
        "quality_log": str(log_path)
    }


    # take in survey ID from CLI and pass to pipeleine
def main() -> None:
    parser = argparse.ArgumentParser(description="Download and process Qualtrics survey data.")
    parser.add_argument('--survey-id', required=True, help="Qualtrics survey ID, such as SV_5aenseI24akQLY2")
    args = parser.parse_args()
    paths = run_pipeline(args.survey_id)

    
if __name__ == '__main__':
    main()
