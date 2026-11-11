from __future__ import annotations

import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from config_v2 import (
    PROCESSED_ROOT,
    RAW_ROOT,
    SOURCE_GOOGLE_FORMS,
    build_output_path,
    clean_text as base_clean_text,
    make_google_source_export_tag,
    normalize_tag,
    survey_family_key,
)
from schema_v2 import CHOICE_SCHEMA, QUESTION_SCHEMA
from tag_registry_v2 import load_registry, resolve_canonical_export_tag, save_registry

CHOICE_TYPE_MAP = {
    "RADIO": "multiple_choice",
    "DROP_DOWN": "dropdown",
    "CHECKBOX": "checkbox",
}


def clean_text(value: Any) -> str:
    return html.unescape(base_clean_text(value))


def get_result(form_json: dict[str, Any]) -> dict[str, Any]:
    return form_json.get("result", form_json)


def get_form_id(form_json: dict[str, Any]) -> str:
    return get_result(form_json).get("formId", "")


def get_survey_id(form_json: dict[str, Any]) -> str:
    return get_form_id(form_json)


def get_survey_name(form_json: dict[str, Any]) -> str:
    result = get_result(form_json)
    info = result.get("info", {})
    return info.get("title") or get_survey_id(form_json)


def get_form_items(form_json: dict[str, Any]) -> list[dict[str, Any]]:
    return get_result(form_json).get("items", [])


def infer_question_type(question: dict[str, Any]) -> str:
    if "choiceQuestion" in question:
        raw_type = question["choiceQuestion"].get("type", "")
        return CHOICE_TYPE_MAP.get(raw_type, raw_type.lower() or "choice")
    if "textQuestion" in question:
        return "paragraph_text" if question["textQuestion"].get("paragraph") else "text"
    if "scaleQuestion" in question:
        return "scale"
    if "dateQuestion" in question:
        return "date"
    if "timeQuestion" in question:
        return "duration" if question["timeQuestion"].get("duration") else "time"
    if "fileUploadQuestion" in question:
        return "file_upload"
    if "rowQuestion" in question:
        return "grid_row"
    return "unknown"


def is_multi_select(question: dict[str, Any]) -> bool:
    return question.get("choiceQuestion", {}).get("type") == "CHECKBOX"


def make_suggested_tag(*parts: Any) -> str | None:
    values = [clean_text(part) for part in parts if clean_text(part)]
    if not values:
        return None
    return normalize_tag(" ".join(values))


def iter_form_questions(form_json: dict[str, Any]) -> Iterable[dict[str, Any]]:
    for item_order, item in enumerate(get_form_items(form_json), start=1):
        item_id = item.get("itemId") or f"item_{item_order}"
        item_title = clean_text(item.get("title"))
        item_description = clean_text(item.get("description"))

        question_item = item.get("questionItem")
        if question_item:
            question = question_item.get("question", {})
            question_id = question.get("questionId") or item_id
            yield {
                "item_id": item_id,
                "item_title": item_title,
                "item_description": item_description,
                "question": question,
                "question_id": question_id,
                "source_question_id": question_id,
                "question_text": item_title,
                "suggested_tag": make_suggested_tag(item_title),
                "question_order": item_order,
                "is_displayable": bool(item_title),
                "is_multi_select": is_multi_select(question),
                "question_type": infer_question_type(question),
                "parent_export_tag": None,
                "group_columns": None,
            }
            continue

        group_item = item.get("questionGroupItem")
        if group_item:
            columns = group_item.get("grid", {}).get("columns", {}).get("options", [])
            for sub_order, question in enumerate(group_item.get("questions", []), start=1):
                row_title = clean_text(question.get("rowQuestion", {}).get("title"))
                question_id = question.get("questionId") or f"{item_id}_{sub_order}"
                yield {
                    "item_id": item_id,
                    "item_title": item_title,
                    "item_description": item_description,
                    "question": question,
                    "question_id": question_id,
                    "source_question_id": question_id,
                    "question_text": row_title or item_title or f"question_{sub_order}",
                    "suggested_tag": make_suggested_tag(item_title, row_title or sub_order),
                    "question_order": item_order,
                    "is_displayable": bool(row_title or item_title),
                    "is_multi_select": False,
                    "question_type": infer_question_type(question),
                    "parent_export_tag": None,
                    "group_columns": columns,
                }


def extract_question_rows(
    form_json: dict[str, Any],
    registry_path: str | Path | None = None,
    save_registry_updates: bool = True,
) -> list[dict[str, Any]]:
    survey_id = get_survey_id(form_json)
    survey_name = get_survey_name(form_json)
    family_key = survey_family_key(survey_id, survey_name)
    registry_rows = load_registry(registry_path) if registry_path is not None else load_registry()
    rows: list[dict[str, Any]] = []

    for question_data in iter_form_questions(form_json):
        source_question_id = question_data["source_question_id"]
        source_export_tag = make_google_source_export_tag(source_question_id)
        canonical_tag, registry_rows = resolve_canonical_export_tag(
            registry_rows=registry_rows,
            source_system=SOURCE_GOOGLE_FORMS,
            source_survey_id=survey_id,
            source_question_id=source_question_id,
            source_export_tag=source_export_tag,
            question_text=question_data["question_text"],
            question_type=question_data["question_type"],
            survey_name=survey_name,
            suggested_tag=question_data["suggested_tag"],
        )
        rows.append(
            {
                "survey_id": survey_id,
                "survey_family_key": family_key,
                "source_system": SOURCE_GOOGLE_FORMS,
                "source_survey_id": survey_id,
                "question_id": source_question_id,
                "source_question_id": source_question_id,
                "export_tag": source_export_tag,
                "source_export_tag": source_export_tag,
                "canonical_export_tag": canonical_tag,
                "parent_export_tag": question_data["parent_export_tag"],
                "question_text": question_data["question_text"],
                "question_type": question_data["question_type"],
                "question_order": question_data["question_order"],
                "is_displayable": question_data["is_displayable"],
                "is_multi_select": question_data["is_multi_select"],
                "analysis_category": None,
                "analysis_name": None,
            }
        )

    if save_registry_updates:
        save_registry(registry_rows, registry_path) if registry_path is not None else save_registry(registry_rows)
    return rows


def build_choice_rows_for_choice_question(
    *,
    survey_id: str,
    family_key: str,
    question_row: dict[str, Any],
    question: dict[str, Any],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    options = question.get("choiceQuestion", {}).get("options", [])
    for choice_order, option in enumerate(options, start=1):
        rows.append(
            {
                "survey_id": survey_id,
                "survey_family_key": family_key,
                "source_system": SOURCE_GOOGLE_FORMS,
                "source_survey_id": survey_id,
                "question_id": question_row["question_id"],
                "source_question_id": question_row["source_question_id"],
                "export_tag": question_row["export_tag"],
                "source_export_tag": question_row["source_export_tag"],
                "canonical_export_tag": question_row["canonical_export_tag"],
                "choice_id": str(choice_order),
                "choice_text": clean_text(option.get("value")),
                "text_entry": False,
                "choice_order": choice_order,
            }
        )
    return rows


def build_choice_rows_for_scale_question(
    *,
    survey_id: str,
    family_key: str,
    question_row: dict[str, Any],
    question: dict[str, Any],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    scale = question.get("scaleQuestion", {})
    low = scale.get("low")
    high = scale.get("high")
    if low is None or high is None:
        return rows

    low_value = int(low)
    high_value = int(high)
    for choice_order, value in enumerate(range(low_value, high_value + 1), start=1):
        choice_text = str(value)
        if value == low_value and scale.get("lowLabel"):
            choice_text = f"{choice_text} - {clean_text(scale['lowLabel'])}"
        elif value == high_value and scale.get("highLabel"):
            choice_text = f"{choice_text} - {clean_text(scale['highLabel'])}"
        rows.append(
            {
                "survey_id": survey_id,
                "survey_family_key": family_key,
                "source_system": SOURCE_GOOGLE_FORMS,
                "source_survey_id": survey_id,
                "question_id": question_row["question_id"],
                "source_question_id": question_row["source_question_id"],
                "export_tag": question_row["export_tag"],
                "source_export_tag": question_row["source_export_tag"],
                "canonical_export_tag": question_row["canonical_export_tag"],
                "choice_id": str(value),
                "choice_text": choice_text,
                "text_entry": False,
                "choice_order": choice_order,
            }
        )
    return rows


def build_choice_rows_for_group_question(
    *,
    survey_id: str,
    family_key: str,
    question_row: dict[str, Any],
    group_columns: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for choice_order, option in enumerate(group_columns or [], start=1):
        rows.append(
            {
                "survey_id": survey_id,
                "survey_family_key": family_key,
                "source_system": SOURCE_GOOGLE_FORMS,
                "source_survey_id": survey_id,
                "question_id": question_row["question_id"],
                "source_question_id": question_row["source_question_id"],
                "export_tag": question_row["export_tag"],
                "source_export_tag": question_row["source_export_tag"],
                "canonical_export_tag": question_row["canonical_export_tag"],
                "choice_id": str(choice_order),
                "choice_text": clean_text(option.get("value")),
                "text_entry": False,
                "choice_order": choice_order,
            }
        )
    return rows


def extract_choice_rows(
    form_json: dict[str, Any],
    question_rows: list[dict[str, Any]] | None = None,
    registry_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    survey_id = get_survey_id(form_json)
    survey_name = get_survey_name(form_json)
    family_key = survey_family_key(survey_id, survey_name)
    question_rows = question_rows or extract_question_rows(form_json, registry_path=registry_path)
    question_map = {row["source_question_id"]: row for row in question_rows}
    rows: list[dict[str, Any]] = []

    for question_data in iter_form_questions(form_json):
        question = question_data["question"]
        question_row = question_map[question_data["source_question_id"]]
        if "choiceQuestion" in question:
            rows.extend(
                build_choice_rows_for_choice_question(
                    survey_id=survey_id,
                    family_key=family_key,
                    question_row=question_row,
                    question=question,
                )
            )
        elif "scaleQuestion" in question:
            rows.extend(
                build_choice_rows_for_scale_question(
                    survey_id=survey_id,
                    family_key=family_key,
                    question_row=question_row,
                    question=question,
                )
            )
        elif question_data.get("group_columns"):
            rows.extend(
                build_choice_rows_for_group_question(
                    survey_id=survey_id,
                    family_key=family_key,
                    question_row=question_row,
                    group_columns=question_data["group_columns"],
                )
            )
    return rows


def write_csv(file_path: str | Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    with open(file_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def export_metadata(
    form_json: dict[str, Any],
    run_time: datetime | None = None,
    registry_path: str | Path | None = None,
) -> tuple[str, str, str]:
    survey_id = get_survey_id(form_json)
    question_rows = extract_question_rows(form_json, registry_path=registry_path)
    choice_rows = extract_choice_rows(form_json, question_rows=question_rows, registry_path=registry_path)

    raw_file = build_output_path(RAW_ROOT, SOURCE_GOOGLE_FORMS, "metadata", survey_id, "raw_definition", "json", run_time)
    question_file = build_output_path(PROCESSED_ROOT, SOURCE_GOOGLE_FORMS, "metadata", survey_id, "questions", "csv", run_time)
    choice_file = build_output_path(PROCESSED_ROOT, SOURCE_GOOGLE_FORMS, "metadata", survey_id, "choices", "csv", run_time)

    raw_file.parent.mkdir(parents=True, exist_ok=True)
    question_file.parent.mkdir(parents=True, exist_ok=True)
    choice_file.parent.mkdir(parents=True, exist_ok=True)

    raw_file.write_text(json.dumps(form_json, indent=2), encoding="utf-8")
    write_csv(question_file, question_rows, QUESTION_SCHEMA)
    write_csv(choice_file, choice_rows, CHOICE_SCHEMA)
    return str(question_file), str(choice_file), str(raw_file)
