import csv
import json
from datetime import datetime
from pathlib import Path

import pytest

from google_forms_metadata import (
    clean_text,
    extract_choice_rows,
    extract_question_rows,
    export_metadata,
    normalize_export_tag,
)
from schema import CHOICE_SCHEMA, QUESTION_SCHEMA


@pytest.fixture
def sample_form_json() -> dict:
    return {
        "formId": "form_123",
        "info": {"title": "AAD Survey Manager Test Form"},
        "items": [
            {
                "itemId": "item_1",
                "title": "Student Name",
                "description": "Required <b>field</b>",
                "questionItem": {
                    "question": {
                        "questionId": "q_text",
                        "textQuestion": {"paragraph": False},
                    }
                },
            },
            {
                "itemId": "item_2",
                "title": "Which tools did you use?",
                "questionItem": {
                    "question": {
                        "questionId": "q_checkbox",
                        "choiceQuestion": {
                            "type": "CHECKBOX",
                            "options": [
                                {"value": "Python"},
                                {"value": "SQL"},
                                {"value": "Excel"},
                            ],
                        },
                    }
                },
            },
            {
                "itemId": "item_3",
                "title": "Rate the internship experience",
                "questionItem": {
                    "question": {
                        "questionId": "q_scale",
                        "scaleQuestion": {
                            "low": 1,
                            "high": 5,
                            "lowLabel": "Poor",
                            "highLabel": "Excellent",
                        },
                    }
                },
            },
            {
                "itemId": "item_4",
                "title": "Teamwork Skills",
                "questionGroupItem": {
                    "grid": {
                        "columns": {
                            "options": [
                                {"value": "Never"},
                                {"value": "Sometimes"},
                                {"value": "Often"},
                            ]
                        }
                    },
                    "questions": [
                        {
                            "questionId": "q_grid_1",
                            "rowQuestion": {"title": "Communicates clearly"},
                        },
                        {
                            "questionId": "q_grid_2",
                            "rowQuestion": {"title": "Resolves conflict"},
                        },
                    ],
                },
            },
        ],
    }


def test_clean_text_and_normalize_export_tag():
    assert clean_text("  Hello<br>World &amp; More  ") == "Hello World & More"
    assert normalize_export_tag("Final Semester Survey!") == "final_semester_survey"



def test_extract_question_rows(sample_form_json):
    rows = extract_question_rows(sample_form_json)

    assert len(rows) == 5
    assert all(set(QUESTION_SCHEMA).issubset(row.keys()) for row in rows)

    by_id = {row["question_id"]: row for row in rows}

    assert by_id["q_text"]["question_type"] == "text"
    assert by_id["q_checkbox"]["question_type"] == "checkbox"
    assert by_id["q_checkbox"]["is_multi_select"] is True
    assert by_id["q_scale"]["question_type"] == "scale"
    assert by_id["q_grid_1"]["question_type"] == "grid_row"
    assert by_id["q_grid_1"]["export_tag"] == "teamwork_skills_communicates_clearly"



def test_extract_choice_rows(sample_form_json):
    rows = extract_choice_rows(sample_form_json)

    assert all(set(CHOICE_SCHEMA).issubset(row.keys()) for row in rows)

    checkbox_rows = [row for row in rows if row["question_id"] == "q_checkbox"]
    scale_rows = [row for row in rows if row["question_id"] == "q_scale"]
    grid_rows = [row for row in rows if row["question_id"] in {"q_grid_1", "q_grid_2"}]
    text_rows = [row for row in rows if row["question_id"] == "q_text"]

    assert len(checkbox_rows) == 3
    assert [row["choice_text"] for row in checkbox_rows] == ["Python", "SQL", "Excel"]

    assert len(scale_rows) == 5
    assert scale_rows[0]["choice_text"] == "1 - Poor"
    assert scale_rows[-1]["choice_text"] == "5 - Excellent"

    assert len(grid_rows) == 6
    assert text_rows == []



def test_export_metadata_writes_expected_files(sample_form_json, tmp_path):
    run_time = datetime(2026, 11, 9, 10, 37, 0)
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "processed"

    question_file, choice_file = export_metadata(
        sample_form_json,
        raw_out_dir=raw_dir,
        clean_out_dir=clean_dir,
        run_time=run_time,
    )

    question_path = Path(question_file)
    choice_path = Path(choice_file)
    raw_month_dir = raw_dir / "2026-11"
    raw_files = list(raw_month_dir.glob("*_raw_*.json"))

    assert question_path.exists()
    assert choice_path.exists()
    assert len(raw_files) == 1

    with open(question_path, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        assert reader.fieldnames == QUESTION_SCHEMA
        question_rows = list(reader)
        assert len(question_rows) == 5

    with open(choice_path, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        assert reader.fieldnames == CHOICE_SCHEMA
        choice_rows = list(reader)
        assert len(choice_rows) == 14

    with open(raw_files[0], encoding="utf-8") as file:
        saved_raw = json.load(file)
        assert saved_raw["formId"] == "form_123"


@pytest.mark.integration
def test_export_tags_align_with_real_sheet_headers():
    pytest.skip(
        "Manual integration test: fetch a real form JSON and real sheet headers, then compare normalized headers to metadata export_tag values."
    )
