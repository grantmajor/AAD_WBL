# Environment Variables

This document describes the environment variables currently present in the project's `.env.example` and how they relate to the uploaded Python code.

Use `.env.example` as the template for creating a local `.env` file. Do not commit real secrets, tokens, passwords, or credential files to version control.

## Conventions

- **Required** means the variable should be set for the related workflow to run reliably in deployment.
- **Secret** means the value should not be committed, shared publicly, or exposed in screenshots/documentation.
- **Example** reflects the current placeholder style used in your `.env.example`.
- If `config_v2.py` provides a code default, that is noted in the description.
- In a real `.env`, leaving a variable **blank** may override a code default with an empty string. If you want the code default to apply, prefer omitting the variable or implementing blank-as-unset handling.

## Qualtrics

| Variable | Required | Secret | Example | Description |
|----------|----------|--------|---------|-------------|
| `QUALTRICS_CLIENT_ID` | Yes | No | blank in `.env.example` | Qualtrics OAuth client ID used when requesting access tokens. Must be supplied in a real deployment or local `.env`. |
| `QUALTRICS_CLIENT_SECRET` | Yes | Yes | blank in `.env.example` | Qualtrics OAuth client secret paired with the client ID for token requests. |
| `QUALTRICS_DATA_CENTER` | Yes | No | blank in `.env.example` | Qualtrics data center code for the tenant, such as `iad1`. |
| `QUALTRICS_BASE_URL` | Yes | No | `"https://~.qualtrics.com/API/v3/"` | Template base URL used for Qualtrics API calls. The `~` placeholder indicates the tenant-specific portion of the URL. |
| `QUALTRICS_TOKEN_URL` | Yes | No | `"https://~.qualtrics.com/oauth2/token"` | Template token URL used to retrieve OAuth2 tokens from Qualtrics. The `~` placeholder indicates the tenant-specific portion of the URL. |

### Qualtrics notes

- `config_v2.py` also supports optional runtime settings not currently listed in `.env.example`: `QUALTRICS_REQUEST_TIMEOUT`, `QUALTRICS_EXPORT_POLL_SECONDS`, and `QUALTRICS_EXPORT_MAX_POLLS`.
- If you later derive URLs directly from `QUALTRICS_DATA_CENTER` in code, `QUALTRICS_BASE_URL` and `QUALTRICS_TOKEN_URL` could be reduced or removed.

## Google

| Variable | Required | Secret | Example | Description |
|----------|----------|--------|---------|-------------|
| `GOOGLE_CLIENT_SECRET_FILE` | No | Yes | `/path/to/credentials.json` | Path to the Google OAuth client credentials file. `config_v2.py` defaults to `credentials.json` if this variable is unset. |
| `GOOGLE_TOKEN_FILE` | No | Yes | `/path/to/token.json` | Path to the stored Google OAuth token file. `config_v2.py` defaults to `token.json` if this variable is unset. |
| `SHEET_ID` | Yes | No | blank in `.env.example` | Google Sheet ID for the workbook containing survey response tabs used by the Google pipeline. |
| `FORM_ID_FINAL_SEMESTER_SURVEY` | No | No | blank in `.env.example` | Google Form ID for the final semester survey. `config_v2.py` contains a built-in default if this variable is omitted. |
| `FORM_ID_EMPLOYER_STUDENT_SURVEY` | No | No | blank in `.env.example` | Google Form ID for the employer-student survey. `config_v2.py` contains a built-in default if this variable is omitted. |
| `FORM_ID_COLLABORATOR_SURVEY` | No | No | blank in `.env.example` | Google Form ID for the collaborator survey. `config_v2.py` contains a built-in default if this variable is omitted. |
| `FORM_ID_STUDENT_INTERNSHIP_SURVEY` | No | No | blank in `.env.example` | Google Form ID for the student internship survey. `config_v2.py` contains a built-in default if this variable is omitted. |
| `FORM_ID_PROJECT_BASED_LEARNING_REFLECTION` | No | No | blank in `.env.example` | Google Form ID for the project-based learning reflection survey. `config_v2.py` contains a built-in default if this variable is omitted. |

### Google notes

- `config_v2.py` also supports optional `RANGE_*` variables for spreadsheet tab ranges, but those are not currently listed in your `.env.example`.
- Because the form ID variables are present but blank in `.env.example`, be careful when creating a real `.env`: blank values may override the built-in defaults unless blank-as-unset behavior is implemented.

## PostgreSQL

| Variable | Required | Secret | Example | Description |
|----------|----------|--------|---------|-------------|
| `POSTGRES_HOST` | No | No | `db-host` | Hostname for the PostgreSQL server. `config_v2.py` defaults to `localhost` if this variable is unset. |
| `POSTGRES_PORT` | No | No | `5432` | PostgreSQL port. `config_v2.py` defaults to `5432` if this variable is unset. |
| `POSTGRES_DB` | Yes | No | blank in `.env.example` | Name of the application database used by the survey pipeline. |
| `POSTGRES_USER` | Yes | No | blank in `.env.example` | Database username used by the survey pipeline. |
| `POSTGRES_PASSWORD` | Yes | Yes | blank in `.env.example` | Password for the application database user. |

### PostgreSQL notes

- `config_v2.py` uses these values to construct `DATABASE_URL`.
- For deployment, use a restricted application user rather than a PostgreSQL superuser.

## Metabase

| Variable | Required | Secret | Example | Description |
|----------|----------|--------|---------|-------------|
| `MB_DB_TYPE` | Yes | No | `postgres` | Database engine Metabase uses for its own application metadata store. |
| `MB_DB_USER` | Yes | No | blank in `.env.example` | Database username Metabase uses to connect to its application database. |
| `MB_DB_PASS` | Yes | Yes | blank in `.env.example` | Password for the Metabase application database user. |
| `MB_DB_DBNAME` | Yes | No | `metabase_app` | Name of the PostgreSQL database used by Metabase to store users, dashboards, questions, permissions, and settings. |
| `MB_DB_HOST` | Yes | No | `db-host` | Hostname of the PostgreSQL server backing Metabase's application database. |
| `MB_DB_PORT` | Yes | No | `5432` | Port of the PostgreSQL server backing Metabase's application database. |

### Metabase notes

- These variables are typically consumed by the Metabase container or startup environment, not by `config_v2.py`.
- The Metabase application database should remain separate from the survey data database, even if both live on the same PostgreSQL server.

## Pipeline file locations

| Variable | Required | Secret | Example | Description |
|----------|----------|--------|---------|-------------|
| `PIPELINE_DATA_ROOT` | No | No | `data` | Base directory for pipeline-generated files. `config_v2.py` defaults to `data` if this variable is unset, and derives `raw`, `processed`, `logs`, and `reference` subdirectories from it. |
| `PIPELINE_RAW_ROOT` | No | No | blank in `.env.example` | Intended override for the raw-data directory. This variable appears in `.env.example` but is not currently read by the uploaded Python code. |
| `PIPELINE_PROCESSED_ROOT` | No | No | blank in `.env.example` | Intended override for the processed-data directory. This variable appears in `.env.example` but is not currently read by the uploaded Python code. |
| `PIPELINE_LOG_ROOT` | No | No | blank in `.env.example` | Intended override for the log directory. This variable appears in `.env.example` but is not currently read by the uploaded Python code. |
| `PIPELINE_REFERENCE_ROOT` | No | No | blank in `.env.example` | Intended override for the reference-data directory. This variable appears in `.env.example` but is not currently read by the uploaded Python code. |
| `TAG_REGISTRY_PATH` | No | No | blank in `.env.example` | Path to the survey tag registry CSV. `config_v2.py` defaults to `data/reference/survey_tag_registry.csv` under the current data root if this variable is unset. |

### Pipeline notes

- In the uploaded `config_v2.py`, only `PIPELINE_DATA_ROOT` and `TAG_REGISTRY_PATH` are currently implemented for file-path configuration.
- If you want the per-directory override variables to work, you will need to add explicit handling for them in `config_v2.py`.
- `config_v2.py` also supports optional boolean settings not currently listed in `.env.example`: `DROP_INCOMPLETE_RESPONSES` and `DROP_TEST_RESPONSES`.

## Security notes

- Do not commit real `.env` files to the repository.
- Do not commit `credentials.json`, `token.json`, or any other OAuth credential artifacts.
- Treat Qualtrics secrets, database passwords, and Google token files as restricted credentials.
- Even non-secret IDs should be reviewed before public sharing if they expose internal system structure.