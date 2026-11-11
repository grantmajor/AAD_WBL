from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import pandas as pd

from config_v2 import (
    GOOGLE_SYSTEM_COLUMN_MAP,
    LOG_ROOT,
    PROCESSED_ROOT,
    RESPONSE_SYSTEM_COLUMNS,
    SOURCE_GOOGLE_FORMS,
    build_output_path,
    canonical_choice_tag,
    normalize_tag,
    parse_bool,
)
from schema_v2 import HEADER_MAP_SCHEMA


def pad_row(row: list[Any], width: int) -> list[Any]:
    values = list(row)
    if len(values) < width:
        values.extend([None] * (width - len(values)))
    return values[:width]


def sheet_values_to_frame(values: list[list[Any]]) -> tuple[pd.DataFrame, list[str]]:
    if not values:
        raise ValueError("Google Sheets range returned no rows.")
    raw_headers = [str(value).strip() if value is not None else "" for value in values[0]]
    if not any(raw_headers):
        raise ValueError("Google Sheets header row is empty.")
    width = len(raw_headers)
    data_rows = [pad_row(row, width) for row in values[1:]]
    return pd.DataFrame(data_rows, columns=raw_headers), raw_headers


def standardize_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    normalized_headers: list[str] = []
    for column in df.columns:
        tag = normalize_tag(column) or "unnamed"
        normalized_headers.append(GOOGLE_SYSTEM_COLUMN_MAP.get(tag, tag))
    out = df.copy()
    out.columns = normalized_headers
    return out, normalized_headers


def split_multi_select(value: Any) -> list[str]:
    if value is None or pd.isna(value):
        return []
    text = str(value).strip()
    if not text:
        return []
    normalized = text.replace("\r", "\n")
    parts = [piece.strip() for piece in normalized.replace(",", "\n").split("\n")]
    return [piece for piece in parts if piece]


def build_question_maps(
    question_rows: list[dict[str, Any]],
    choice_rows: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    question_lookup: dict[str, dict[str, Any]] = {}
    for row in question_rows:
        aliases = {
            normalize_tag(row.get("question_text")),
            row.get("canonical_export_tag"),
            row.get("source_export_tag"),
            row.get("export_tag"),
            normalize_tag(row.get("export_tag")),
            normalize_tag(row.get("source_export_tag")),
        }
        for alias in aliases:
            if alias:
                question_lookup.setdefault(str(alias), row)

    choice_lookup: dict[str, dict[str, Any]] = {}
    for row in choice_rows:
        parent = row.get("canonical_export_tag")
        choice_text = row.get("choice_text")
        if parent and choice_text:
            choice_lookup[canonical_choice_tag(str(parent), choice_text)] = row
    return question_lookup, choice_lookup


def build_header_map(
    original_headers: list[str],
    normalized_headers: list[str],
    survey_id: str,
    survey_family_key: str,
    question_lookup: dict[str, dict[str, Any]],
) -> pd.DataFrame:
    records: list[dict[str, Any]] = []
    for original, normalized in zip(original_headers, normalized_headers):
        question_row = question_lookup.get(normalized)
        records.append(
            {
                "survey_id": survey_id,
                "survey_family_key": survey_family_key,
                "source_system": SOURCE_GOOGLE_FORMS,
                "source_survey_id": survey_id,
                "original_header": original,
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


def add_system_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "recorded_date" not in out.columns:
        out["recorded_date"] = pd.NaT
    if "finished" not in out.columns:
        out["finished"] = True
    if "duration_in_seconds" not in out.columns:
        out["duration_in_seconds"] = pd.NA
    if "distribution_channel" not in out.columns:
        out["distribution_channel"] = SOURCE_GOOGLE_FORMS
    if "response_id" not in out.columns:
        derived = []
        for index, value in enumerate(out.get("recorded_date", pd.Series([None] * len(out))), start=2):
            stamp = normalize_tag(value) if value is not None else None
            derived.append(stamp or f"gf_row_{index}")
        out.insert(0, "response_id", derived)
    return out


def coerce_system_types(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "recorded_date" in out.columns:
        out["recorded_date"] = pd.to_datetime(out["recorded_date"], errors="coerce", format="mixed")
    if "finished" in out.columns:
        parsed = out["finished"].map(parse_bool)
        out["finished"] = parsed.fillna(True)
    if "duration_in_seconds" in out.columns:
        out["duration_in_seconds"] = pd.to_numeric(out["duration_in_seconds"], errors="coerce").astype("Int64")
    return out


def drop_empty_rows(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()
    keep_mask = ~df.apply(
        lambda row: all(value is None or str(value).strip() == "" for value in row.tolist()),
        axis=1,
    )
    return df.loc[keep_mask].reset_index(drop=True)


def transform_question_columns(
    df: pd.DataFrame,
    question_rows: list[dict[str, Any]],
    choice_rows: list[dict[str, Any]],
    keep_unknown_columns: bool = False,
) -> pd.DataFrame:
    question_lookup, choice_lookup = build_question_maps(question_rows, choice_rows)
    records: list[dict[str, Any]] = []

    for _, row in df.iterrows():
        output: dict[str, Any] = {}
        for column, value in row.items():
            if column in RESPONSE_SYSTEM_COLUMNS:
                output[column] = value
                continue

            question_row = question_lookup.get(column)
            if not question_row:
                if keep_unknown_columns:
                    output[column] = value
                continue

            canonical_tag = question_row["canonical_export_tag"]
            if question_row.get("is_multi_select"):
                selected_values = set(split_multi_select(value))
                if not selected_values:
                    continue
                for choice_tag, choice_row in choice_lookup.items():
                    if choice_row.get("question_id") != question_row["question_id"]:
                        continue
                    choice_text = choice_row.get("choice_text")
                    output[choice_tag] = choice_text if choice_text in selected_values else None
            else:
                output[canonical_tag] = value
        records.append(output)

    return pd.DataFrame(records)


def order_columns(df: pd.DataFrame) -> pd.DataFrame:
    system_columns = [column for column in RESPONSE_SYSTEM_COLUMNS if column in df.columns]
    other_columns = [column for column in df.columns if column not in system_columns]
    return df[system_columns + other_columns].copy()


def clean_response_data(
    values: list[list[Any]],
    question_rows: list[dict[str, Any]],
    choice_rows: list[dict[str, Any]],
    survey_id: str,
    survey_family_key: str,
    keep_unknown_columns: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw_df, original_headers = sheet_values_to_frame(values)
    standardized_df, normalized_headers = standardize_columns(raw_df)
    standardized_df = drop_empty_rows(standardized_df)

    question_lookup, _ = build_question_maps(question_rows, choice_rows)
    header_map = build_header_map(
        original_headers,
        normalized_headers,
        survey_id=survey_id,
        survey_family_key=survey_family_key,
        question_lookup=question_lookup,
    )
    clean_df = transform_question_columns(
        standardized_df,
        question_rows=question_rows,
        choice_rows=choice_rows,
        keep_unknown_columns=keep_unknown_columns,
    )
    clean_df = add_system_columns(clean_df)
    clean_df = coerce_system_types(clean_df)
    clean_df = order_columns(clean_df)

    non_system = [column for column in clean_df.columns if column not in RESPONSE_SYSTEM_COLUMNS]
    if not non_system and not keep_unknown_columns:
        raise ValueError("No Google Forms response columns matched the standardized metadata contract.")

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
    path = build_output_path(root, SOURCE_GOOGLE_FORMS, artifact_type, survey_id, artifact_name, "csv", run_time)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    return str(path)


def log_data_quality(
    df: pd.DataFrame,
    survey_id: str,
    survey_family_key: str,
    run_time: datetime | None = None,
) -> str:
    path = build_output_path(LOG_ROOT, SOURCE_GOOGLE_FORMS, "quality", survey_id, "quality_log", "json", run_time)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source_system": SOURCE_GOOGLE_FORMS,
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
