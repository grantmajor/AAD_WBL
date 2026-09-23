import os 
import requests
from oauthlib.oauth2 import BackendApplicationClient
from requests_oauthlib import OAuth2Session
from dotenv import load_dotenv
import pandas as pd
import zipfile 
from metadata import export_metadata
import io
import json
from datetime import datetime
import time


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

# dict of survey ids
FALL_WBL_ID = "SV_5AenseI24akQLY2"



def getToken():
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
        data=data
    )

    response.raise_for_status()

    return response.json()


def startExport(surveyId, token):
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
                             json=data)

    response.raise_for_status()

    return response.json()['result']['progressId']


def getExportProgress(surveyId, progressId, token):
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
                            headers=headers)
    response.raise_for_status()

    return response.json()['result']


def getExportFile(surveyId, fileId, token):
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
                            headers=headers)

    return response.content


def getSurveyResponses(surveyId):
    """ Retrieves .csv containing survey responses from Qualtrics API

    Args:
        surveyId (str): Unique identifier for the survey to retrieve responses for.

    Returns:
        pd.DataFrame: A pandas DataFrame containing the survey responses, with each row representing a response and each column representing a question or metadata field.
    
    """
    token = getToken()
    progressId = startExport(surveyId, token)
    percent = getExportProgress(surveyId, progressId, token)

    # wait for export to complete, update every 5s with progress
    while(percent['percentComplete'] < 100):
        time.sleep(5)
        percent = getExportProgress(surveyId, progressId, token)
        print(f"Export progress: {percent['percentComplete']}%")

    # get fileID after the export finishes
    fileId = getExportProgress(surveyId, progressId, token)['fileId']

    # use fileID to retrieve export file
    content = getExportFile(surveyId, fileId, token)

    # unzip file, read csv into pandas dataframe
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        print("Files in ZIP:", z.namelist())
        csv_filename = z.namelist()[0]
        df = pd.read_csv(z.open(csv_filename))

    # log download operation with timestamp, survey ID, and response count
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "survey": FALL_WBL_ID,
        "operation": "download",
        "response_count": len(df)
    }

    # write log to .json
    with open("logs/qualtrics_download_log.json", "a") as log_file:
        log_file.write(json.dumps(log_entry) + "\n")

    # return df with qualtrics data
    return df


def getSurveyDefinition(surveyId):
    """ Retrieves survey definition from Qualtrics API

    Args:
        surveyId (str): Unique identifier for the survey to retrieve definition for.

    Returns:
        dict: A dictionary containing the survey definition, including questions, choices, and other metadata.
    """

    token = getToken() 

    url = f"{base_url}/survey-definitions/{surveyId}"

    headers = {
        "Authorization": f"Bearer {token['access_token']}"
    }

    response = requests.get(url,
                             headers=headers)
    
    response.raise_for_status()

    return response.json()



if __name__ == "__main__":
    df = getSurveyResponses(FALL_WBL_ID)
    survey_json = getSurveyDefinition(FALL_WBL_ID)
    question_file, choice_file = export_metadata(survey_json, "data/processed/qualtrics/metadata")
