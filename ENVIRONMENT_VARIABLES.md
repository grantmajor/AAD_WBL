# Environment Variables Reference

This document explains the variables in `.env.example` and how they configure the survey-data pipeline, PostgreSQL, Metabase, Google Forms, and Qualtrics.

## Setup

1. Copy `.env.example` to `.env` in the project root:

   ```bash
   cp .env.example .env
   ```

2. Replace placeholders with values for your environment.
3. Keep `.env` private and do not commit it to source control.
4. Confirm that the referenced Google credential files and local data directories exist or can be created by the application.

The application loads `.env` through the centralized configuration module. Blank or whitespace-only values are treated as unset, so the application defaults are used when a variable is left empty.

> **Security:** Do not place Qualtrics secrets, Google OAuth credentials, database passwords, or other sensitive values in documentation, source control, or shared screenshots.

## Value conventions

- Paths may be absolute or relative.
- Relative paths are resolved relative to the project directory.
- Numeric values, such as ports, must contain only valid numbers.
- URLs should include the complete path required by the API.
- Quoting a value is optional for most simple values. Quotes are useful when a value contains spaces or special characters.
- An empty assignment such as `VARIABLE=` is treated as unset by the application.

## Qualtrics

These variables allow the pipeline to authenticate with Qualtrics, request survey exports, and retrieve metadata and responses.

| Variable | Required | Description |
|---|---:|---|
| `QUALTRICS_CLIENT_ID` | Yes | OAuth 2.0 client ID issued for the Qualtrics integration. |
| `QUALTRICS_CLIENT_SECRET` | Yes | OAuth 2.0 client secret. Treat it as a password. |
| `QUALTRICS_DATA_CENTER` | Yes | Qualtrics data-center identifier associated with the account, such as the value used in the account's Qualtrics API URLs. |
| `QUALTRICS_BASE_URL` | Yes | Base URL for Qualtrics API v3 requests. The `~` placeholder is replaced with `QUALTRICS_DATA_CENTER` in the pipeline. Format: `https://~.qualtrics.com/API/v3/`. |
| `QUALTRICS_TOKEN_URL` | Yes | OAuth 2.0 token endpoint for the same Qualtrics data center. Format: `https://~.qualtrics.com/oauth2/token`. |


The base URL and token URL must point to the same Qualtrics data center. The '~' placeholder is handled in the pipeline

## Google OAuth and Sheets

The Google integration reads survey responses and metadata from Google Forms/Sheets using OAuth credentials.

| Variable | Required | Description |
|---|---:|---|
| `GOOGLE_CLIENT_SECRET_FILE` | Usually | Path to the downloaded Google OAuth client credentials file. The configured application default is `credentials.json` in the project directory when this variable is omitted. |
| `GOOGLE_TOKEN_FILE` | Usually | Path where the generated Google OAuth token is stored. The configured application default is `token.json` in the project directory when this variable is omitted. |
| `SHEET_ID` | Yes for Google Forms processing | ID of the Google Sheet containing the survey response data. This is the long identifier in the Google Sheets URL between `/d/` and `/edit`. |

The Google account used during authorization must have access to the target spreadsheet and any forms needed by the pipeline. Credential and token files should remain private.

### Google Form IDs

Each `FORM_ID_*` variable identifies one Google Form used by the pipeline. A form ID is the long identifier in the Google Form URL.

| Variable | Description |
|---|---|
| `FORM_ID_FINAL_SEMESTER_SURVEY` | Google Form ID for the final-semester survey. |
| `FORM_ID_EMPLOYER_STUDENT_SURVEY` | Google Form ID for the employer-student survey. |
| `FORM_ID_COLLABORATOR_SURVEY` | Google Form ID for the collaborator survey. |
| `FORM_ID_STUDENT_INTERNSHIP_SURVEY` | Google Form ID for the student-internship survey. |
| `FORM_ID_PROJECT_BASED_LEARNING_REFLECTION` | Google Form ID for the project-based-learning reflection survey. |

The configuration code currently defines application defaults for these form IDs, but setting them explicitly in `.env` is recommended for portability and deployment.

## PostgreSQL

These variables configure the PostgreSQL database used by the survey pipeline.

| Variable | Required | Description |
|---|---:|---|
| `POSTGRES_HOST` | Yes | Hostname or service name where PostgreSQL is running. `localhost` is typical when the pipeline runs directly on the host; a Docker service name is typical when the pipeline runs inside the same Docker network. |
| `POSTGRES_PORT` | Yes | PostgreSQL listening port. The standard value is `5432`. |
| `POSTGRES_DB` | Yes | Name of the application database that stores survey data. |
| `POSTGRES_USER` | Yes | PostgreSQL username used by the application. |
| `POSTGRES_PASSWORD` | Yes | Password for `POSTGRES_USER`. |

The configuration module builds the application's database connection from these variables. Other Python modules should use the centralized database configuration rather than reading these variables directly.

## Metabase

These variables configure Metabase's own application database. This database stores Metabase users, questions, dashboards, and internal settings; it is separate from the survey-data database unless intentionally configured otherwise.

| Variable | Required | Description |
|---|---:|---|
| `MB_DB_TYPE` | Yes | Metabase application database type. For PostgreSQL, use `postgres`. |
| `MB_DB_USER` | Yes | PostgreSQL username for the Metabase application database. |
| `MB_DB_PASS` | Yes | Password for the Metabase application database user. |
| `MB_DB_DBNAME` | Yes | Name of the Metabase application database. |
| `MB_DB_HOST` | Yes | Hostname or Docker service name for the Metabase application database. |
| `MB_DB_PORT` | Yes | Port for the Metabase application database, normally `5432`. |

Metabase also needs a separate connection configured to the survey-data database so that dashboards can query pipeline results. The exact host, database, and credentials depend on whether Metabase and PostgreSQL run on the same machine, in Docker, or on an institutional server.

## Pipeline file locations

These variables control where downloaded files, processed files, logs, reference files, and the tag registry are stored.

| Variable | Required | Description |
|---|---:|---|
| `PIPELINE_DATA_ROOT` | No | Base directory for pipeline-generated files. The application default is `../data`. |
| `PIPELINE_RAW_ROOT` | No | Override for raw downloaded data. In the current configuration implementation, this variable is documented in the example but is not yet applied as an independent root unless the configuration code is updated to support it. |
| `PIPELINE_PROCESSED_ROOT` | No | Override for processed data. See the note for `PIPELINE_RAW_ROOT`. |
| `PIPELINE_LOG_ROOT` | No | Override for pipeline and quality logs. See the note for `PIPELINE_RAW_ROOT`. |
| `PIPELINE_REFERENCE_ROOT` | No | Override for reference files. See the note for `PIPELINE_RAW_ROOT`. |
| `TAG_REGISTRY_PATH` | No | Path to the survey tag registry. The configured default is `data/reference/survey_tag_registry.csv`. |

When only `PIPELINE_DATA_ROOT` is set, the application organizes files beneath the following directories:

```text
data/
├── raw/
├── processed/
├── logs/
└── reference/
```

The pipeline further organizes files by source system, artifact type, and year/month. For example, raw Qualtrics responses may be stored beneath a path similar to:

```text
data/raw/qualtrics/responses/YYYY/MM/
```

## Variables used by the code but missing from the supplied example

The attached configuration code also defines the following environment variables. They are not included in the supplied `.env.example`:

| Variable | Default | Purpose |
|---|---:|---|
| `DROP_INCOMPLETE_RESPONSES` | `true` | Controls whether incomplete responses are excluded. |
| `DROP_TEST_RESPONSES` | `true` | Controls whether responses identified as test responses are excluded. |
| `QUALTRICS_REQUEST_TIMEOUT` | `30` | Qualtrics HTTP request timeout in seconds. |
| `QUALTRICS_EXPORT_POLL_SECONDS` | `2.0` | Seconds between Qualtrics export-status checks. |
| `QUALTRICS_EXPORT_MAX_POLLS` | `120` | Maximum number of Qualtrics export-status checks. |
| `FALL_WBL_ID` | Application-defined default | Qualtrics survey ID associated with the student-internship survey family. |

These variables are optional when the defaults are appropriate.

## Deployment checklist

- [ ] `.env` is present in the project root and is excluded from version control.
- [ ] Qualtrics OAuth credentials and URLs use the correct data center.
- [ ] Google OAuth credential and token paths are valid and readable.
- [ ] The Google account can access the target sheet and forms.
- [ ] All required form IDs and the sheet ID are correct.
- [ ] PostgreSQL is reachable at `POSTGRES_HOST:POSTGRES_PORT`.
- [ ] The application database exists and the configured user has the required permissions.
- [ ] The Metabase application database exists and is separate from the survey-data database when appropriate.
- [ ] Metabase can reach the survey-data PostgreSQL database for dashboard queries.
- [ ] Pipeline directories are writable by the account running the pipeline.
- [ ] The tag registry path is correct or can be created.
- [ ] No secrets are included in commits, logs, or shared documentation.
