from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Any

from config_v2 import TAG_REGISTRY_PATH, normalize_tag, survey_family_key

REGISTRY_COLUMNS = [
    "survey_family_key",
    "source_system",
    "source_survey_id",
    "source_question_id",
    "source_export_tag",
    "canonical_export_tag",
    "question_text",
    "question_type",
    "created_at",
    "updated_at",
]


def ensure_registry(path: str | Path = TAG_REGISTRY_PATH) -> Path:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    if not file_path.exists():
        with open(file_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=REGISTRY_COLUMNS)
            writer.writeheader()
    return file_path


def load_registry(path: str | Path = TAG_REGISTRY_PATH) -> list[dict[str, str]]:
    file_path = ensure_registry(path)
    with open(file_path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def save_registry(rows: list[dict[str, Any]], path: str | Path = TAG_REGISTRY_PATH) -> Path:
    file_path = ensure_registry(path)
    with open(file_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REGISTRY_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in REGISTRY_COLUMNS})
    return file_path


def deduplicate_registry(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        key = (
            str(row.get("source_system") or "").strip(),
            str(row.get("source_survey_id") or "").strip(),
            str(row.get("source_question_id") or "").strip(),
        )
        deduped[key] = row
    return list(deduped.values())


def resolve_canonical_export_tag(
    *,
    registry_rows: list[dict[str, Any]],
    source_system: str,
    source_survey_id: str,
    source_question_id: str,
    source_export_tag: str | None,
    question_text: str | None,
    question_type: str | None,
    survey_name: str | None = None,
    suggested_tag: str | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    family_key = survey_family_key(source_survey_id, survey_name)
    candidate = (
        normalize_tag(suggested_tag)
        or normalize_tag(question_text)
        or normalize_tag(source_export_tag)
        or normalize_tag(source_question_id)
        or "unknown_question"
    )
    now = datetime.now().isoformat()

    for row in registry_rows:
        if (
            row.get("source_system") == source_system
            and row.get("source_survey_id") == source_survey_id
            and row.get("source_question_id") == source_question_id
            and row.get("canonical_export_tag")
        ):
            if not row.get("updated_at"):
                row["updated_at"] = now
            return str(row["canonical_export_tag"]), registry_rows

    updated_rows = list(registry_rows)
    updated_rows.append(
        {
            "survey_family_key": family_key,
            "source_system": source_system,
            "source_survey_id": source_survey_id,
            "source_question_id": source_question_id,
            "source_export_tag": source_export_tag or "",
            "canonical_export_tag": candidate,
            "question_text": question_text or "",
            "question_type": question_type or "",
            "created_at": now,
            "updated_at": now,
        }
    )
    updated_rows = deduplicate_registry(updated_rows)
    return candidate, updated_rows
