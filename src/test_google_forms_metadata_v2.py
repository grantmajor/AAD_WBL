from datetime import datetime
from pathlib import Path

from google_forms_metadata_v2 import extract_choice_rows, extract_question_rows, export_metadata


def sample_form_json() -> dict:
    return {
        "formId": "form_123",
        "info": {"title": "AAD Survey Manager Test Form"},
        "items": [
            {
                "itemId": "item_1",
                "title": "Student Name",
                "questionItem": {"question": {"questionId": "q_text", "textQuestion": {"paragraph": False}}},
            },
            {
                "itemId": "item_2",
                "title": "Which tools did you use?",
                "questionItem": {
                    "question": {
                        "questionId": "q_checkbox",
                        "choiceQuestion": {
                            "type": "CHECKBOX",
                            "options": [{"value": "Python"}, {"value": "SQL"}, {"value": "Excel"}],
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
                        "scaleQuestion": {"low": 1, "high": 5, "lowLabel": "Poor", "highLabel": "Excellent"},
                    }
                },
            },
        ],
    }


def test_extract_question_rows(tmp_path):
    form_json = sample_form_json()
    registry_path = tmp_path / "registry.csv"
    rows = extract_question_rows(form_json, registry_path=registry_path)
    assert len(rows) == 3
    by_id = {row["question_id"]: row for row in rows}
    assert by_id["q_text"]["source_export_tag"] == "gf_q_text"
    assert by_id["q_checkbox"]["canonical_export_tag"] == "which_tools_did_you_use"


def test_extract_choice_rows(tmp_path):
    form_json = sample_form_json()
    registry_path = tmp_path / "registry.csv"
    question_rows = extract_question_rows(form_json, registry_path=registry_path)
    choice_rows = extract_choice_rows(form_json, question_rows=question_rows, registry_path=registry_path)
    checkbox_rows = [row for row in choice_rows if row["question_id"] == "q_checkbox"]
    assert len(checkbox_rows) == 3
    assert [row["choice_text"] for row in checkbox_rows] == ["Python", "SQL", "Excel"]


def test_export_metadata(tmp_path):
    form_json = sample_form_json()
    registry_path = tmp_path / "registry.csv"
    question_file, choice_file, raw_file = export_metadata(form_json, registry_path=registry_path, run_time=datetime(2026, 11, 9, 10, 0, 0))
    assert Path(question_file).exists()
    assert Path(choice_file).exists()
    assert Path(raw_file).exists()
