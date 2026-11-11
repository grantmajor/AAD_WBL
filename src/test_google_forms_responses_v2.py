from google_forms_responses_v2 import clean_response_data


def sample_question_rows() -> list[dict]:
    return [
        {
            "survey_id": "form_123",
            "survey_family_key": "final_semester_survey",
            "source_system": "google_forms",
            "source_survey_id": "form_123",
            "question_id": "q_tools",
            "source_question_id": "q_tools",
            "export_tag": "gf_q_tools",
            "source_export_tag": "gf_q_tools",
            "canonical_export_tag": "which_tools_did_you_use",
            "parent_export_tag": None,
            "question_text": "Which tools did you use?",
            "question_type": "checkbox",
            "question_order": 1,
            "is_displayable": True,
            "is_multi_select": True,
            "analysis_category": None,
            "analysis_name": None,
        },
        {
            "survey_id": "form_123",
            "survey_family_key": "final_semester_survey",
            "source_system": "google_forms",
            "source_survey_id": "form_123",
            "question_id": "q_rating",
            "source_question_id": "q_rating",
            "export_tag": "gf_q_rating",
            "source_export_tag": "gf_q_rating",
            "canonical_export_tag": "rate_the_internship_experience",
            "parent_export_tag": None,
            "question_text": "Rate the internship experience",
            "question_type": "scale",
            "question_order": 2,
            "is_displayable": True,
            "is_multi_select": False,
            "analysis_category": None,
            "analysis_name": None,
        },
    ]


def sample_choice_rows() -> list[dict]:
    return [
        {
            "survey_id": "form_123",
            "survey_family_key": "final_semester_survey",
            "source_system": "google_forms",
            "source_survey_id": "form_123",
            "question_id": "q_tools",
            "source_question_id": "q_tools",
            "export_tag": "gf_q_tools",
            "source_export_tag": "gf_q_tools",
            "canonical_export_tag": "which_tools_did_you_use",
            "choice_id": "1",
            "choice_text": "Python",
            "text_entry": False,
            "choice_order": 1,
        },
        {
            "survey_id": "form_123",
            "survey_family_key": "final_semester_survey",
            "source_system": "google_forms",
            "source_survey_id": "form_123",
            "question_id": "q_tools",
            "source_question_id": "q_tools",
            "export_tag": "gf_q_tools",
            "source_export_tag": "gf_q_tools",
            "canonical_export_tag": "which_tools_did_you_use",
            "choice_id": "2",
            "choice_text": "SQL",
            "text_entry": False,
            "choice_order": 2,
        },
    ]


def test_clean_response_data():
    values = [
        ["Timestamp", "Which tools did you use?", "Rate the internship experience"],
        ["11/08/2026 10:30:00", "Python, SQL", "5"],
        ["11/08/2026 11:00:00", "SQL", "4"],
    ]
    header_map, clean_df = clean_response_data(
        values=values,
        question_rows=sample_question_rows(),
        choice_rows=sample_choice_rows(),
        survey_id="form_123",
        survey_family_key="final_semester_survey",
    )
    assert "which_tools_did_you_use__python" in clean_df.columns
    assert "which_tools_did_you_use__sql" in clean_df.columns
    assert "rate_the_internship_experience" in clean_df.columns
    assert clean_df["distribution_channel"].eq("google_forms").all()
    assert clean_df["which_tools_did_you_use__python"].iloc[0] == "Python"
    assert set(header_map["match_status"]) == {"matched"}
