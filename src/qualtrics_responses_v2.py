from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import pandas as pd

from config_v2 import (
    LOG_ROOT,
    PROCESSED_ROOT,
    QUALTRICS_SYSTEM_COLUMN_MAP,
    RESPONSE_SYSTEM_COLUMNS,
    SOURCE_QUALTRICS,
    build_output_path,
    canonical_choice_tag,
    normalize_tag,
    parse_bool,
)
from schema_v2 import HEADER_MAP_SCHEMA


def standardize_column_name(name: str) -> str:
    tag = normalize_tag(name) or "unnamed"
    return QUALTRICS_SYSTEM_COLUMN_MAP.get(name, QUALTRICS_SYSTEM_COLUMN_MAP.get(tag, tag))


def standardize_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[str]]:
    original_headers = list(df.columns)
    normalized_headers = [standardize_column_name(column) for column in original_headers]
    out = df.copy()
    out.columns = normalized_headers
    return out, original_headers, normalized_headers


def drop_header_row(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        raise ValueError("Qualtrics response file contains no rows.")
    expected_labels = {"response_id", "status", "finished", "recorded_date"}
    first_row = df.iloc[0]
    matches = 0
    for label in expected_labels:
        if label not in df.columns:
            continue
        value = normalize_tag(first_row[label])
        if value == label:
            matches += 1
    if matches < 2:
        raise ValueError("The first row does not look like the Qualtrics descriptive header row.")
    return df.iloc[[0]].copy(), df.iloc[1:].reset_index(drop=True)


def coerce_system_types(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "recorded_date" in out.columns:
        out["recorded_date"] = pd.to_datetime(out["recorded_date"], errors="coerce", format="mixed")
    if "finished" in out.columns:
        out["finished"] = out["finished"].map(parse_bool)
    if "duration_in_seconds" in out.columns:
        out["duration_in_seconds"] = pd.to_numeric(out["duration_in_seconds"], errors="coerce").astype("Int64")
    return out


def filter_response_rows(
    df: pd.DataFrame,
    drop_incomplete_responses: bool = True,
    drop_test_responses: bool = True,
) -> pd.DataFrame:
    out = df.copy()
    if drop_incomplete_responses and "finished" in out.columns:
        finished = out["finished"].map(parse_bool)
        out = out.loc[finished.fillna(False)].copy()
    if drop_test_responses and "distribution_channel" in out.columns:
        test_mask = out["distribution_channel"].astype(str).str.contains("preview|test", case=False, na=False)
        out = out.loc[~test_mask].copy()
    return out.reset_index(drop=True)


def build_choice_lookup(choice_rows: list[dict[str, Any]]) -> dict[str, tuple[str, str]]:
    lookup: dict[str, tuple[str, str]] = {}
    for row in choice_rows:
        parent_source = row.get("source_export_tag")
        choice_id = row.get("choice_id")
        parent_canonical = row.get("canonical_export_tag")
        choice_text = row.get("choice_text")
        if parent_source and choice_id and parent_canonical and choice_text:
            lookup[f"{parent_source}_{choice_id}"] = (
                canonical_choice_tag(str(parent_canonical), choice_text),
                str(choice_text),
            )
    return lookup


def build_question_lookup(question_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for row in question_rows:
        aliases = {
            row.get("source_export_tag"),
            row.get("export_tag"),
            normalize_tag(row.get("source_export_tag")),
            normalize_tag(row.get("export_tag")),
        }
        for alias in aliases:
            if alias:
                lookup[str(alias)] = row
    return lookup


def build_header_map(
    original_headers: list[str],
    normalized_headers: list[str],
    descriptive_header_row: pd.DataFrame,
    survey_id: str,
    survey_family_key: str,
    question_lookup: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    descriptive_values = descriptive_header_row.iloc[0].to_dict() if not descriptive_header_row.empty else {}
    records: list[dict[str, Any]] = []
    for original, normalized in zip(original_headers, normalized_headers):
        question_row = question_lookup.get(normalized)
        friendly_original = descriptive_values.get(normalized) or original
        records.append(
            {
                "survey_id": survey_id,
                "survey_family_key": survey_family_key,
                "source_system": SOURCE_QUALTRICS,
                "source_survey_id": survey_id,
                "original_header": friendly_original,
                "normalized_header": normalized,
                "canonical_export_tag": question_row.get("canonical_export_tag") if question_row else None,
                "source_export_tag": question_row.get("source_export_tag") if question_row else None,
                "source_question_id": question_row.get("source_question_id") if question_row else None,
                "question_id": question_row.get("question_id") if question_row else None,
                "is_system_column": normalized in RESPONSE_SYSTEM_COLUMNS,
                "match_status": "matched" if question_row or normalized in RESPONSE_SYSTEM_COLUMNS else "unmatched",
            }
        )
    return pd.DataFrame(records, columns=HEADER_MAP_SCHEMA)


def transform_question_columns(
    df: pd.DataFrame,
    question_rows: list[dict[str, Any]],
    choice_rows: list[dict[str, Any]],
    keep_unknown_columns: bool = False,
) -> pd.DataFrame:
    question_lookup = build_question_lookup(question_rows)
    choice_lookup = build_choice_lookup(choice_rows)
    output = pd.DataFrame(index=df.index)

    for column in df.columns:
        if column in RESPONSE_SYSTEM_COLUMNS:
            output[column] = df[column]
            continue

        if column in choice_lookup:
            canonical_tag, choice_text = choice_lookup[column]
            selected = df[column].astype(str).str.strip()
            output[canonical_tag] = selected.where(selected != "", other=None)
            output.loc[output[canonical_tag].notna(), canonical_tag] = choice_text
            continue

        question_row = question_lookup.get(column)
        if question_row:
            output[question_row["canonical_export_tag"]] = df[column]
            continue

        if keep_unknown_columns:
            output[column] = df[column]

    return output


def add_system_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "recorded_date" not in out.columns:
        out["recorded_date"] = pd.NaT
    if "finished" not in out.columns:
        out["finished"] = True
    if "duration_in_seconds" not in out.columns:
        out["duration_in_seconds"] = pd.NA
    if "distribution_channel" not in out.columns:
        out["distribution_channel"] = SOURCE_QUALTRICS
    if "response_id" not in out.columns:
        raise ValueError("Qualtrics cleaned responses are missing response_id.")
    return out


def order_columns(df: pd.DataFrame) -> pd.DataFrame:
    system_columns = [column for column in RESPONSE_SYSTEM_COLUMNS if column in df.columns]
    other_columns = [column for column in df.columns if column not in system_columns]
    return df[system_columns + other_columns].copy()


def clean_response_data(
    raw_df: pd.DataFrame,
    question_rows: list[dict[str, Any]],
    choice_rows: list[dict[str, Any]],
    survey_id: str,
    survey_family_key: str,
    drop_incomplete_responses: bool = True,
    drop_test_responses: bool = True,
    keep_unknown_columns: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    standardized_df, original_headers, normalized_headers = standardize_columns(raw_df)
    descriptive_header, response_df = drop_header_row(standardized_df)
    response_df = filter_response_rows(
        response_df,
        drop_incomplete_responses=drop_incomplete_responses,
        drop_test_responses=drop_test_responses,
    )

    question_lookup = build_question_lookup(question_rows)
    header_map = build_header_map(
        original_headers=original_headers,
        normalized_headers=normalized_headers,
        descriptive_header_row=descriptive_header,
        survey_id=survey_id,
        survey_family_key=survey_family_key,
        question_lookup=question_lookup,
    )
    clean_df = transform_question_columns(
        response_df,
        question_rows=question_rows,
        choice_rows=choice_rows,
        keep_unknown_columns=keep_unknown_columns,
    )
    clean_df = add_system_columns(clean_df)
    clean_df = coerce_system_types(clean_df)
    clean_df = order_columns(clean_df)
    return header_map, clean_df


def export_frame(
    df: pd.DataFrame,
    survey_id: str,
    artifact_name: str,
    output_root: str | None,
    run_time: datetime | None = None,
) -> str:
    root = output_root or PROCESSED_ROOT
    artifact_type = "headers" if artifact_name == "header_map" else "responses"
    path = build_output_path(root, SOURCE_QUALTRICS, artifact_type, survey_id, artifact_name, "csv", run_time)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    return str(path)


def log_data_quality(
    df: pd.DataFrame,
    survey_id: str,
    survey_family_key: str,
    run_time: datetime | None = None,
) -> str:
    path = build_output_path(LOG_ROOT, SOURCE_QUALTRICS, "quality", survey_id, "quality_log", "json", run_time)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source_system": SOURCE_QUALTRICS,
        "survey_id": survey_id,
        "survey_family_key": survey_family_key,
        "generated_at": (run_time or datetime.now()).isoformat(),
        "operation": "quality_check",
        "total_rows": int(len(df)),
        "total_columns": int(len(df.columns)),
        "columns": list(df.columns),
        "question_columns": [column for column in df.columns if column not in RESPONSE_SYSTEM_COLUMNS],
        "duplicate_response_ids": int(df["response_id"].duplicated().sum()) if "response_id" in df.columns else None,
        "missing_response_ids": int(df["response_id"].isna().sum()) if "response_id" in df.columns else None,
        "missing_values_by_column": df.isna().sum().to_dict(),
    }
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return str(path)
