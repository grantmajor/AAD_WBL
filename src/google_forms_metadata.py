import csv
import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable
from schema import QUESTION_SCHEMA, CHOICE_SCHEMA

# 
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

CHOICE_TYPE_MAP = {
    'RADIO': 'multiple_choice',
    'DROP_DOWN': 'dropdown',
    'CHECKBOX': 'checkbox',
}


# converts text to data-friendly identifier
def normalize_export_tag(value: Any) -> str | None:
    if value is None:
        return None
    text = clean_text(value).lower()
    text = NON_ALNUM_RE.sub("_", text).strip("_")
    return text or None

def monthly_directory(base_dir: str | Path, run_time: datetime | None = None) -> Path:
    base_path = Path(base_dir)
    when = run_time or datetime.now()
    out_dir = base_path / when.strftime("%Y-%m")
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir

def get_result(form_json: dict[str, Any]) -> dict[str, Any]:
    return form_json.get('result', form_json)

def get_form_id(form_json: dict[str, Any]) -> str:
    result = get_result(form_json)
    return result.get('formId', '')

def get_survey_id(form_json: dict[str, Any]) -> str:
    return get_form_id(form_json)

def get_survey_name(form_json: dict[str, Any]) -> str:
    result = get_result(form_json)
    info = result.get('info', {})
    return info.get('title') or get_survey_id(form_json)

def get_form_items(form_json: dict[str, Any]) -> list[dict[str, Any]]:
    result = get_result(form_json)
    return result.get('items', [])

def clean_text(value: Any) -> str:
    if value is None:
        return ''
    text = html.unescape(str(value))
    text = TAG_RE.sub(' ', text)
    text = SPACE_RE.sub(' ', text).strip()
    return SPACE_RE.sub(' ', text).strip()

def make_export_tag(*parts: Any) -> str | None:
    cleaned_parts = [clean_text(part) for part in parts]
    text = ' '.join(part for part in cleaned_parts if part)
    return normalize_export_tag(text) if text else None

def infer_question_type(question: dict[str, Any]) -> str:
    if 'choiceQuestion' in question:
        raw_type = question['choiceQuestion'].get('type', '')
        return CHOICE_TYPE_MAP.get(raw_type, raw_type.lower() or 'choice')
    if 'textQuestion' in question:
        return 'paragraph_text' if question['textQuestion'].get('paragraph') else 'text'
    if 'scaleQuestion' in question:
        return 'scale'
    if 'dateQuestion' in question:
        return 'date'
    if 'timeQuestion' in question:
        return 'duration' if question['timeQuestion'].get('duration') else 'time'
    if 'fileUploadQuestion' in question:
        return 'file_upload'
    if 'rowQuestion' in question:
        return 'grid_row'
    return 'unknown'

def is_multi_select(question: dict[str, Any]) -> bool:
    choice_question = question.get('choiceQuestion', {})
    return choice_question.get('type') == 'CHECKBOX'

def iter_form_questions(form_json: dict[str, Any]) -> Iterable[dict[str, any]]:
    for item_order, item in enumerate(get_form_items(form_json), start=1):
        item_id = item.get('itemId') or f"item_{item_order}"
        item_title = clean_text(item.get('title'))
        item_description = clean_text(item.get('description'))

        question_item = item.get('questionItem')
        if question_item:
            question = question_item.get('question', {})
            question_id = question.get('questionId') or item_id
            yield { 
                'item': item,
                'item_id': item,
                'item_title': item_title,
                'item_description': item_description,
                'question': question,
                'question_id': question_id,
                'question_text': item_title,
                'export_tag': make_export_tag(item_title),
                'question_order': item_order,
                'is_displayable': bool(item_title),
                'is_multi_select': is_multi_select(question),
                'question_type': infer_question_type(question),
                'group_columns': None,
            }
            continue

        group_item = item.get('questionGroupItem')
        if group_item:
            columns = (
                group_item.get('grid', {}).get('columns', {}).get('options', []))

            for sub_order, question in enumerate(group_item.get('questions', []), start=1):
                row_title = clean_text(question.get('rowQuestion', {}).get('title'))
                question_id = question.get('questionId') or f'{item_id}_{sub_order}'
                question_text = row_title or item_title or f'question_{sub_order}'
                export_tag = make_export_tag(item_title, row_title or sub_order)
                yield {
                    "item": item,
                    "item_id": item_id,
                    "item_title": item_title,
                    "item_description": item_description,
                    "question": question,
                    "question_id": question_id,
                    "question_text": question_text,
                    "export_tag": export_tag,
                    "question_order": item_order,
                    "is_displayable": bool(question_text),
                    "is_multi_select": False,
                    "question_type": infer_question_type(question),
                    "group_columns": columns,

                }


def extract_question_rows(form_json: dict[str, Any]) -> list[dict[str, Any]]:
    survey_id = get_survey_id(form_json)
    rows: list[dict[str, Any]] = []

    for question_data in iter_form_questions(form_json):
        rows.append({
            'survey_id': survey_id,
            'question_id': question_data['question_id'],
            'question_text': question_data['question_text'],
            'export_tag': question_data['export_tag'],
            'question_type': question_data['question_type'],
            'question_order': question_data['question_order'],
            'is_displayable': question_data['is_displayable'],
            'is_multi_select': question_data['is_multi_select'],
            'analysis_category': None,
            'analysis_name': None
        })

    return rows


def build_choice_rows_for_choice_question(
    survey_id: str,
    question_id: str,
    export_tag: str | None,
    question: dict[str, Any],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    options = question.get("choiceQuestion", {}).get("options", [])

    for choice_order, option in enumerate(options, start=1):
        choice_text = clean_text(option.get("value"))
        rows.append({
            "survey_id": survey_id,
            "question_id": question_id,
            "export_tag": export_tag,
            "choice_id": str(choice_order),
            "choice_text": choice_text,
            "text_entry": False,
            "choice_order": choice_order,
        })

    return rows


def build_choice_rows_for_scale_question(
    survey_id: str,
    question_id: str,
    export_tag: str | None,
    question: dict[str, Any],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    scale = question.get("scaleQuestion", {})
    low = scale.get("low")
    high = scale.get("high")

    if low is None or high is None:
        return rows

    for choice_order, value in enumerate(range(int(low), int(high) + 1), start=1):
        choice_text = str(value)
        if value == int(low) and scale.get("lowLabel"):
            choice_text = f"{choice_text} - {clean_text(scale['lowLabel'])}"
        elif value == int(high) and scale.get("highLabel"):
            choice_text = f"{choice_text} - {clean_text(scale['highLabel'])}"

        rows.append({
            "survey_id": survey_id,
            "question_id": question_id,
            "export_tag": export_tag,
            "choice_id": str(value),
            "choice_text": choice_text,
            "text_entry": False,
            "choice_order": choice_order,
        })

    return rows


def build_choice_rows_for_group_question(
    survey_id: str,
    question_id: str,
    export_tag: str | None,
    group_columns: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    for choice_order, option in enumerate(group_columns or [], start=1):
        rows.append({
            "survey_id": survey_id,
            "question_id": question_id,
            "export_tag": export_tag,
            "choice_id": str(choice_order),
            "choice_text": clean_text(option.get("value")),
            "text_entry": False,
            "choice_order": choice_order,
        })

    return rows


def extract_choice_rows(form_json: dict[str, Any]) -> list[dict[str, Any]]:
    survey_id = get_survey_id(form_json)
    rows: list[dict[str, Any]] = []

    for question_data in iter_form_questions(form_json):
        question = question_data["question"]
        question_id = question_data["question_id"]
        export_tag = question_data["export_tag"]

        if "choiceQuestion" in question:
            rows.extend(
                build_choice_rows_for_choice_question(
                    survey_id, question_id, export_tag, question
                )
            )
        elif "scaleQuestion" in question:
            rows.extend(
                build_choice_rows_for_scale_question(
                    survey_id, question_id, export_tag, question
                )
            )
        elif question_data.get("group_columns"):
            rows.extend(
                build_choice_rows_for_group_question(
                    survey_id,
                    question_id,
                    export_tag,
                    question_data["group_columns"],
                )
            )

    return rows


def write_csv(file_path: str | Path, rows: list[dict[str, Any]], cols: list[str]) -> None:
    with open(file_path, mode="w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def export_metadata(
    form_json: dict[str, Any],
    raw_out_dir: str | Path = "data/raw/google_forms/metadata",
    clean_out_dir: str | Path = "data/processed/google_forms/metadata",
    run_time: datetime | None = None,
) -> tuple[str, str]:
    timestamp = (run_time or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")

    raw_out_dir = monthly_directory(raw_out_dir, run_time)
    clean_out_dir = monthly_directory(clean_out_dir, run_time)

    survey_id = get_survey_id(form_json)
    question_rows = extract_question_rows(form_json)
    choice_rows = extract_choice_rows(form_json)

    raw_file = raw_out_dir / f"{survey_id}_raw_{timestamp}.json"
    question_file = clean_out_dir / f"{survey_id}_questions_{timestamp}.csv"
    choice_file = clean_out_dir / f"{survey_id}_choices_{timestamp}.csv"

    with open(raw_file, "w", encoding="utf-8") as file:
        json.dump(form_json, file, indent=4)

    write_csv(question_file, question_rows, QUESTION_SCHEMA)
    write_csv(choice_file, choice_rows, CHOICE_SCHEMA)

    return str(question_file), str(choice_file)