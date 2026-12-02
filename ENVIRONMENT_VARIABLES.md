# Environment Variables

This document describes the variables currently present in `.env.example`, whether they are read by the uploaded Python code, and how they are used by the PostgreSQL/Metabase deployment.

Use `.env.example` as a template for creating a local `.env` file. Do not commit real secrets, passwords, OAuth tokens, credential files, or other sensitive values.

## Important current behavior

`config.py` currently uses `os.getenv("NAME", default)` directly. Therefore, a variable set to a blank value in `.env` is **not treated as unset**:

- `VAR=` loads as an empty string.
- The empty string overrides the code default.
- Numeric variables such as `POSTGRES_PORT=` or `QUALTRICS_REQUEST_TIMEOUT=` can fail when converted to `int` or `float`.
- `TAG_REGISTRY_PATH=` becomes the current directory (`.`) rather than the documented default path.
- Blank form IDs override the built-in form-ID defaults.

Until blank-as-unset handling is added to `config.py`, omit a variable from `.env` when you want its code default to apply. Do not leave it blank unless an empty value is intentional.

## Conventions

- **Required** means required for the associated workflow or deployment component, not necessarily for every pipeline command.
- **Secret** identifies credentials or passwords. IDs and paths are generally not secrets, although they may still be sensitive to the project.
- **Python status** indicates whether the uploaded Python code reads the variable.
- **Metabase status** indicates whether the variable is intended for the Metabase container/startup environment.
- Quoted URL values are valid in `.env` files. Inline comments should remain outside the quoted value, as shown in `.env.example`.

## Qualtrics variables

| Variable | Required | Secret | Python status | Example | Description |
|---|---:|---:|---|---|---|
| `QUALTRICS_CLIENT_ID` | Yes for Qualtrics | No | Implemented | blank | OAuth client ID used to request Qualtrics access tokens. |
| `QUALTRICS_CLIENT_SECRET` | Yes for Qualtrics | Yes | Implemented | blank | OAuth client secret paired with the client ID. |
| `QUALTRICS_DATA_CENTER` | Yes for Qualtrics | No | Implemented | blank | Qualtrics data-center/tenant identifier, such as `iad1`. |
| `QUALTRICS_BASE_URL` | Yes for Qualtrics | No | Implemented | `"https://~.qualtrics.com/API/v3/"` | Tenant-specific base URL for Qualtrics API calls. Replace `~` with the tenant-specific host portion. |
| `QUALTRICS_TOKEN_URL` | Yes for Qualtrics | No | Implemented | `"https://~.qualtrics.com/oauth2/token"` | Tenant-specific OAuth2 token endpoint. Replace `~` with the tenant-specific host portion. |

The Python code also reads these optional Qualtrics settings, but they are **not currently listed in `.env.example`**:

- `QUALTRICS_REQUEST_TIMEOUT` — default `30` seconds
- `QUALTRICS_EXPORT_POLL_SECONDS` — default `2.0` seconds
- `QUALTRICS_EXPORT_MAX_POLLS` — default `120`

## Google variables

| Variable | Required | Secret | Python status | Example | Description |
|---|---:|---:|---|---|---|
| `GOOGLE_CLIENT_SECRET_FILE` | Yes for Google OAuth | No* | Implemented | `/path/to/credentials.json` | Path to the Google OAuth client credentials file. The code default is `credentials.json`. |
| `GOOGLE_TOKEN_FILE` | Yes after OAuth setup | No* | Implemented | `/path/to/token.json` | Path to the stored Google OAuth token file. The code default is `token.json`. |
| `SHEET_ID` | Yes for Google Forms/Sheets workflows | No | Implemented | blank | Google Spreadsheet ID containing the survey data. |
| `FORM_ID_FINAL_SEMESTER_SURVEY` | Yes for that survey | No | Implemented | blank | Google Form ID for the final semester survey. The code has a built-in fallback, but a deployment-specific value should be supplied. |
| `FORM_ID_EMPLOYER_STUDENT_SURVEY` | Yes for that survey | No | Implemented | blank | Google Form ID for the employer-student survey. |
| `FORM_ID_COLLABORATOR_SURVEY` | Yes for that survey | No | Implemented | blank | Google Form ID for the collaborator survey. |
| `FORM_ID_STUDENT_INTERNSHIP_SURVEY` | Yes for that survey | No | Implemented | blank | Google Form ID for the student internship survey. |
| `FORM_ID_PROJECT_BASED_LEARNING_REFLECTION` | Yes for that survey | No | Implemented | blank | Google Form ID for the project-based learning reflection survey. |

\* The file paths themselves are not secrets, but `credentials.json` and `token.json` contain sensitive OAuth material and must not be committed or shared.

The Python code also reads these optional spreadsheet-range variables, but they are **not currently listed in `.env.example`**:

- `RANGE_FINAL_SEMESTER_SURVEY` — default `'Final Semester Survey'!A:ZZ`
- `RANGE_PROJECT_BASED_LEARNING_REFLECTION` — default `'Project Based Learning Reflection'!A:ZZ`
- `RANGE_EMPLOYER_STUDENT_SURVEY` — default `'Employer-Student Survey'!A:ZZ`
- `RANGE_COLLABORATOR_SURVEY` — default `'Collaborator Survey'!A:ZZ`
- `RANGE_STUDENT_INTERNSHIP_SURVEY` — default `'Student Internship Survey'!A:ZZ`

## PostgreSQL variables

| Variable | Required | Secret | Python status | Example | Description |
|---|---:|---:|---|---|---|
| `POSTGRES_HOST` | Yes for deployment | No | Implemented | `db-host` | PostgreSQL server hostname. Code default: `localhost`. |
| `POSTGRES_PORT` | Yes for deployment | No | Implemented | `5432` | PostgreSQL server port. Code default: `5432`. |
| `POSTGRES_DB` | Yes | No | Implemented | blank | Application database containing survey-platform data. |
| `POSTGRES_USER` | Yes | No | Implemented | blank | PostgreSQL user used by the Python pipeline. Use a restricted application user. |
| `POSTGRES_PASSWORD` | Yes | Yes | Implemented | blank | Password for `POSTGRES_USER`. |

`config.py` uses these values to construct `DATABASE_URL`. The survey application database should be separate from Metabase's application metadata database, even if both databases run on the same PostgreSQL server.

## Metabase variables

| Variable | Required | Secret | Python status | Metabase status | Example | Description |
|---|---:|---:|---|---|---|---|
| `MB_DB_TYPE` | Yes for Metabase | No | Not read | Intended for Metabase | `postgres` | Database engine used for Metabase application metadata. |
| `MB_DB_USER` | Yes for Metabase | No | Not read | Intended for Metabase | blank | PostgreSQL user for the Metabase application database. |
| `MB_DB_PASS` | Yes for Metabase | Yes | Not read | Intended for Metabase | blank | Password for the Metabase application database user. |
| `MB_DB_DBNAME` | Yes for Metabase | No | Not read | Intended for Metabase | `metabase_app` | PostgreSQL database where Metabase stores its own metadata. |
| `MB_DB_HOST` | Yes for Metabase | No | Not read | Intended for Metabase | `db-host` | PostgreSQL server hostname used by Metabase. |
| `MB_DB_PORT` | Yes for Metabase | No | Not read | Intended for Metabase | `5432` | PostgreSQL server port used by Metabase. |

These variables are normally supplied to the Metabase container, not to `config.py`. Do not rely on `.env` variable interpolation such as assigning `MB_DB_HOST=${POSTGRES_HOST}` unless the deployment platform explicitly supports it; use explicit values instead.

## Pipeline file locations

| Variable | Required | Secret | Python status | Example | Description |
|---|---:|---:|---|---|---|
| `PIPELINE_DATA_ROOT` | No | No | Implemented | `data` | Base directory for generated pipeline files. Code default: `data`. The code derives `raw`, `processed`, `logs`, and `reference` beneath this directory. |
| `PIPELINE_RAW_ROOT` | No | No | Not implemented | blank | Intended override for the raw-data directory. Currently present in `.env.example` but ignored by `config.py`. |
| `PIPELINE_PROCESSED_ROOT` | No | No | Not implemented | blank | Intended override for the processed-data directory. Currently ignored by `config.py`. |
| `PIPELINE_LOG_ROOT` | No | No | Not implemented | blank | Intended override for the log directory. Currently ignored by `config.py`. |
| `PIPELINE_REFERENCE_ROOT` | No | No | Not implemented | blank | Intended override for the reference-data directory. Currently ignored by `config.py`. |
| `TAG_REGISTRY_PATH` | No | No | Implemented | blank | Path to the survey tag registry CSV. Intended default: `<data root>/reference/survey_tag_registry.csv`. Because blank values currently override defaults, `TAG_REGISTRY_PATH=` currently resolves to the current directory rather than that intended default. |

## Variables read by Python but missing from `.env.example`

The following variables are read by `config.py` but are not currently represented in `.env.example`:

| Variable | Code default | Description |
|---|---:|---|
| `DROP_INCOMPLETE_RESPONSES` | `true` | Whether incomplete responses are excluded. |
| `DROP_TEST_RESPONSES` | `true` | Whether test responses are excluded. |
| `QUALTRICS_REQUEST_TIMEOUT` | `30` | Qualtrics request timeout in seconds. |
| `QUALTRICS_EXPORT_POLL_SECONDS` | `2.0` | Delay between Qualtrics export-status polls. |
| `QUALTRICS_EXPORT_MAX_POLLS` | `120` | Maximum number of Qualtrics export-status polls. |
| `FALL_WBL_ID` | built-in survey ID | Survey ID used for the fall work-based-learning family override. |
| `RANGE_FINAL_SEMESTER_SURVEY` | `'Final Semester Survey'!A:ZZ` | Google Sheet range for the final semester survey. |
| `RANGE_PROJECT_BASED_LEARNING_REFLECTION` | `'Project Based Learning Reflection'!A:ZZ` | Google Sheet range for the project-based-learning reflection survey. |
| `RANGE_EMPLOYER_STUDENT_SURVEY` | `'Employer-Student Survey'!A:ZZ` | Google Sheet range for the employer-student survey. |
| `RANGE_COLLABORATOR_SURVEY` | `'Collaborator Survey'!A:ZZ` | Google Sheet range for the collaborator survey. |
| `RANGE_STUDENT_INTERNSHIP_SURVEY` | `'Student Internship Survey'!A:ZZ` | Google Sheet range for the student internship survey. |

`google_pipeline.py` also reads `FORM_ID`, `GOOGLE_SHEET_RANGE`, and `GOOGLE_SHEET_RANGE_KEY` in its standalone command-line workflow. These are runtime arguments/configuration values for that module and are not part of the current `.env.example`.

## Recommended cleanup before deployment

1. Add blank-as-unset helper functions to `config.py` for strings, numbers, booleans, and paths.
2. Decide whether the built-in Google Form ID fallbacks should remain. For deployment portability, explicit form IDs in `.env` are preferable.
3. Either implement the four `PIPELINE_*_ROOT` override variables or remove them from `.env.example` until supported.
4. Add the optional processing, Qualtrics timing, and Google range variables to `.env.example` if deployment operators should be able to configure them.
5. Keep Metabase's application database and user separate from the survey application's database and user.
6. Keep real `.env`, OAuth credential files, and database passwords outside version control.

## Security notes

- Do not commit a real `.env` file.
- Do not commit `credentials.json`, `token.json`, Qualtrics client secrets, or database passwords.
- Restrict database users to the permissions required by their component.
- Review Google Sheet IDs, Form IDs, survey IDs, and hostnames before publicly sharing project files; they are not passwords, but they can reveal internal system information.
