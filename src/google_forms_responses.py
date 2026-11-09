from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from google_forms_metadata import monthly_directory, normalize_export_tag

REQUIRED_SYSTEM_COLS = [
    "response_id",
    "recorded_date",
    "finished",
    "duration_in_seconds",
    "distribution_channel",
]

SYSTEM_COLUMN_MAP = {
    "timestamp": "recorded_date",
}

TRUE_VALUES = {"true", "1", "yes", "y"}
FALSE_VALUES = {"false", "0", "no", "n"}


def pad_row(row: list[Any], width: int) -> list[Any]:
    """Pad or trim a sheet row so it matches the header width."""
    values = list(row)
    if len(values) < width:
        values.extend([None] * (width - len(values)))
    return values[:width]


def make_unique_columns(columns: list[str]) -> list[str]:
    """Ensure normalized column names are unique for pandas use."""
    counts: dict[str, int] = {}
    unique: list[str] = []

    for column in columns:
        base = column or "unnamed"
        next_count = counts.get(base, 0) + 1
        counts[base] = next_count
        unique.append(base if next_count == 1 else f"{base}__{next_count}")

    return unique


def sheet_values_to_frame(values: list[list[Any]]) -> tuple[pd.DataFrame, list[str]]:
    """Convert raw Sheets API values into a dataframe using the first row as headers."""
    if not values:
        raise ValueError("Google Sheets range returned no rows.")

    raw_headers = [str(value).strip() if value is not None else "" for value in values[0]]
    if not any(raw_headers):
        raise ValueError("Google Sheets header row is empty.")

    width = len(raw_headers)
    data_rows = [pad_row(row, width) for row in values[1:]]
    frame = pd.DataFrame(data_rows, columns=raw_headers)
    return frame, raw_headers


def standardize_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Normalize sheet headers and apply system-column aliases."""
    normalized = []
    for column in df.columns:
        tag = normalize_export_tag(column) or "unnamed"
        normalized.append(SYSTEM_COLUMN_MAP.get(tag, tag))

    unique_columns = make_unique_columns(normalized)
    out = df.copy()
    out.columns = unique_columns
    return out, unique_columns


def build_header_map(
    original_headers: list[str],
    normalized_headers: list[str],
    question_rows: list[dict[str, Any]],
) -> pd.DataFrame:
    """Create a useful header crosswalk for debugging metadata/response alignment."""
    export_tags = {
        row.get("export_tag")
        for row in question_rows
        if row.get("export_tag")
    }

    records: list[dict[str, Any]] = []
    for original, normalized in zip(original_headers, normalized_headers):
        records.append(
            {
                "original_header": original,
                "normalized_header": normalized,
                "matched_export_tag": normalized if normalized in export_tags else None,
                "is_system_column": normalized in REQUIRED_SYSTEM_COLS,
            }
        )
    return pd.DataFrame(records)


def drop_empty_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Drop rows where every value is blank/null."""
    if df.empty:
        return df.copy()

    working = df.copy()
    blank_mask = working.apply(
        lambda row: all(
            value is None or str(value).strip() == ""
            for value in row.tolist()
        ),
        axis=1,
    )
    return working.loc[~blank_mask].reset_index(drop=True)


def normalize_question_lookup(question_rows: list[dict[str, Any]]) -> dict[str, str]:
    """Map normalized question text to export tags for fallback matching."""
    lookup: dict[str, str] = {}
    for row in question_rows:
        question_text = row.get("question_text")
        export_tag = row.get("export_tag")
        normalized_text = normalize_export_tag(question_text)
        if normalized_text and export_tag and normalized_text not in lookup:
            lookup[normalized_text] = export_tag
    return lookup


def align_question_columns(
    df: pd.DataFrame,
    question_rows: list[dict[str, Any]],
) -> pd.DataFrame:
    """Rename columns to canonical export tags when a question-text fallback matches."""
    export_tags = {
        row.get("export_tag")
        for row in question_rows
        if row.get("export_tag")
    }
    text_lookup = normalize_question_lookup(question_rows)

    rename_map: dict[str, str] = {}
    for column in df.columns:
        if column in REQUIRED_SYSTEM_COLS:
            continue
        if column in export_tags:
            continue
        base = column.split("__", 1)[0]
        if base in export_tags:
            rename_map[column] = base
            continue
        if base in text_lookup:
            rename_map[column] = text_lookup[base]

    if not rename_map:
        return df.copy()

    aligned = df.rename(columns=rename_map)
    aligned.columns = make_unique_columns(list(aligned.columns))
    return aligned


def retain_response_columns(
    df: pd.DataFrame,
    question_rows: list[dict[str, Any]],
    keep_unknown_columns: bool = False,
) -> pd.DataFrame:
    """Keep required system columns plus metadata-matched question columns."""
    export_tags = {
        row.get("export_tag")
        for row in question_rows
        if row.get("export_tag")
    }

    keep_cols: list[str] = []
    for column in df.columns:
        if column in REQUIRED_SYSTEM_COLS:
            keep_cols.append(column)
            continue

        base = column.split("__", 1)[0]
        if base in export_tags or keep_unknown_columns:
            keep_cols.append(column)

    if not keep_unknown_columns and not any(col not in REQUIRED_SYSTEM_COLS for col in keep_cols):
        raise ValueError(
            "No response columns matched the Google Forms metadata export tags. "
            "Check header normalization against question export_tag values."
        )

    return df[keep_cols].copy()


def coerce_datetimes(df: pd.DataFrame, date_cols: list[str] | None = None) -> pd.DataFrame:
    """Convert requested columns to pandas datetimes."""
    out = df.copy()
    for column in date_cols or ["recorded_date"]:
        if column in out.columns:
            out[column] = pd.to_datetime(out[column], format="mixed", errors="coerce")
    return out


def coerce_bools(df: pd.DataFrame, bool_cols: list[str] | None = None) -> pd.DataFrame:
    """Convert common yes/no strings into boolean values."""
    out = df.copy()
    for column in bool_cols or ["finished"]:
        if column not in out.columns:
            continue
        normalized = out[column].astype(str).str.strip().str.lower()
        out[column] = normalized.map(
            lambda value: True if value in TRUE_VALUES else False if value in FALSE_VALUES else pd.NA
        )
    return out


def build_response_id(row: pd.Series, row_number: int) -> str:
    """Generate a stable synthetic response ID from row order and content."""
    payload = {
        "row_number": row_number,
        "recorded_date": row.get("recorded_date"),
        "values": {
            key: (None if pd.isna(value) else str(value))
            for key, value in row.items()
            if key != "response_id"
        },
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    return f"gf_{digest}"


def add_system_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure required downstream system columns exist for the loader."""
    out = df.copy()

    if "recorded_date" not in out.columns:
        out["recorded_date"] = pd.NaT

    if "finished" not in out.columns:
        out["finished"] = True

    if "duration_in_seconds" not in out.columns:
        out["duration_in_seconds"] = pd.NA

    if "distribution_channel" not in out.columns:
        out["distribution_channel"] = "google_forms"

    if "response_id" not in out.columns:
        out.insert(
            0,
            "response_id",
            [build_response_id(row, index + 2) for index, (_, row) in enumerate(out.iterrows())],
        )

    return out


def order_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Put required system columns first and preserve question-column order after them."""
    system_cols = [column for column in REQUIRED_SYSTEM_COLS if column in df.columns]
    other_cols = [column for column in df.columns if column not in system_cols]
    return df[system_cols + other_cols].copy()


def clean_response_data(
    values: list[list[Any]],
    question_rows: list[dict[str, Any]],
    keep_unknown_columns: bool = False,
    date_cols: list[str] | None = None,
    bool_cols: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Normalize Google Sheets response rows into loader-ready response data."""
    raw_df, original_headers = sheet_values_to_frame(values)
    normalized_df, normalized_headers = standardize_columns(raw_df)
    header_map = build_header_map(original_headers, normalized_headers, question_rows)

    clean_df = drop_empty_rows(normalized_df)
    clean_df = align_question_columns(clean_df, question_rows)
    clean_df = add_system_columns(clean_df)
    clean_df = coerce_datetimes(clean_df, date_cols)
    clean_df = coerce_bools(clean_df, bool_cols)
    clean_df = retain_response_columns(clean_df, question_rows, keep_unknown_columns)
    clean_df = order_columns(clean_df)

    return header_map, clean_df


def export_responses(
    df: pd.DataFrame,
    survey_id: str,
    output_dir: str | Path,
    file_name: str,
    run_time: datetime | None = None,
) -> str:
    """Write a response-related dataframe to disk."""
    out_dir = monthly_directory(output_dir, run_time)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filepath = out_dir / f"{survey_id}_{file_name}_{timestamp}.csv"
    df.to_csv(filepath, index=False)
    return str(filepath)


def log_data_quality(
    df: pd.DataFrame,
    survey_id: str,
    output_dir: str | Path,
    log_name: str = "data_quality",
    run_time: datetime | None = None,
) -> str:
    """Write a compact JSON quality report for Google Forms response data."""
    out_dir = monthly_directory(output_dir, run_time)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filepath = out_dir / f"{survey_id}_{log_name}_{timestamp}.json"

    question_cols = [column for column in df.columns if column not in REQUIRED_SYSTEM_COLS]
    log_entry = {
        "timestamp": datetime.now().isoformat(),
        "survey": survey_id,
        "operation": "quality check",
        "total_rows": len(df),
        "columns": list(df.columns),
        "missing_values_by_column": df.isna().sum().to_dict(),
        "duplicate_response_ids": int(df["response_id"].duplicated().sum()) if "response_id" in df.columns else None,
        "missing_response_ids": int(df["response_id"].isna().sum()) if "response_id" in df.columns else None,
        "question_column_count": len(question_cols),
        "question_columns": question_cols,
    }

    with open(filepath, "w", encoding="utf-8") as file:
        json.dump(log_entry, file, indent=4, default=str)

    return str(filepath)
