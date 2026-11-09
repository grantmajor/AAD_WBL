import os
import re
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import URL

# .env file handling
ENV_PATH = Path(__file__).resolve().parents[1] / '.env'
load_dotenv(ENV_PATH)

# PSQL Info ------------------------------------------------------------------------------
POSTGRES_HOST = os.getenv('POSTGRES_HOST', 'localhost')
POSTGRES_PORT = os.getenv('POSTGRES_PORT', '5432')
POSTGRES_DB = os.getenv('POSTGRES_DB')
POSTGRES_USER = os.getenv('POSTGRES_USER')
POSTGRES_PASSWORD = os.getenv('POSTGRES_PASSWORD')
DATABASE_URL = URL.create(
    drivername='postgresql+psycopg',
    username=POSTGRES_USER,
    password=POSTGRES_PASSWORD,
    host=POSTGRES_HOST,
    port=int(POSTGRES_PORT),
    database=POSTGRES_DB,
)

# Qualtrics info/config ----------------------------------------------------------------
FALL_WBL_ID = 'SV_5AenseI24akQLY2'
INTL_COLLAB_ID = 'SV_0TcKVVmbJ2pYWay'
QUALTRICS_REQUEST_TIMEOUT = 30
DROP_INCOMPLETE_RESPONSES = True
DROP_TEST_RESPONSES = True

FINAL_SYS_COLS = [
    'duration_in_seconds',
    'finished',
    'recorded_date',
    'response_id',
    'distribution_channel',
]

SYS_COLUMN_MAP = {
    'StartDate': 'start_date',
    'EndDate': 'end_date',
    'Status': 'status',
    'Progress': 'progress',
    'Duration (in seconds)': 'duration_in_seconds',
    'Finished': 'finished',
    'RecordedDate': 'recorded_date',
    'ResponseId': 'response_id',
    'DistributionChannel': 'distribution_channel',
    'UserLanguage': 'user_language',
}

DATE_COLS = ['start_date', 'end_date', 'recorded_date']
BOOL_COLS = ['finished']

QUESTION_COLS = [
    'survey_id',
    'question_id',
    'question_text',
    'export_tag',
    'question_type',
    'question_order',
    'is_displayable',
    'is_multi_select',
    'analysis_category',
    'analysis_name',
]

CHOICE_COLS = [
    'survey_id',
    'question_id',
    'export_tag',
    'choice_id',
    'choice_text',
    'text_entry',
    'choice_order',
]


# helper functions
def normalize_export_tag(value: object) -> str:
    text = str(value).strip()
    text = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', text)
    text = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', text)
    return re.sub(r'[^A-Za-z0-9]+', '_', text).strip('_').lower()


def question_parent_tag(column: object, export_tags) -> str | None:
    column_tag = normalize_export_tag(column)
    candidates = {
        normalize_export_tag(tag)
        for tag in export_tags
        if tag is not None and str(tag).strip()
    }
    matches = [
        tag for tag in candidates
        if column_tag == tag or column_tag.startswith(f'{tag}_')
    ]
    return max(matches, key=len) if matches else None

def monthly_directory(
    base_dir: str | Path,
    run_time: datetime | None = None,
) -> Path:
    """
    Return and create a directory organized as YYYY/MM.
    """
    run_time = run_time or datetime.now()

    directory = (
        Path(base_dir)
        / run_time.strftime("%Y")
        / run_time.strftime("%m")
    )
    directory.mkdir(parents=True, exist_ok=True)

    return directory


# regex for qualtrics export tag validation
QUESTION_RE = re.compile(
    r'^(?:q|qid)\d+(?:_\d+)?(?:_text)?$',
    re.IGNORECASE,
)


# Google Forms Info --------------------------------------------------------------------------------
SHEET_ID="19MvP-jl2oXl5VxwnsV5-fnbZ-9f2932RfU06yKX0TtE"
FORM_IDS = {'final_semester_survey': '1uuXKQ2xCzbvwrPt_D2wCQfhA-7PZ9oBr67TvQ8vJJ-8',
             'project_based_learning_reflection': '1pfYgGkzPPnU-4pzoYdo-ZlQCNkUqG8UMX2hUnBK3jho',
             'employer_student_survey': '1iuxGbs-epSG2prllgEXDMJT6IMlpBt7DG3QXXRfiSZY',
             'collaborator_survey': '1_aZ41QCjQvz2Ezv9c34JprYsz6F0bOfKdi6J87-8ahU',
             'student_internship_survey': '1xzqGJcWWyJ72je-1FhoMBqDXVlz_ORZSVKaapGXGmhs'}


# directories for data/logging
RA98W_RESPONSE_DIR = 'data/raw/qualtrics/responses'
RAW_METADATA_DIR = 'data/raw/qualtrics/metadata'
PROCESSED_RESPONSE_DIR = 'data/processed/qualtrics/responses'
PROCESSED_METADATA_DIR = 'data/processed/qualtrics/metadata'
SURVEY_HEADERS_DIR = 'data/raw/qualtrics/survey_headers'
LOG_DATA_QUALITY_DIR = 'logs/data'
LOG_DOWNLOAD_DIR = 'logs/qualtrics'
LOG_PIPELINE_DIR = 'logs/pipeline'