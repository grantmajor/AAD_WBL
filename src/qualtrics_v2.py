from __future__ import annotations

import io
import time
import zipfile

import pandas as pd
import requests

from config_v2 import (
    QUALTRICS_BASE_URL,
    QUALTRICS_CLIENT_ID,
    QUALTRICS_CLIENT_SECRET,
    QUALTRICS_DATA_CENTER,
    QUALTRICS_EXPORT_MAX_POLLS,
    QUALTRICS_EXPORT_POLL_SECONDS,
    QUALTRICS_REQUEST_TIMEOUT,
    QUALTRICS_TOKEN_URL,
)


def _require_env(value: str | None, name: str) -> str:
    if not value:
        raise ValueError(f"Missing required Qualtrics setting: {name}")
    return value


def _resolved_endpoints() -> tuple[str, str]:
    token_url = _require_env(QUALTRICS_TOKEN_URL, "QUALTRICS_TOKEN_URL")
    base_url = _require_env(QUALTRICS_BASE_URL, "QUALTRICS_BASE_URL")
    data_center = _require_env(QUALTRICS_DATA_CENTER, "QUALTRICS_DATA_CENTER")
    token_url = token_url.replace("~", data_center)
    base_url = base_url.replace("~", data_center).rstrip("/") + "/"
    return token_url, base_url


def get_token() -> dict:
    token_url, _ = _resolved_endpoints()
    client_id = _require_env(QUALTRICS_CLIENT_ID, "QUALTRICS_CLIENT_ID")
    client_secret = _require_env(QUALTRICS_CLIENT_SECRET, "QUALTRICS_CLIENT_SECRET")

    response = requests.post(
        token_url,
        auth=(client_id, client_secret),
        data={"grant_type": "client_credentials", "scope": "read:surveys read:survey_responses"},
        timeout=QUALTRICS_REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def _auth_headers(token: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {token['access_token']}"}


def get_survey_definition(survey_id: str) -> dict:
    _, base_url = _resolved_endpoints()
    token = get_token()
    response = requests.get(
        f"{base_url}survey-definitions/{survey_id}",
        headers=_auth_headers(token),
        timeout=QUALTRICS_REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def start_export(survey_id: str, token: dict) -> str:
    _, base_url = _resolved_endpoints()
    response = requests.post(
        f"{base_url}surveys/{survey_id}/export-responses",
        headers={**_auth_headers(token), "Content-Type": "application/json"},
        json={"format": "csv", "useLabels": False},
        timeout=QUALTRICS_REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["result"]["progressId"]


def get_export_progress(survey_id: str, progress_id: str, token: dict) -> dict:
    _, base_url = _resolved_endpoints()
    response = requests.get(
        f"{base_url}surveys/{survey_id}/export-responses/{progress_id}",
        headers=_auth_headers(token),
        timeout=QUALTRICS_REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["result"]


def download_export_file(survey_id: str, file_id: str, token: dict) -> bytes:
    _, base_url = _resolved_endpoints()
    response = requests.get(
        f"{base_url}surveys/{survey_id}/export-responses/{file_id}/file",
        headers=_auth_headers(token),
        timeout=QUALTRICS_REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.content


def get_survey_responses(survey_id: str, run_time=None) -> pd.DataFrame:
    token = get_token()
    progress_id = start_export(survey_id, token)

    file_id = None
    for _ in range(QUALTRICS_EXPORT_MAX_POLLS):
        progress = get_export_progress(survey_id, progress_id, token)
        status = progress.get("status")
        if status == "complete":
            file_id = progress.get("fileId")
            break
        if status == "failed":
            raise RuntimeError(f"Qualtrics export failed for survey {survey_id}: {progress}")
        time.sleep(QUALTRICS_EXPORT_POLL_SECONDS)

    if not file_id:
        raise TimeoutError(f"Qualtrics export did not complete for survey {survey_id}")

    payload = download_export_file(survey_id, file_id, token)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not csv_names:
            raise ValueError("Qualtrics export zip contained no CSV file.")
        with archive.open(csv_names[0]) as handle:
            return pd.read_csv(handle, dtype=object, keep_default_na=False)
