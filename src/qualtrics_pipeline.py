from datetime import datetime
import argparse
import json
from pathlib import Path

from qualtrics import get_survey_responses, get_survey_definition
from qualtrics_metadata import export_metadata, extract_question_rows, get_survey_name
from qualtrics_responses import clean_response_data, export_responses, log_data_quality
from config import (
    monthly_directory,
    DROP_INCOMPLETE_RESPONSES,
    DROP_TEST_RESPONSES,
    DATE_COLS,
    BOOL_COLS,
    SURVEY_HEADERS_DIR,
    PROCESSED_RESPONSE_DIR,
    PROCESSED_METADATA_DIR,
    RAW_RESPONSE_DIR,
    LOG_PIPELINE_DIR,
)

SHOW_STATUS = False


def run_pipeline(surveyId: str) -> dict[str, str]:
    print('Starting data pipeline...')

    run_time = datetime.now()
    start_time = run_time.isoformat()

    raw_df = get_survey_responses(surveyId, run_time=run_time)
    survey_metadata = get_survey_definition(surveyId)
    survey_name = get_survey_name(survey_metadata)

    raw_path = export_responses(
        raw_df,
        surveyId=surveyId,
        output_dir=RAW_RESPONSE_DIR,
        file_name='raw_responses',
        run_time=run_time
    )

    question_path, choice_path = export_metadata(
        survey_metadata,
        clean_out_dir=PROCESSED_METADATA_DIR,
        run_time=run_time
    )
    export_tags = [
        row['export_tag']
        for row in extract_question_rows(survey_metadata)
        if row.get('export_tag')
    ]

    headers, clean_df = clean_response_data(
        raw_df,
        drop_incomplete_responses=DROP_INCOMPLETE_RESPONSES,
        drop_test_responses=DROP_TEST_RESPONSES,
        date_cols=DATE_COLS,
        bool_cols=BOOL_COLS,
        export_tags=export_tags,
    )

    header_path = export_responses(
        headers,
        surveyId=surveyId,
        output_dir=SURVEY_HEADERS_DIR,
        file_name='survey_headers',
        run_time=run_time
    )
    clean_path = export_responses(
        clean_df,
        surveyId=surveyId,
        output_dir=PROCESSED_RESPONSE_DIR,
        file_name='clean_responses',
        run_time=run_time
    )
    log_path = log_data_quality(clean_df, surveyId=surveyId, run_time=run_time)

    end_time = datetime.now().isoformat()
    log_entry = {
        'survey_id': surveyId,
        'survey_name': survey_name,
        'started_at': start_time,
        'completed_at': end_time,
        'raw_response_filepath': str(raw_path),
        'clean_response_filepath': str(clean_path),
        'quality_log_filepath': str(log_path),
    }

    log_dir = monthly_directory(LOG_PIPELINE_DIR, run_time)
    timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    with open(log_dir / f'pipeline_log_{timestamp}.json', 'w', encoding='utf-8') as file:
        json.dump(log_entry, file, indent=4)

    print('Data extraction and cleaning completed successfully.')
    return {
        'responses': str(clean_path),
        'questions': str(question_path),
        'choices': str(choice_path),
        'quality_log': str(log_path),
        'survey_name': survey_name,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description='Download and process Qualtrics survey data.')
    parser.add_argument('--survey-id', required=True)
    args = parser.parse_args()
    run_pipeline(args.survey_id)


if __name__ == '__main__':
    main()