from qualtrics import get_survey_responses, get_survey_definition
from metadata import export_metadata
from responses import clean_response_data, export_responses, log_data_quality
from config import(
    FALL_WBL_ID,
    DROP_INCOMPLETE_RESPONSES,
    DROP_TEST_RESPONSES,
    DATE_COLS,
    BOOL_COLS,
    SURVEY_HEADERS_DIR,
    PROCESSED_RESPONSE_DIR
)

SHOW_STATUS = False


print("Starting data pipeline...")
raw_df = get_survey_responses(FALL_WBL_ID)

survey_metadata = get_survey_definition(FALL_WBL_ID)


raw_path = export_responses(raw_df,
                            survey_id=FALL_WBL_ID,
                            output_dir='data/raw/qualtrics/responses',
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
                               survey_id=FALL_WBL_ID,
                               output_dir=SURVEY_HEADERS_DIR,
                               file_name='survey_headers')

clean_path = export_responses(clean_df,
                              survey_id=FALL_WBL_ID,
                              output_dir=PROCESSED_RESPONSE_DIR, 
                              file_name='clean_responses'
                                    )
if SHOW_STATUS: print("Saved cleaned data and survey headers...")

log_path = log_data_quality(
    clean_df,
    survey_id=FALL_WBL_ID
)
if SHOW_STATUS: print("Data quality log successfully created...")
print("Data pipeline succesfully executed.")