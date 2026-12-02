from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

try:
    from sqlalchemy import URL
except Exception:  # pragma: no cover
    URL = None


ENV_PATH = Path(__file__).resolve().parent / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()

TRUE_VALUES = {"true", "1", "yes", "y"}
FALSE_VALUES = {"false", "0", "no", "n"}

_MISSING = object()


def env_str(name: str, default: str | None = None) -> str | None:
    """Return a trimmed environment value, treating blank values as unset."""
    value = os.getenv(name)

    if value is None or not value.strip():
        return default

    return value.strip()

def env_int(name: str, default: int | None = None) -> int | None:
    """Read an integer environment variable; blank values use the default."""
    value = env_str(name)

    if value is None:
        return default

    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(
            f"{name} must be an integer; received {value!r}."
        ) from exc

def env_float(name: str, default: float | None = None) -> float | None:
    """Read a float environment variable; blank values use the default."""
    value = env_str(name)

    if value is None:
        return default

    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(
            f"{name} must be a number; received {value!r}."
        ) from exc

def env_bool(name: str, default: bool | None = None) -> bool | None:
    """Read a boolean environment variable; blank values use the default."""
    value = env_str(name)

    if value is None:
        return default

    normalized = value.lower()

    if normalized in TRUE_VALUES:
        return True

    if normalized in FALSE_VALUES:
        return False

    raise ValueError(
        f"{name} must be one of: "
        "true, false, 1, 0, yes, no, y, or n; "
        f"received {value!r}."
    )

def env_path(name: str, default: str | Path | None = None) -> Path | None:
    """Read a path environment variable; blank values use the default."""
    value = env_str(name)

    if value is None:
        return Path(default) if default is not None else None

    return Path(value)

# --------------------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------------------
POSTGRES_HOST = env_str("POSTGRES_HOST", "localhost")
POSTGRES_PORT = env_int("POSTGRES_PORT", 5432)
POSTGRES_DB = env_str("POSTGRES_DB")
POSTGRES_USER = env_str("POSTGRES_USER")
POSTGRES_PASSWORD = env_str("POSTGRES_PASSWORD")

if URL is not None:
    DATABASE_URL = URL.create(
        drivername="postgresql+psycopg",
        username=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
        host=POSTGRES_HOST,
        port=POSTGRES_PORT,
        database=POSTGRES_DB,
    )
else:  # pragma: no cover
    DATABASE_URL = (
        f"postgresql+psycopg://{POSTGRES_USER or ''}:{POSTGRES_PASSWORD or ''}"
        f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB or ''}"
    )


# --------------------------------------------------------------------------------------
# Source systems
# --------------------------------------------------------------------------------------
SOURCE_QUALTRICS = "qualtrics"
SOURCE_GOOGLE_FORMS = "google_forms"


# --------------------------------------------------------------------------------------
# Processing behavior
# --------------------------------------------------------------------------------------
DROP_INCOMPLETE_RESPONSES = env_bool("DROP_INCOMPLETE_RESPONSES", True)
DROP_TEST_RESPONSES = env_bool("DROP_TEST_RESPONSES", True)
QUALTRICS_REQUEST_TIMEOUT = env_int("QUALTRICS_REQUEST_TIMEOUT", 30)
QUALTRICS_EXPORT_POLL_SECONDS = env_float("QUALTRICS_EXPORT_POLL_SECONDS", 2.0)
QUALTRICS_EXPORT_MAX_POLLS = env_int("QUALTRICS_EXPORT_MAX_POLLS", 120)


# --------------------------------------------------------------------------------------
# Standardized response-system columns
# --------------------------------------------------------------------------------------
RESPONSE_SYSTEM_COLUMNS = [
    "response_id",
    "recorded_date",
    "finished",
    "duration_in_seconds",
    "distribution_channel",
]
DATE_COLUMNS = ["recorded_date", "start_date", "end_date"]
BOOLEAN_COLUMNS = ["finished"]

QUALTRICS_SYSTEM_COLUMN_MAP = {
    "StartDate": "start_date",
    "EndDate": "end_date",
    "Status": "status",
    "Progress": "progress",
    "Duration (in seconds)": "duration_in_seconds",
    "Finished": "finished",
    "RecordedDate": "recorded_date",
    "ResponseId": "response_id",
    "DistributionChannel": "distribution_channel",
    "UserLanguage": "user_language",
}

GOOGLE_SYSTEM_COLUMN_MAP = {
    "timestamp": "recorded_date",
    "email_address": "response_id",
}



# --------------------------------------------------------------------------------------
# Google Forms config
# --------------------------------------------------------------------------------------
SHEET_ID = env_str("SHEET_ID")

FORM_IDS = {
    "final_semester_survey": env_str(
        "FORM_ID_FINAL_SEMESTER_SURVEY",
        "1uuXKQ2xCzbvwrPt_D2wCQfhA-7PZ9oBr67TvQ8vJJ-8",
    ),
    "project_based_learning_reflection": env_str(
        "FORM_ID_PROJECT_BASED_LEARNING_REFLECTION",
        "1pfYgGkzPPnU-4pzoYdo-ZlQCNkUqG8UMX2hUnBK3jho",
    ),
    "employer_student_survey": env_str(
        "FORM_ID_EMPLOYER_STUDENT_SURVEY",
        "1iuxGbs-epSG2prllgEXDMJT6IMlpBt7DG3QXXRfiSZY",
    ),
    "collaborator_survey": env_str(
        "FORM_ID_COLLABORATOR_SURVEY",
        "1_aZ41QCjQvz2Ezv9c34JprYsz6F0bOfKdi6J87-8ahU",
    ),
    "student_internship_survey": env_str(
        "FORM_ID_STUDENT_INTERNSHIP_SURVEY",
        "1xzqGJcWWyJ72je-1FhoMBqDXVlz_ORZSVKaapGXGmhs",
    ),
}

GOOGLE_SHEET_RANGES = {
    "final_semester_survey": env_str(
        "RANGE_FINAL_SEMESTER_SURVEY",
        "'Final Semester Survey'!A:ZZ",
    ),
    "project_based_learning_reflection": env_str(
        "RANGE_PROJECT_BASED_LEARNING_REFLECTION",
        "'Project Based Learning Reflection'!A:ZZ",
    ),
    "employer_student_survey": env_str(
        "RANGE_EMPLOYER_STUDENT_SURVEY",
        "'Employer-Student Survey'!A:ZZ",
    ),
    "collaborator_survey": env_str(
        "RANGE_COLLABORATOR_SURVEY",
        "'Collaborator Survey'!A:ZZ",
    ),
    "student_internship_survey": env_str(
        "RANGE_STUDENT_INTERNSHIP_SURVEY",
        "'Student Internship Survey'!A:ZZ",
    ),
}

GOOGLE_CLIENT_SECRET_FILE = env_path(
    "GOOGLE_CLIENT_SECRET_FILE",
    "credentials.json",
)

GOOGLE_TOKEN_FILE = env_path(
    "GOOGLE_TOKEN_FILE",
    "token.json",
)


# --------------------------------------------------------------------------------------
# Qualtrics config
# --------------------------------------------------------------------------------------
QUALTRICS_CLIENT_ID = env_str("QUALTRICS_CLIENT_ID")
QUALTRICS_CLIENT_SECRET = env_str("QUALTRICS_CLIENT_SECRET")
QUALTRICS_DATA_CENTER = env_str("QUALTRICS_DATA_CENTER")
QUALTRICS_TOKEN_URL = env_str("QUALTRICS_TOKEN_URL")
QUALTRICS_BASE_URL = env_str("QUALTRICS_BASE_URL")


# --------------------------------------------------------------------------------------
# Known survey family overrides
# --------------------------------------------------------------------------------------
FALL_WBL_ID = env_str("FALL_WBL_ID", "SV_5AenseI24akQLY2")

SURVEY_FAMILY_OVERRIDES: dict[str, str] = {
    FALL_WBL_ID: "student_internship_survey",
}
for key, form_id in FORM_IDS.items():
    if form_id:
        SURVEY_FAMILY_OVERRIDES[form_id] = key


# --------------------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent

def env_path(name: str, default: str | Path) -> Path:
    """
    Read a path from the environment.

    Relative paths are resolved relative to the project directory rather than the directory from which the command was ran.
    """

    raw_value = os.getenv(name)
    value = raw_value.strip() if raw_value and raw_value.strip() else str(default)

    path = Path(value).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path

    return path.resolve()

GOOGLE_CLIENT_SECRET_FILE = env_path("GOOGLE_CLIENT_SECRET_FILE", PROJECT_ROOT / "credentials.json",)
GOOGLE_TOKEN_FILE = env_path("GOOGLE_TOKEN_FILE", PROJECT_ROOT / "token.json",)

DATA_ROOT = env_path("PIPELINE_DATA_ROOT", "data")
RAW_ROOT = DATA_ROOT / "raw"
PROCESSED_ROOT = DATA_ROOT / "processed"
LOG_ROOT = DATA_ROOT / "logs"
REFERENCE_ROOT = DATA_ROOT / "reference"

TAG_REGISTRY_PATH = env_path(
    "TAG_REGISTRY_PATH",
    REFERENCE_ROOT / "survey_tag_registry.csv",
)


# --------------------------------------------------------------------------------------
# Regular Expression
# --------------------------------------------------------------------------------------

QUESTION_TAG_PATTERN = re.compile(r"^(?:q|qid)\d+(?:_\d+)?(?:_text)?$", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


# --------------------------------------------------------------------------------------
# Functions
# --------------------------------------------------------------------------------------
def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    text = TAG_RE.sub(" ", text)
    text = SPACE_RE.sub(" ", text).strip()
    return text


def normalize_tag(value: Any) -> str | None:
    if value is None:
        return None
    text = clean_text(value).strip()
    if not text:
        return None
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", text)
    text = NON_ALNUM_RE.sub("_", text.lower()).strip("_")
    return text or None


def slugify(value: Any, default: str = "unknown") -> str:
    return normalize_tag(value) or default


def make_google_source_export_tag(question_id: str) -> str:
    return f"gf_{slugify(question_id)}"


def choice_slug(choice_text: Any) -> str:
    return slugify(choice_text)


def canonical_choice_tag(parent_tag: str, choice_text: Any) -> str:
    return f"{parent_tag}__{choice_slug(choice_text)}"


def monthly_directory(base_dir: str | Path, run_time: datetime | None = None) -> Path:
    when = run_time or datetime.now()
    out_dir = Path(base_dir) / when.strftime("%Y") / when.strftime("%m")
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def platform_directory(root: str | Path, source_system: str, artifact_type: str, run_time: datetime | None = None) -> Path:
    return monthly_directory(Path(root) / source_system / artifact_type, run_time=run_time)


def build_output_path(
    root: str | Path,
    source_system: str,
    artifact_type: str,
    survey_id: str,
    artifact_name: str,
    extension: str,
    run_time: datetime | None = None,
) -> Path:
    out_dir = platform_directory(root, source_system, artifact_type, run_time=run_time)
    timestamp = (run_time or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
    ext = extension.lstrip(".")
    return out_dir / f"{survey_id}_{artifact_name}_{timestamp}.{ext}"


def get_standard_directories(source_system: str) -> dict[str, Path]:
    return {
        "raw_metadata": RAW_ROOT / source_system / "metadata",
        "raw_responses": RAW_ROOT / source_system / "responses",
        "processed_metadata": PROCESSED_ROOT / source_system / "metadata",
        "processed_responses": PROCESSED_ROOT / source_system / "responses",
        "processed_headers": PROCESSED_ROOT / source_system / "headers",
        "logs_quality": LOG_ROOT / source_system / "quality",
        "logs_pipeline": LOG_ROOT / source_system / "pipeline",
        "reference": REFERENCE_ROOT,
    }


def survey_family_key(source_survey_id: str, survey_name: str | None = None) -> str:
    if source_survey_id in SURVEY_FAMILY_OVERRIDES:
        return SURVEY_FAMILY_OVERRIDES[source_survey_id]
    return normalize_tag(survey_name or source_survey_id) or "unknown_survey"


def parse_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    return None


def json_dumps(data: Any) -> str:
    return json.dumps(data, indent=2, default=str)
