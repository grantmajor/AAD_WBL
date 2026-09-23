import hashlib
import re
from datetime import date
from pathlib import Path
import pandas as pd


# System columns, mapped from original name to snake case
SYSTEM_COLUMN_MAP = {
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


# final list of desired system cols
FINAL_SYS_COLS = ["duration_in_seconds",
                  "finished",
                  "recorded_date",
                  "response_id",
                  "distribution_channel"]

DATE_COLS = ["start_date",
             "end_date",
             "recorded_date"]

BOOL_COLS = ["finished"]

drop_test_responses=False
keep_incomplete=False
hash_columns=None


def drop_headers(df):
    return df.iloc[2:].reset_index(drop=True)

def snake_case(name):
    s = name.replace('-', ' ').replace('(', ' ').replace(')', ' ')
    
    # 2. Insert space before uppercase letters that follow lowercase letters (camelCase)
    #    or before uppercase sequences (PascalCase)
    s = re.sub('([a-z0-9])([A-Z])', r'\1 \2', s)
    s = re.sub('([A-Z]+)([A-Z][a-z])', r'\1 \2', s)
    
    # 3. Split by whitespace and join with underscores, converting to lowercase
    return '_'.join(s.split()).lower()

def standardize_cols(df):
    col_names = []
    for col in df:
        col_names.append(snake_case(col))

    df.columns = col_names
    return df

def cols_to_datetime(df, date_cols):
    for col in date_cols:
       if col in df.columns:
           df[col] = pd.to_datetime(df[col], errors="coerce")
    return df

def filter_response_rows(df, drop_incomplete_responses, drop_test_responses):
    df = df.copy()

    # drop entries where finished equals False
    if drop_incomplete_responses and 'finished' in df.columns:
        df = df[df['finished'] == True]


    if drop_test_responses:
        # drop entries where status contains 'test'
        if 'status' in df.columns:
            test_status = df['status'].astype(str).str.lower().str.contains('test', na=False)
            df = df[~test_status]
        # drop entries where distribution channel contains 'test'
        if 'distribution_channel' in df.columns:
            test_channel = df['distribution_channel'].astype(str).str.lower().eq('test')
            df = df[~test_channel]

    return df.reset_index(drop=True)

def retain_response_cols(df):
    sys_keep_cols = [col for col in FINAL_SYS_COLS if col in df.columns]
    question_cols = [col for col in df.columns 
                     if re.match(r"^q\d+(_\d+)?(_text)?$", col)]
    keep_cols = sys_keep_cols + question_cols
    return df[keep_cols]

def cols_to_bool(df, bool_cols):
    df = df.copy()

    true_values = {"true", "1", "yes", "y"}
    false_values = {"false", "0", "no", "n"}

    for col in bool_cols:
        if col in df.columns:
            normalized = df[col].astype(str).str.strip().str.lower()
            df[col] = normalized.map(
                lambda value: True if value in true_values else False if value in false_values else pd.NA
            )
    return df

def clean_response_data(df, date_cols, bool_cols, drop_incomplete_responses=True, drop_test_responses=False):
    df = standardize_cols(df)
    df = drop_headers(df)
    df = cols_to_datetime(df, date_cols)
    df = cols_to_bool(df, bool_cols)
    df = filter_response_rows(df, drop_incomplete_responses, drop_test_responses)
    df = retain_response_cols(df)

    return df

def export_clean_responses(df, survey_id, output_dir):
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    today = date.today().isoformat()

    filepath = out_dir / f"{survey_id}_responses_clean_{today}.csv"
    df.to_csv(filepath, index=False)

    return filepath


    



if __name__ == "__main__":
    df = pd.read_csv(r"data\raw\qualtrics\qualtrics_export.csv")

    df = clean_response_data(df, DATE_COLS, BOOL_COLS, True, False)
    filepath = export_clean_responses(df, "SV_5AenseI24akQLY2", output_dir='data/processed/qualtrics/responses')
