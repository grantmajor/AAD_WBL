from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from google_forms_responses import (
    REQUIRED_SYSTEM_COLS,
    build_response_id,
    clean_response_data,
    export_responses,
    log_data_quality,
    make_unique_columns,
    sheet_values_to_frame,
    standardize_columns,
)


@pytest.fixture
def sample_question_rows() -> list[dict]:
    return [
        {
            "survey_id": "form_123",
            "question_id": "q_tools",
            "question_text": "Which tools did you use?",
            "export_tag": "which_tools_did_you_use",
            "question_type": "checkbox",
            "question_order": 1,
            "is_displayable": True,
            "is_multi_select": True,
            "analysis_category": None,
            "analysis_name": None,
        },
        {
            "survey_id": "form_123",
            "question_id": "q_rating",
            "question_text": "Rate the internship experience",
            "export_tag": "rate_the_internship_experience",
            "question_type": "scale",
            "question_order": 2,
            "is_displayable": True,
            "is_multi_select": False,
            "analysis_category": None,
            "analysis_name": None,
        },
    ]


@pytest.fixture
def sample_sheet_values() -> list[list[str]]:
    return [
        [
            "Timestamp",
            "Which tools did you use?",
            "Rate the internship experience",
        ],
        [
            "11/08/2026 10:30:00",
            "Python, SQL",
            "5",
        ],
        [
            "11/08/2026 11:00:00",
            "Excel",
            "4",
        ],
        ["", "", ""],
    ]



def test_sheet_values_to_frame_pads_rows_and_preserves_headers():
    values = [
        ["Timestamp", "Question A", "Question B"],
        ["11/08/2026 10:30:00", "Yes"],
    ]

    frame, headers = sheet_values_to_frame(values)

    assert headers == ["Timestamp", "Question A", "Question B"]
    assert list(frame.columns) == headers
    assert frame.iloc[0, 2] is None



def test_standardize_columns_maps_timestamp_and_makes_duplicates_unique():
    df = pd.DataFrame(columns=["Timestamp", "Question One", "Question One"])

    standardized, columns = standardize_columns(df)

    assert list(standardized.columns) == columns
    assert columns[0] == "recorded_date"
    assert columns[1] == "question_one"
    assert columns[2] == "question_one__2"



def test_make_unique_columns_appends_suffixes():
    assert make_unique_columns(["a", "a", "b", "a"]) == ["a", "a__2", "b", "a__3"]



def test_build_response_id_is_stable_for_same_row_contents():
    row = pd.Series(
        {
            "recorded_date": "2026-11-08 10:30:00",
            "which_tools_did_you_use": "Python, SQL",
            "rate_the_internship_experience": "5",
        }
    )

    first = build_response_id(row, 2)
    second = build_response_id(row, 2)

    assert first == second
    assert first.startswith("gf_")



def test_clean_response_data_end_to_end(sample_sheet_values, sample_question_rows):
    header_map, clean_df = clean_response_data(sample_sheet_values, sample_question_rows)

    assert list(header_map.columns) == [
        "original_header",
        "normalized_header",
        "matched_export_tag",
        "is_system_column",
    ]

    assert len(clean_df) == 2
    assert all(col in clean_df.columns for col in REQUIRED_SYSTEM_COLS)
    assert "which_tools_did_you_use" in clean_df.columns
    assert "rate_the_internship_experience" in clean_df.columns
    assert clean_df["distribution_channel"].eq("google_forms").all()
    assert clean_df["finished"].eq(True).all()
    assert pd.api.types.is_datetime64_any_dtype(clean_df["recorded_date"])
    assert clean_df["response_id"].str.startswith("gf_").all()



def test_clean_response_data_raises_when_no_headers_match_metadata():
    values = [
        ["Timestamp", "Completely Different Question"],
        ["11/08/2026 10:30:00", "Test"],
    ]
    question_rows = [
        {
            "survey_id": "form_123",
            "question_id": "q_1",
            "question_text": "Expected Question",
            "export_tag": "expected_question",
            "question_type": "text",
            "question_order": 1,
            "is_displayable": True,
            "is_multi_select": False,
            "analysis_category": None,
            "analysis_name": None,
        }
    ]

    with pytest.raises(ValueError, match="No response columns matched"):
        clean_response_data(values, question_rows)



def test_export_responses_and_log_data_quality_write_files(tmp_path, sample_sheet_values, sample_question_rows):
    _, clean_df = clean_response_data(sample_sheet_values, sample_question_rows)
    run_time = datetime(2026, 11, 9, 11, 5, 0)

    csv_path = export_responses(
        clean_df,
        survey_id="form_123",
        output_dir=tmp_path / "responses",
        file_name="cleaned_responses",
        run_time=run_time,
    )
    log_path = log_data_quality(
        clean_df,
        survey_id="form_123",
        output_dir=tmp_path / "quality",
        run_time=run_time,
    )

    csv_file = Path(csv_path)
    log_file = Path(log_path)

    assert csv_file.exists()
    assert log_file.exists()
    assert csv_file.parent.name == "2026-11"
    assert log_file.parent.name == "2026-11"

    written = pd.read_csv(csv_file)
    assert "response_id" in written.columns
    assert "which_tools_did_you_use" in written.columns

    payload = json.loads(log_file.read_text(encoding="utf-8"))
    assert payload["survey"] == "form_123"
    assert payload["total_rows"] == 2
    assert payload["question_column_count"] == 2
