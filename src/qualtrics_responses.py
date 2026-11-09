import json
import re
from datetime import date
from pathlib import Path
import pandas as pd
from datetime import datetime
from config import(
    FINAL_SYS_COLS,
    SYS_COLUMN_MAP,
    FALL_WBL_ID,
    DATE_COLS,
    BOOL_COLS,
    LOG_DATA_QUALITY_DIR,
    monthly_directory,
    RAW_RESPONSE_DIR,
    PROCESSED_RESPONSE_DIR,
    SURVEY_HEADERS_DIR,
    normalize_export_tag,
    question_parent_tag
)


def drop_headers(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Drops header rows from Qualtrics data

    Args:
        df (pd.DataFrame): dataframe containing raw Qualtrics survey data
    Returns:
        Tuple[pd.Dataframe, pd.Dataframe]: Tuple containing dataframe with Qualtrics headers and dataframe containing raw Qualtrics response data.
    
    """
    if df.empty:
        raise ValueError("Qualtrics response file contains no rows.")

    expected_labels = {
        "response_id": "response_id",
        "status": "status",
        "finished": "finished",
        "recorded_date": "recorded_date",
    }

    first_row = df.iloc[0]
    matches = 0

    for column, expected in expected_labels.items():
        if column not in df.columns:
            continue

        value = str(first_row[column]).strip().lower()
        value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")

        if value == expected:
            matches += 1

    if matches < 2:
        raise ValueError(
            "The first row does not appear to be Qualtrics' descriptive "
            f"header row; found {matches} recognized labels."
        )

    headers = df.iloc[[0]].copy()
    responses = df.iloc[1:].reset_index(drop=True)

    if responses.empty:
        raise ValueError(
            "Qualtrics export contains a header row but no response rows."
        )

    return headers, responses

def snake_case(name: str) -> str:
    """
    Converts a string to snake case.

    Args:
        name (str): string to be converted to snake case
    Returns: 
        (str): snake_case version of initial name variable
    
    """
    s = name.replace('-', ' ').replace('(', ' ').replace(')', ' ')
    
    # 2. Insert space before uppercase letters that follow lowercase letters (camelCase)
    #    or before uppercase sequences (PascalCase)
    s = re.sub('([a-z0-9])([A-Z])', r'\1 \2', s)
    s = re.sub('([A-Z]+)([A-Z][a-z])', r'\1 \2', s)
    
    # 3. Split by whitespace and join with underscores, converting to lowercase
    return '_'.join(s.split()).lower()

def standardize_cols(df: pd.DataFrame) -> pd.DataFrame:
    """
    Converts all column names into snake_case

    Args:
        df (pd.DataFrame): Dataframe containing columns that will be converted to snake case
    Returns:
        pd.DataFrame: Dataframe with column names converted to snake case.

    """
    col_names = []
    for col in df:
        col_names.append(snake_case(col))

    df.columns = col_names
    return df

def cols_to_datetime(df: pd.DataFrame, date_cols: list) -> pd.DataFrame:
    """
    Converts columns into datetime format

    Args:
        df (pd.DataFrame): Dataframe containing date columns to be converted into datetime format.
        date_cols (list): Column names that are in df and will be converted into datetime format.

    Returns:
        pd.DataFrame: Dataframe with converted columns, according to columns listed in date_cols parameter.
    """
    for col in date_cols:
       if col in df.columns:
           df[col] = pd.to_datetime(df[col], 
                                    format='mixed',
                                    errors='coerce')
    return df

def filter_response_rows(df: pd.DataFrame, drop_incomplete_responses: bool, drop_test_responses: bool) -> pd.DataFrame:
    """
    Drops entries that are incomplete or are test responses in accordance with passed parameters

    Args:
        df (pd.DataFrame): Dataframe containing Qualtrics survey data
        drop_incomplete_responses (bool): True if incomplete responses should be dropped, false otherwise
        drop_test_responses (bool): True if test responses should be dropped, false otherwise

    Returns:
        pd.DataFrame: Dataframe with specified incomplete and test filters applied.

    """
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

def retain_response_cols(df: pd.DataFrame, export_tags: list[str],) -> pd.DataFrame:
    """
    Drops columns that are not identified as questions and are not included in FINAL_SYS_COLS in config.py

    Args:
        df (pd.DataFrame): Dataframe containing Qualtrics survey data
        export_tags (list[str]): #TODO: Add docs

    Returns:
        pd.DataFrame: Dataframe containing columns specified in FINAL_SYS_COLS or identified as a question 
    """
    sys_keep_cols = [col for col in FINAL_SYS_COLS if col in df.columns]
    question_cols = [col for col in df.columns 
                     if col not in sys_keep_cols and question_parent_tag(col, export_tags) is not None]
    keep_cols = sys_keep_cols + question_cols
    return df[keep_cols]

def cols_to_bool(df: (pd.DataFrame), bool_cols: list) -> pd.DataFrame:
    """
    Converts specified columns into boolean data type

    Args:
        df (pd.DataFrame): Dataframe containing boolean columns to be converted
        bool_cols (list): list containing column names that will be converted into boolean data types
    
    """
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

def clean_response_data(df, date_cols, bool_cols, export_tags, drop_incomplete_responses=True, drop_test_responses=False):
    df = standardize_cols(df)
    headers, df = drop_headers(df)
    df = cols_to_datetime(df, date_cols)
    df = cols_to_bool(df, bool_cols)
    df = filter_response_rows(df, drop_incomplete_responses, drop_test_responses)
    df = retain_response_cols(df, export_tags)

    return headers, df

def export_responses(df: pd.DataFrame, surveyId: str, output_dir: str, file_name: str, run_time: datetime | None = None,) -> str:
    """
    Writes provided dataframe onto disk at specified location

    Args:
        df (pd.DataFrame): Dataframe to be written to disk
        surveyId (str): Qualtrics survey ID corresponding to survey data in df
        output_dir (str): Path to directoy that df will be saved to
        file_name (str): Name of the file to be saved
        run_time (datetime): Datetime object containing datetime of function execution

    Returns:
        str: String corresponding to filepath of newly saved df
    
    """
    out_dir = monthly_directory(output_dir, run_time)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filepath = out_dir / f"{surveyId}_{file_name}_{timestamp}.csv"
    df.to_csv(filepath, index=False)


    return str(filepath)

def log_data_quality(df: pd.DataFrame, surveyId: str, log_name='data_quality', run_time: datetime | None = None) -> str:
    """
    Saves json log containing relevant data regarding the quality of the passed df

    Args:
        df (pd.DataFrame): Qualtrics survey dataframe to be quality checked
        surveyID (str): Id of the qualtrics survey corresponding to the dataframe
        log_name (str): Name of the log containing data quality report about df
        run_time (datetime): Datetime object containing datetime of function execution

    Returns:
        str: filepath of the new data quality log
    
    
    """
    out_dir = monthly_directory(LOG_DATA_QUALITY_DIR, run_time)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filepath = out_dir / f"{surveyId}_{log_name}_{timestamp}.json"

    question_cols = [col for col in df.columns if col not in FINAL_SYS_COLS]

    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "survey": surveyId,
        "operation": "quality check",
        "total_rows": len(df),
        "columns": list(df.columns),
        "missing_values_by_column": df.isna().sum().to_dict(),
        "duplicate_response_ids": int(df['response_id'].duplicated().sum() if 'response_id' in df.columns else None),
        "count_finished_surveys": int(df['finished'].sum()) if 'finished' in df.columns else None,
        "question_column_count": len(question_cols)
    }

    with open(filepath, 'w', encoding='utf-8') as file:
        json.dump(log_entry, file, indent=4)

    return str(filepath)



if __name__ == "__main__":
    # parse .csv from qualtrics API
    print("Reading Data...")
    df = pd.read_csv(r"data\raw\qualtrics\qualtrics_export.csv")


    # save raw data
    filepath = export_responses(df, FALL_WBL_ID, output_dir=RAW_RESPONSE_DIR, file_name='raw_responses')

    # clean raw data
    print("Cleaning Data...")
    headers, df = clean_response_data(df, DATE_COLS, BOOL_COLS, True, False)

    # store survey headers
    filepath = export_responses(headers, FALL_WBL_ID, output_dir=SURVEY_HEADERS_DIR, file_name='survey_headers')
    
    # save cleaned data
    print("Saving Cleaned Data...")
    filepath = export_responses(df, FALL_WBL_ID, output_dir=PROCESSED_RESPONSE_DIR,file_name='clean_responses')
    # log data quality
    filepath = log_data_quality(df, FALL_WBL_ID)

    print("Data pipeline succesfully executed.")