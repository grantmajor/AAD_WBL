from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from dotenv import load_dotenv
import os
from config import FORM_IDS, SHEET_ID



SCOPES =  ['https://www.googleapis.com/auth/spreadsheets.readonly',
           'https://www.googleapis.com/auth/forms.body.readonly',
           'https://www.googleapis.com/auth/forms.responses.readonly']
CLIENT_SECRET_FILE = 'credentials.json'
TOKEN_FILE = 'token.json'

load_dotenv()
spreadsheet_id = SHEET_ID
form_ids = FORM_IDS

# ranges for each tab of survey data spreadsheet
RANGES = {'final_semester_survey': "'Final Semester Survey'!A:Z",
          'project_based_learning_reflection': "'Project Based Learning Reflection'!A:Z",
          'employer_student_survey': "'Employer-Student Survey'!A:Z",
          'collaborator_survey': "'Collaborator Survey'!A:Z",
          'student_internship_survey': "'Student Internship Survey'!A:Z"}  


def get_google_credentials() -> Credentials:

    creds = None

    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, 'w', encoding='utf-8') as token:
            token.write(creds.to_json())

    return creds

def get_forms_service(creds: Credentials):
    return build('forms', 'v1', credentials=creds)

def get_sheets_service(creds: Credentials):
    return build('sheets', 'v4', credentials=creds)

def get_form_definition(service, form_id: str) -> dict:
    return service.forms().get(formId=form_id).execute()

def get_sheet_values(service,spreadsheet_id: str, range_name: str) -> list[list[str]]:
    results = service.spreadsheets().values().get(spreadsheetId=spreadsheet_id, range=range_name).execute()
    return results.get('values', [])



creds = get_google_credentials()
forms_service = get_forms_service(creds)
sheets_service = get_sheets_service(creds)

print(get_form_definition(forms_service, form_ids['final_semester_survey']))
print(get_sheet_values(sheets_service, spreadsheet_id, RANGES['final_semester_survey']))
