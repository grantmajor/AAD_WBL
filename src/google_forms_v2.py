from __future__ import annotations

import os

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config_v2 import FORM_IDS, GOOGLE_CLIENT_SECRET_FILE, GOOGLE_SHEET_RANGES, GOOGLE_TOKEN_FILE

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/forms.body.readonly",
    "https://www.googleapis.com/auth/forms.responses.readonly",
]

RANGES = GOOGLE_SHEET_RANGES


def get_google_credentials() -> Credentials:
    creds = None

    if os.path.exists(GOOGLE_TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(GOOGLE_TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(GOOGLE_CLIENT_SECRET_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(GOOGLE_TOKEN_FILE, "w", encoding="utf-8") as token:
            token.write(creds.to_json())

    return creds


def get_forms_service(creds: Credentials):
    return build("forms", "v1", credentials=creds)


def get_sheets_service(creds: Credentials):
    return build("sheets", "v4", credentials=creds)


def get_form_definition(service, form_id: str) -> dict:
    return service.forms().get(formId=form_id).execute()


def get_sheet_values(service, spreadsheet_id: str, range_name: str) -> list[list[str]]:
    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=spreadsheet_id, range=range_name)
        .execute()
    )
    return result.get("values", [])


def get_known_form_id(range_key: str) -> str:
    if range_key not in FORM_IDS:
        valid = ", ".join(sorted(FORM_IDS))
        raise ValueError(f"Unknown Google form key '{range_key}'. Valid keys: {valid}")
    return FORM_IDS[range_key]
