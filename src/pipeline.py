from qualtrics import get_survey_responses, get_survey_definition
from metadata import export_metadata
from responses import clean_response_data, export_responses, log_data_quality
from datetime import datetime
import json
from pathlib import Path
from config import(
    FALL_WBL_ID,
    DROP_INCOMPLETE_RESPONSES,
    DROP_TEST_RESPONSES,
    DATE_COLS,
    BOOL_COLS,
    SURVEY_HEADERS_DIR,
    PROCESSED_RESPONSE_DIR,
    RAW_RESPONSE_DIR,
    LOG_DATA_QUALITY_DIR,
    LOG_PIPELINE_DIR
)

SHOW_STATUS = False

SURVEY_ID = FALL_WBL_ID


print("Starting data pipeline...")
start_time = datetime.now().isoformat()
raw_df = get_survey_responses(SURVEY_ID)

survey_metadata = get_survey_definition(SURVEY_ID)


raw_path = export_responses(raw_df,
                            survey_id=SURVEY_ID,
                            output_dir=RAW_RESPONSE_DIR,
                            file_name='raw_responses')
if SHOW_STATUS:print("Saved raw data...")


export_metadata(survey_metadata)
if SHOW_STATUS: print("Exported survey metadata...")


headers, clean_df = clean_response_data(raw_df, 
                               drop_incomplete_responses=DROP_INCOMPLETE_RESPONSES, 
                               drop_test_responses=DROP_TEST_RESPONSES,
                               date_cols=DATE_COLS,
                               bool_cols=BOOL_COLS)
if SHOW_STATUS: print("Cleaned survey data...")


header_path = export_responses(headers, 
                               survey_id=SURVEY_ID,
                               output_dir=SURVEY_HEADERS_DIR,
                               file_name='survey_headers')

clean_path = export_responses(clean_df,
                              survey_id=SURVEY_ID,
                              output_dir=PROCESSED_RESPONSE_DIR, 
                              file_name='clean_responses')
if SHOW_STATUS: print("Saved cleaned data and survey headers...")

log_path = log_data_quality(
    clean_df,
    survey_id=SURVEY_ID
)
if SHOW_STATUS: print("Data quality log successfully created...")
print("Data pipeline succesfully executed.")

end_time = datetime.now().isoformat()

log_entry = {
    "survey_id": SURVEY_ID,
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
