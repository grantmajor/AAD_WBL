import os
from pathlib import Path
from dotenv import load_dotenv
import re
from sqlalchemy import URL


ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(ENV_PATH)

POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")
POSTGRES_DB = os.getenv("POSTGRES_DB")
POSTGRES_USER = os.getenv("POSTGRES_USER")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")

DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=POSTGRES_USER,
    password=POSTGRES_PASSWORD,
    host=POSTGRES_HOST,
    port=int(POSTGRES_PORT),
    database=POSTGRES_DB)

# Qualtrics Survey ID for Fall WBL survey
FALL_WBL_ID = "SV_5AenseI24akQLY2"

QUALTRICS_REQUEST_TIMEOUT = 30 # 30 second timeout for Qualtrics API requests

# True = drop incomplete survey responses during data cleaning
DROP_INCOMPLETE_RESPONSES = True

# True = drop simulated survey responses during data cleaning
DROP_TEST_RESPONSES = True

# list of qualtrics system columns that are retained after cleaning
FINAL_SYS_COLS = ["duration_in_seconds",
                  "finished",
                  "recorded_date",
                  "response_id",
                  "distribution_channel"]

# maps original name to snake case for qualtrics columns
SYS_COLUMN_MAP = {
    "StartDate": "start_date",
    "EndDate": "end_date",
    "Status": "status",
    "Progress": "progress",
    "Duration (in seconds)": "duration_in_seconds",
    "Finished": "finished",
    "RecordedDate": "recorded_date",
    "ResponseId": "response_id",
    "DistributionChannel": "distribution_channel",
    "UserLanguage": "user_language",
}


# list of columns to convert to datetime 
DATE_COLS = ["start_date",
             "end_date",
             "recorded_date"]

# list of columns to convert to boolean
BOOL_COLS = ["finished"]

QUESTION_COLS = ["survey_id", 
                "question_id", 
                "question_text", 
                "export_tag", 
                "question_type"]

CHOICE_COLS = ["survey_id", 
              "question_id", 
              "export_tag",  
              "choice_id", 
              "choice_text", 
              "text_entry"]

QUESTION_RE = re.compile(
    r"^(?:q|qid)\d+(?:_\d+)?(?:_text)?$",
    re.IGNORECASE,
)
# file paths for logs, csvs
RAW_RESPONSE_DIR = 'data/raw/qualtrics/responses'
RAW_METADATA_DIR = 'data/raw/qualtrics/metadata'
PROCESSED_RESPONSE_DIR = 'data/processed/qualtrics/responses'
PROCESSED_METADATA_DIR = 'data/processed/qualtrics/metadata'
SURVEY_HEADERS_DIR = 'data/raw/qualtrics/survey_headers'
LOG_DATA_QUALITY_DIR = 'logs/data'
LOG_DOWNLOAD_DIR = 'logs/qualtrics'
LOG_PIPELINE_DIR = 'logs/pipeline'
