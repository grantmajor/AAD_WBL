import csv
import html
import json
import re
from datetime import datetime
from pathlib import Path

from config import (
    QUESTION_COLS,
    CHOICE_COLS,
    RAW_METADATA_DIR,
    PROCESSED_METADATA_DIR,
    normalize_export_tag,
    monthly_directory
)

TAG_RE = re.compile(r'<[^>]+>')
SPACE_RE = re.compile(r'\s+')


def get_result(survey_json):
    return survey_json.get('result', survey_json)


def get_survey_id(survey_json):
    result = get_result(survey_json)
    return result.get('SurveyID') or result['ProjectInfo']['SurveyID']


def get_survey_name(survey_json):
    result = get_result(survey_json)
    project_info = result.get('ProjectInfo', {})
    return (
        result.get('SurveyName')
        or project_info.get('ProjectName')
        or project_info.get('SurveyName')
        or get_survey_id(survey_json)
    )


def get_questions(survey_json):
    result = get_result(survey_json)
    return result['Questions']


def is_text_entry(choice):
    return str(choice.get('TextEntry', '')).lower() == 'true'


def is_multi_select(question):
    return str(question.get('Selector', '')).upper() == 'MAVR'


def clean_text(value):
    if value is None:
        return ''
    text = html.unescape(str(value))
    text = TAG_RE.sub(' ', text)
    return SPACE_RE.sub(' ', text).strip()


def extract_question_rows(survey_json):
    survey_id = get_survey_id(survey_json)
    rows = []
    for question_order, (qid, question) in enumerate(get_questions(survey_json).items(), start=1):
        export_tag = (
            normalize_export_tag(question['DataExportTag'])
            if question.get('DataExportTag')
            else None
        )
        rows.append({
            'survey_id': survey_id,
            'question_id': question.get('QuestionID', qid),
            'question_text': clean_text(question.get('QuestionText')),
            'export_tag': export_tag,
            'question_type': question.get('QuestionType', ''),
            'question_order': question_order,
            'is_displayable': bool(question.get('QuestionText')),
            'is_multi_select': is_multi_select(question),
            'analysis_category': None,
            'analysis_name': None,
        })
    return rows


def extract_choice_rows(survey_json):
    survey_id = get_survey_id(survey_json)
    rows = []
    for _, question in get_questions(survey_json).items():
        question_id = question.get('QuestionID')
        question_export_tag = (
            normalize_export_tag(question['DataExportTag'])
            if question.get('DataExportTag')
            else None
        )
        for choice_order, (cid, choice) in enumerate(
            question.get('Choices', {}).items(), start=1
        ):
            rows.append({
                'survey_id': survey_id,
                'question_id': question_id,
                'export_tag': question_export_tag,
                'choice_id': choice.get('ChoiceID', cid),
                'choice_text': clean_text(choice.get('Display')),
                'text_entry': is_text_entry(choice),
                'choice_order': choice_order,
            })
    return rows


def write_csv(file_path, rows, cols):
    with open(file_path, mode='w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=cols, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def export_metadata(
    survey_json,
    raw_out_dir=RAW_METADATA_DIR,
    clean_out_dir=PROCESSED_METADATA_DIR,
    run_time: datetime | None = None,
):
    timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')

    raw_out_dir = monthly_directory(raw_out_dir, run_time)
    clean_out_dir = monthly_directory(clean_out_dir, run_time)


    survey_id = get_survey_id(survey_json)
    question_rows = extract_question_rows(survey_json)
    choice_rows = extract_choice_rows(survey_json)

    raw_file = raw_out_dir / f'{survey_id}_raw_{timestamp}.json'
    question_file = clean_out_dir / f'{survey_id}_questions_{timestamp}.csv'
    choice_file = clean_out_dir / f'{survey_id}_choices_{timestamp}.csv'

    with open(raw_file, 'w', encoding='utf-8') as file:
        json.dump(survey_json, file, indent=4)

    write_csv(question_file, question_rows, QUESTION_COLS)
    write_csv(choice_file, choice_rows, CHOICE_COLS)

    return str(question_file), str(choice_file)