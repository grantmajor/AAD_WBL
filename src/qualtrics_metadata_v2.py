from __future__ import annotations

import csv
import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from config_v2 import (
    PROCESSED_ROOT,
    RAW_ROOT,
    SOURCE_QUALTRICS,
    build_output_path,
    clean_text as base_clean_text,
    normalize_tag,
    survey_family_key,
)
from schema_v2 import CHOICE_SCHEMA, QUESTION_SCHEMA
from tag_registry_v2 import load_registry, resolve_canonical_export_tag, save_registry


def clean_text(value: Any) -> str:
    return html.unescape(base_clean_text(value))


def get_result(survey_json: dict[str, Any]) -> dict[str, Any]:
    return survey_json.get("result", survey_json)


def get_survey_id(survey_json: dict[str, Any]) -> str:
    result = get_result(survey_json)
    return result.get("SurveyID") or result.get("ProjectInfo", {}).get("SurveyID") or ""


def get_survey_name(survey_json: dict[str, Any]) -> str:
    result = get_result(survey_json)
    project_info = result.get("ProjectInfo", {})
    return (
        result.get("SurveyName")
        or project_info.get("ProjectName")
        or project_info.get("SurveyName")
        or get_survey_id(survey_json)
    )


def get_questions(survey_json: dict[str, Any]) -> dict[str, Any]:
    return get_result(survey_json).get("Questions", {})


def is_text_entry(choice: dict[str, Any]) -> bool:
    return str(choice.get("TextEntry", "")).lower() == "true"


def is_multi_select(question: dict[str, Any]) -> bool:
    return str(question.get("Selector", "")).upper() == "MAVR"


def extract_question_rows(
    survey_json: dict[str, Any],
    registry_path: str | Path | None = None,
    save_registry_updates: bool = True,
) -> list[dict[str, Any]]:
    survey_id = get_survey_id(survey_json)
    survey_name = get_survey_name(survey_json)
    family_key = survey_family_key(survey_id, survey_name)
    registry_rows = load_registry(registry_path) if registry_path is not None else load_registry()
    rows: list[dict[str, Any]] = []

    for question_order, (qid, question) in enumerate(get_questions(survey_json).items(), start=1):
        source_question_id = question.get("QuestionID", qid)
        source_export_tag = normalize_tag(question.get("DataExportTag"))
        canonical_tag, registry_rows = resolve_canonical_export_tag(
            registry_rows=registry_rows,
            source_system=SOURCE_QUALTRICS,
            source_survey_id=survey_id,
            source_question_id=source_question_id,
            source_export_tag=source_export_tag,
            question_text=clean_text(question.get("QuestionText")),
            question_type=question.get("QuestionType"),
            survey_name=survey_name,
            suggested_tag=clean_text(question.get("QuestionText")),
        )
        rows.append(
            {
                "survey_id": survey_id,
                "survey_family_key": family_key,
                "source_system": SOURCE_QUALTRICS,
                "source_survey_id": survey_id,
                "question_id": source_question_id,
                "source_question_id": source_question_id,
                "export_tag": source_export_tag,
                "source_export_tag": source_export_tag,
                "canonical_export_tag": canonical_tag,
                "parent_export_tag": None,
                "question_text": clean_text(question.get("QuestionText")),
                "question_type": question.get("QuestionType", ""),
                "question_order": question_order,
                "is_displayable": bool(question.get("QuestionText")),
                "is_multi_select": is_multi_select(question),
                "analysis_category": None,
                "analysis_name": None,
            }
        )

    if save_registry_updates:
        save_registry(registry_rows, registry_path) if registry_path is not None else save_registry(registry_rows)
    return rows


def extract_choice_rows(
    survey_json: dict[str, Any],
    question_rows: list[dict[str, Any]] | None = None,
    registry_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    survey_id = get_survey_id(survey_json)
    survey_name = get_survey_name(survey_json)
    family_key = survey_family_key(survey_id, survey_name)
    question_rows = question_rows or extract_question_rows(survey_json, registry_path=registry_path)
    question_map = {row["source_question_id"]: row for row in question_rows}
    rows: list[dict[str, Any]] = []

    for _, question in get_questions(survey_json).items():
        source_question_id = question.get("QuestionID")
        question_row = question_map.get(source_question_id)
        if not question_row:
            continue
        for choice_order, (cid, choice) in enumerate(question.get("Choices", {}).items(), start=1):
            rows.append(
                {
                    "survey_id": survey_id,
                    "survey_family_key": family_key,
                    "source_system": SOURCE_QUALTRICS,
                    "source_survey_id": survey_id,
                    "question_id": question_row["question_id"],
                    "source_question_id": question_row["source_question_id"],
                    "export_tag": question_row["export_tag"],
                    "source_export_tag": question_row["source_export_tag"],
                    "canonical_export_tag": question_row["canonical_export_tag"],
                    "choice_id": choice.get("ChoiceID", cid),
                    "choice_text": clean_text(choice.get("Display")),
                    "text_entry": is_text_entry(choice),
                    "choice_order": choice_order,
                }
            )
    return rows


def write_csv(file_path: str | Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    with open(file_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def export_metadata(
    survey_json: dict[str, Any],
    run_time: datetime | None = None,
    registry_path: str | Path | None = None,
) -> tuple[str, str, str]:
    survey_id = get_survey_id(survey_json)
    question_rows = extract_question_rows(survey_json, registry_path=registry_path)
    choice_rows = extract_choice_rows(survey_json, question_rows=question_rows, registry_path=registry_path)

    raw_file = build_output_path(RAW_ROOT, SOURCE_QUALTRICS, "metadata", survey_id, "raw_definition", "json", run_time)
    question_file = build_output_path(PROCESSED_ROOT, SOURCE_QUALTRICS, "metadata", survey_id, "questions", "csv", run_time)
    choice_file = build_output_path(PROCESSED_ROOT, SOURCE_QUALTRICS, "metadata", survey_id, "choices", "csv", run_time)

    raw_file.parent.mkdir(parents=True, exist_ok=True)
    question_file.parent.mkdir(parents=True, exist_ok=True)
    choice_file.parent.mkdir(parents=True, exist_ok=True)

    raw_file.write_text(json.dumps(survey_json, indent=2), encoding="utf-8")
    write_csv(question_file, question_rows, QUESTION_SCHEMA)
    write_csv(choice_file, choice_rows, CHOICE_SCHEMA)
    return str(question_file), str(choice_file), str(raw_file)
