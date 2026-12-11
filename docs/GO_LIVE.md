# Going from dev2 to live

dev2 runs a point-in-time snapshot of Grant's Dec 2026 exports behind VT CAS (see [DEV2_DEPLOYMENT.md](DEV2_DEPLOYMENT.md)). These are the items still open before it's a live service. The refresh pipeline is planned for next semester.

## Decisions that come first

- **Data owner and classification.** The data includes individually identifiable student survey responses. Who owns the data, how it's classified under VT policy, and who may view it are still undecided. Those answers set the allowlist, the Metabase roles, and where backups can go.
- **Service owner.** Someone has to own updates, access requests and the pipeline once it runs.
- **Production hostname.** dev2 is a development name. The live hostname, and whether it stays behind CAS (recommended), are still open.

## Changes before go-live

- **Session key.** Set `MB_SESSION_SECRET_KEY` so sessions are signed. Do it at a planned time, because it signs everyone out.
- **Off-server backups.** Backups exist only on the server today. Copying them anywhere else needs the data owner's approval.
- **Dashboard cleanup.** Connect the Date filter to cards, and delete or restore the 11 cards that point to archived questions.
- **Compose file.** Bring `docker-compose.production.yml` in line with [`deploy/dev2/compose.yaml`](../deploy/dev2/compose.yaml): the patched image pin, Metabase bound to loopback, a read-only data login, and separate owners for the app and data databases.
- **Sign-in after Metabase updates.** mb-signin uses Metabase's `/api/session` endpoint and its session cookies. After each Metabase image update, sign in once through dev2 and check `docker compose logs mb-signin`.
- **Change log.** Record the deployment in AAD IT's server change log.

## Refresh pipeline (next semester)

Today nothing on the server refreshes the data. `src/run_pipeline.py` exports all responses for one survey from Qualtrics, writes raw and cleaned files, and upserts the results into `aad_data_management`. The plan below follows `docs/deployment_architecture.svg`, which already shows a scheduler and a read-only Metabase connection.

### What it needs on the server

- **The code.** A container image built from a reviewed, pinned commit of this repo.
- **A write login.** A new role, `wbl_loader`.
  - SELECT, INSERT and UPDATE on `surveys`, `survey_questions`, `question_choices`, `survey_responses`, `survey_answers`, `pipeline_runs` and `data_quality_logs`.
  - DELETE on `survey_answers` only.
  - No CREATE, no TRUNCATE, no ownership, and no access to `metabase_app`.
  - `wbl_reader` stays read-only for Metabase.
- **Network.** Outbound HTTPS to Qualtrics. The job container joins the internal database network plus a separate network that can reach the internet. The database and Metabase stay as they are.
- **A Qualtrics API credential.** The token scope (`read:surveys read:survey_responses`) covers every survey the owning account can see, not one survey. Use an AAD service account that can see only the WBL survey, rather than a personal account.

### How it runs

- **Command.** The job runs one fixed command, `run_pipeline.py --source-system qualtrics --survey-id <approved ID>`. It takes no arguments from outside.
- **Schedule.** A systemd timer (for example, daily) runs `docker compose run --rm refresh` under `flock`, so runs never overlap. Nobody needs SSH to refresh.
- **Rollback point.** Before each run, a `pg_dump` of `aad_data_management`.
- **Status.**
  - `pipeline_runs` records `started`, `completed` or `failed` for each load. A "Last refresh" card on the dashboard can show it.
  - A run that fails while fetching from Qualtrics never reaches `ingest`, so it writes no `pipeline_runs` row. The timer's journal (`journalctl`) is the second status source.
- **Turning it off.** Each step stops the job on its own.
  - Disable the timer.
  - `ALTER ROLE wbl_loader NOLOGIN`.
  - Revoke the API client in Qualtrics.
- **First run.** AAD IT runs the first refresh by hand after a quiesced backup. Before turning the timer on, compare row counts, run `validate_orig.py`, and check one raw file for personal-data columns. That first run also confirms the current code matches the restored schema.

### Personal data in the pipeline

- **Raw files.** The Qualtrics path saves the full raw export (`raw_responses`) before cleaning. `--keep-unknown-columns` affects only the cleaned file. Qualtrics exports can include IP address, location and recipient name and email columns. Write raw files to a mode-700 folder with a retention limit (or tmpfs); today the pipeline never deletes them.
- **Google Forms path.** `GOOGLE_SYSTEM_COLUMN_MAP` maps `email_address` to `response_id`, so the respondent's email becomes the stored key. Leave this path out of the scheduled job until that is changed or approved.
- **Deleted responses.** The loader upserts and never deletes responses that were removed in Qualtrics. Removing them from the database is a manual step.
- **Free text.** Free-text answers in `survey_answers` may identify people.
