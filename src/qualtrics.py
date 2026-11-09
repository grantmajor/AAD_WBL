import os 
import requests
from oauthlib.oauth2 import BackendApplicationClient
from requests_oauthlib import OAuth2Session
from dotenv import load_dotenv
from pathlib import Path
import pandas as pd
import zipfile 
from qualtrics_metadata import export_metadata
import io
import json
from datetime import datetime
import time
from config import (
    FALL_WBL_ID,
    LOG_DOWNLOAD_DIR,
    PROCESSED_METADATA_DIR,
    QUALTRICS_REQUEST_TIMEOUT,
    monthly_directory
)



# load .env file to access environmental variables
load_dotenv()


# pull envirnomental variables from .env file 
clientId = os.getenv("QUALTRICS_CLIENT_ID")
clientSecret = os.getenv("QUALTRICS_CLIENT_SECRET")
dataCenter = os.getenv("QUALTRICS_DATA_CENTER")
token_url = os.getenv("QUALTRICS_TOKEN_URL")
base_url = os.getenv("QUALTRICS_BASE_URL")



# verify env variables are correctly set
if not clientId or not clientSecret or not dataCenter or not token_url or not base_url:
    raise ValueError("One or more required environment variables are not set. Please check .env file.")

# replace the ~ in the token_url and base_url with the actual data center value
token_url = token_url.replace("~", dataCenter)
base_url = base_url.replace("~", dataCenter)
base_url = base_url.rstrip("/") + "/"  # Ensure base_url ends with a single slash


def get_token() -> dict :
    """ Retrieves OAuth2 token from Qualtrics API

    Function gets an OAuth2 token from the Qualtrics API using the client credentials grant type. This token expires every hour and is required for authentication prior to making any API calls.

    Returns:
        dict: A dictionary containing the access token and other related information.
    """

    data = {
        "grant_type": "client_credentials",
        "scope": "read:surveys read:survey_responses"
    }

    response = requests.post(
        token_url,
        auth=(clientId, clientSecret),
        data=data,
        timeout=QUALTRICS_REQUEST_TIMEOUT
    )

    response.raise_for_status()

    return response.json()


def start_export(surveyId: str, token: dict) -> str:
    """ Begins the export of survey responses from Qualtrics API

    Args:
    surveyID (str): unique identifier for the survey to export responses from
    token (dict): OAuth2 token obtained from getToken() function

    Returns:
        str: A unique identifier for the export progress, which can be used to check the status of the export.
    
    """
    url = f"{base_url}surveys/{surveyId}/export-responses"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token['access_token']}"
    }

    data = {
        "format": "csv",
        "useLabels": True
    }

    response = requests.post(url,
                             headers=headers,
                             json=data,
                             timeout=QUALTRICS_REQUEST_TIMEOUT)

    response.raise_for_status()

    return response.json()['result']['progressId']


def get_export_progress(surveyId: str, progressId: str, token: dict) -> dict:
    """ Checks the progress of the export of survey responses from Qualtrics API

    Upon completion of the export, the response will contain a fileId that can be used to download the exported file.

    Args:
        surveyId (str): Unique identifier for the survey to check export progress for.
        progressId (str): Unique identifier for the export progress, obtained from startExport() function.
        token (dict): OAuth2 token obtained from getToken() function.

    Returns:
        dict: A dictionary containing the progress of the export, including the percentage complete and, if complete, the fileId for downloading the exported file.
    
    """

    # validate progressId exists, otherwise potential infinite loop if progressId is None
    if progressId is None:
        raise ValueError("progressId is required")

    url = f"{base_url}surveys/{surveyId}/export-responses/{progressId}"

    headers = { 
        "Authorization": f"Bearer {token['access_token']}"
    }

    response = requests.get(url, 
                            headers=headers,
                            timeout=QUALTRICS_REQUEST_TIMEOUT)
    response.raise_for_status()

    return response.json()['result']


def get_export_file(surveyId: str, fileId: str, token: dict) -> bytes:
    """ Downloads the exported survey responses file from Qualtrics API

    Args:
        surveyId (str): Unique identifier for the survey to download the exported file for.
        fileId (str): Unique identifier for the exported file, obtained from getExportProgress() function.
        token (dict): OAuth2 token obtained from getToken() function.

    Returns: 
        bytes: The content of the exported file in bytes format, which can be saved to a file or processed further.
    
    """

    url = f"{base_url}surveys/{surveyId}/export-responses/{fileId}/file"

    headers = {
        "Authorization": f"Bearer {token['access_token']}"
    }

    response = requests.get(url,
                            headers=headers,
                            timeout=QUALTRICS_REQUEST_TIMEOUT)


    response.raise_for_status()
    return response.content


def get_survey_responses(surveyId: str, run_time: datetime | None = None) -> pd.DataFrame:
    """ Retrieves .csv containing survey responses from Qualtrics API

    Args:
        surveyId (str): Unique identifier for the survey to retrieve responses for.
        run_time (datetime): datetime containing time of execution of function

    Returns:
        pd.DataFrame: A pandas DataFrame containing the survey responses, with each row representing a response and each column representing a question or metadata field.
    
    """
    token = get_token()
    progressId = start_export(surveyId, token)
    progress = get_export_progress(surveyId, progressId, token)
    deadline = time.monotonic() + 900

    while True:
        status = str(progress.get("status", "")).lower()
        percent_complete = float(progress.get("percentComplete", 0))

        if status in {'failed', 'error'}:
            raise RuntimeError(f"Qualtrics export failed for {surveyId}: {progress}")

        if percent_complete >= 100 or status in {'complete', 'completed'}:
            fileId = progress.get("fileId")
            if not fileId:
                raise RuntimeError(f"Export completed without a fileId: {progress}")
            print("Export completed successfully.")
            break

        if time.monotonic() >= deadline:
            raise TimeoutError(f"Export for survey {surveyId} did not complete within 15 minutes.")

        print(f"Export progress: {percent_complete}%")
        time.sleep(3)
        progress = get_export_progress(surveyId, progressId, token)

    # use fileID to retrieve export file
    content = get_export_file(surveyId, fileId, token)

    # unzip file, read csv into pandas dataframe
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        csv_files = [f for f in z.namelist()
                     if not f.endswith('/') 
                     and f.lower().endswith('.csv')]
        if len(csv_files) != 1:
            raise RuntimeError(f"Expected exactly one CSV in Qualtrics export; found {len(csv_files)}: {csv_files}")
        with z.open(csv_files[0]) as csv_file:
            df = pd.read_csv(csv_file)

    # log download operation with timestamp, survey ID, and response count
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "survey": surveyId,
        "operation": "download",
        "response_count": len(df)
    }

    # write log to .json
    timestamp = datetime.now()
    timestamp = timestamp.strftime("%Y-%m-%d_%H-%M-%S")
    log_dir = monthly_directory(LOG_DOWNLOAD_DIR, run_time)
    with open(
        log_dir / f"qualtrics_download_log_{timestamp}.json",
        "a",
        encoding="utf-8" ) as log_file:
        log_file.write(json.dumps(log_entry) + "\n")

    # return df with qualtrics data
    return df


def get_survey_definition(surveyId: str) -> dict:
    """ Retrieves survey definition from Qualtrics API

    Args:
        surveyId (str): Unique identifier for the survey to retrieve definition for.

    Returns:
        dict: A dictionary containing the survey definition, including questions, choices, and other metadata.
    """

    token = get_token() 

    url = f"{base_url}survey-definitions/{surveyId}"

    headers = {
        "Authorization": f"Bearer {token['access_token']}"
    }

    response = requests.get(url,
                             headers=headers,
                             timeout=QUALTRICS_REQUEST_TIMEOUT)
    
    response.raise_for_status()

    return response.json()



if __name__ == "__main__":
    df = get_survey_responses(FALL_WBL_ID)
    survey_json = get_survey_definition(FALL_WBL_ID)
    question_file, choice_file = export_metadata(survey_json, PROCESSED_METADATA_DIR)
