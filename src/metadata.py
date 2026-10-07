import csv
import html
import re
from datetime import datetime
from pathlib import Path
import json
from config import (
    QUESTION_COLS,
    CHOICE_COLS,
    RAW_METADATA_DIR,
    PROCESSED_METADATA_DIR,
    normalize_export_tag
)


TAG_RE = re.compile(r'<[^>]+>')
SPACE_RE = re.compile(r'\s+')


def get_result(survey_json):
    return survey_json.get("result", survey_json)

def get_survey_id(survey_json):
    result = get_result(survey_json)
    return result.get("SurveyID") or result['ProjectInfo']['SurveyID']

def get_questions(survey_json):
    result = get_result(survey_json)
    return result['Questions']

def is_text_entry(choice):
    return str(choice.get("TextEntry", "")).lower() == "true"

def clean_text(value):
    if value is None:
        return ""
    text = html.unescape(str(value))
    text = TAG_RE.sub(" ", text)
    return SPACE_RE.sub(" ", text).strip()

def extract_question_rows(survey_json):
    survey_id = get_survey_id(survey_json)
    questions = get_questions(survey_json)
    rows = []
    for qid, question in questions.items():
        row = {
            "survey_id": survey_id,
            "question_id": question.get("QuestionID", qid),
            "question_text": clean_text(question.get("QuestionText")),
            "export_tag": normalize_export_tag(question['DataExportTag']) if question.get('DataExportTag') else None,
            "question_type": question.get("QuestionType", "")
        }
        rows.append(row)
    return rows

def extract_choice_rows(survey_json):
    survey_id = get_survey_id(survey_json)
    questions = get_questions(survey_json)
    rows = []
    for qid, question in questions.items():
        choices = question.get("Choices", {})
        for cid, choice in choices.items():
            row = {
                "survey_id": survey_id,
                "question_id": question.get("QuestionID", qid),
                "export_tag": question.get("DataExportTag") or None,
                "choice_id": choice.get("ChoiceID", cid),
                "choice_text": clean_text(choice.get("Display")),
                "text_entry": is_text_entry(choice)
            }
            rows.append(row)
    return rows

def write_csv(file_path, rows, cols):
    with open(file_path, mode='w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)

def export_metadata(survey_json, raw_out_dir=RAW_METADATA_DIR, clean_out_dir=PROCESSED_METADATA_DIR):

    timestamp = datetime.now()
    timestamp = timestamp.strftime("%Y-%m-%d_%H-%M-%S")

    raw_out_dir = Path(raw_out_dir)
    raw_out_dir.mkdir(parents=True, exist_ok=True)
    
    clean_out_dir = Path(clean_out_dir)
    clean_out_dir.mkdir(parents=True, exist_ok=True)
    survey_id = get_survey_id(survey_json)

    question_rows = extract_question_rows(survey_json)
    choice_rows = extract_choice_rows(survey_json)

    raw_file = raw_out_dir / f"{survey_id}_raw_{timestamp}.json"
    question_file = clean_out_dir / f"{survey_id}_questions_{timestamp}.csv"
    choice_file = clean_out_dir / f"{survey_id}_choices_{timestamp}.csv"



    with open(raw_file, 'w', encoding='utf-8') as file:
        json.dump(survey_json, file, indent=4)
    write_csv(question_file, question_rows, QUESTION_COLS)
    write_csv(choice_file, choice_rows, CHOICE_COLS)

    return question_file, choice_file

