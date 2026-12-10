# AAD Dashboard on dev2: what's deployed and how to run it

This is the record of the AAD Dashboard deployment at https://dev2.aad.vt.edu/dashboard/2, built by AAD IT on Dec 9–10, 2026 from Grant's Metabase and PostgreSQL exports. The files that run it are in [`deploy/dev2/`](../deploy/dev2/). Server-specific details (host, accounts, secret locations) are kept in AAD IT's private runbook, not in this public repo.

For what has to happen before the site goes live, see [GO_LIVE.md](GO_LIVE.md).

## What's running

```
browser -> nginx (HTTPS) -> VT CAS sign-in + allowlist gate -> mb-signin (page loads) -> Metabase (loopback only) -> PostgreSQL (no published port)
```

- Compose project `aad-wbl-orig` ([`deploy/dev2/compose.yaml`](../deploy/dev2/compose.yaml)), with three services: `db`, `metabase`, and `mb-signin` (see "Access and sign-in").
- PostgreSQL 16.15, pinned to the same digest as `docker-compose.production.yml`.
- Metabase v0.64.11.1, pinned by digest `004a3655…`. It replaced Grant's v0.64.1.5 (`08b1ebc8…`) on Dec 10, 2026 because that image shipped brotli-libs 1.2.0-r1 (CVE-2026-111497). The new image has brotli-libs 1.2.1-r0.
- PostgreSQL publishes no port and sits on an internal Docker network with no route out. Metabase is the only other container on that network and publishes only on `127.0.0.1`. nginx proxies to that port.
- Databases.
  - `aad_data_management` holds the survey data, owned by `wbl_owner`, a role that can't log in.
  - `metabase_app` holds Metabase's own state (users, questions, dashboards), owned by `mb_app`.
- Metabase reads survey data as `wbl_reader`, which has SELECT only. Writes are refused.
- Passwords reach the containers as files (`MB_DB_PASS_FILE`, `POSTGRES_PASSWORD_FILE`). [`make-secrets.sh`](../deploy/dev2/make-secrets.sh) generates fresh random values per host. `MB_ENCRYPTION_SECRET_KEY` is set, so stored connection details are encrypted.
- Public sharing and all four embedding types are turned off by environment variables, so they can't be turned back on from the Metabase admin screen.

### How this differs from `docker-compose.production.yml`

The production compose file in this repo is not what runs on dev2.
- It still pins the vulnerable Metabase image `08b1ebc8…`.
- It publishes Metabase on every interface (`${METABASE_PORT:-3000}:3000`).
- Metabase connects as the PostgreSQL superuser, and Metabase's app database and the survey data share one superuser.

Grant should decide how to update that file. `deploy/dev2/compose.yaml` is the version that's tested.

## Access and sign-in

People sign in once, with their VT login (CAS and Duo). They never see or type a Metabase password.

```
page load -> nginx -> mb-signin /_mb/check
                         |- no VT session          -> VT login (CAS) -> back to the page
                         |- VT session, no Metabase session -> /_mb/signin -> Metabase session cookie -> back to the page
                         '- both valid             -> Metabase
API calls, scripts, images -> VT login gate check -> Metabase
```

- **Who gets in** is decided in two places, and a person needs both:
  1. the VT login gate's allowlist of PIDs (maintained by AAD IT), which decides who gets past VT login;
  2. a Metabase account with a sign-in password file (`tools/signin_users.py`), which decides who gets into Metabase and with what role.
- **mb-signin** ([`deploy/dev2/mb-signin/signin.py`](../deploy/dev2/mb-signin/signin.py)) exists because Metabase Open Source has no CAS or SAML login; those are paid features. It's about 200 lines of standard-library Python in its own container, listening on loopback only. nginx passes it the PID that the VT login gate confirmed (the browser can't supply that header; nginx overwrites it). It signs that person in to Metabase through Metabase's normal `/api/session` endpoint, using a random password stored in `secrets/signin/<pid>` that nobody sees, and hands Metabase's own session cookies to the browser.
- **Page loads only.** nginx routes full page loads (`Sec-Fetch-Dest: document`, or `Accept: text/html`) through `/_mb/check`, which also checks whether the Metabase session is still valid. API calls go straight to Metabase after the VT login gate check. The nginx config is in [`deploy/dev2/nginx/`](../deploy/dev2/nginx/).
- **Signing out.** `/_gate/logout` ends the VT session; the next page load goes to VT login. Metabase's own "Sign out" ends only the Metabase session; the next page load signs the person back in automatically.
- **Roles.** Grant's account is a Metabase admin, since he maintains the dashboard. Other accounts are non-admin. A separate break-glass admin account exists for maintenance; AAD IT holds its credential.
- **No password resets.** There are no Metabase passwords for people to forget. If a sign-in fails, `docker compose logs mb-signin` shows one line per attempt (`signin: <pid>: signed in`, `no dashboard account`, or `Metabase refused the sign-in`).
- Metabase v0.64 stores passwords in the `auth_identity` table, not on `core_user`. An empty password column on `core_user` doesn't mean the account has no password.

### Adding or removing a person (AAD IT, on the server)

```
python3 -I tools/signin_users.py . add PID FIRST LAST [--admin]   # Metabase account + sign-in
python3 -I tools/signin_users.py . remove PID                       # deactivate + remove sign-in
python3 -I tools/signin_users.py . rotate PID                       # new hidden password
python3 -I tools/signin_users.py . list
```

Then add or remove the PID in the VT login gate's allowlist. Removing someone from the allowlist cuts off access at once, even if they still have a Metabase session cookie, because every request passes the gate first.

### If mb-signin is down

Page loads fail with an nginx error, because nginx can't ask whether the person is signed in. API calls from pages that are already open keep working. Restart it with `docker compose --profile app up -d --no-deps mb-signin`. To bypass it, restore the previous nginx config (people then see Metabase's own login form, and an admin would have to set them passwords).

## How the exports were restored

This is the order that worked. The two source files were plain SQL from PostgreSQL 16.15, made with Metabase v0.64.1.5.

1. Create the roles and empty databases. The dumps' original owner `aad_user` is created as a temporary NOLOGIN role so the `ALTER OWNER` statements succeed.
2. Load the data dump into `aad_data_management`.
3. Load the app dump into `metabase_app`, with Metabase stopped.
4. Reassign ownership from `aad_user` to `wbl_owner` (data) and `mb_app` (app state). Grant `wbl_reader` SELECT on the data tables. Drop `aad_user`.
5. Clean the app state before Metabase first starts.
   - Delete every inherited session and password-reset token.
   - Remove the dashboard's public link and turn off embedding on every card and dashboard.
   - Delete the `site-url`, `admin-email` and `redirect-all-requests-to-https` settings and any SMTP, Slack or embedding-secret settings.
   - Replace the stored data-source connection, which used the superuser, then repoint it to `wbl_reader` after startup.
   - Deactivate the personal Gmail account and remove admin from Grant's VT account.
6. Encrypt the app database with Metabase's `rotate-encryption-key` command. Metabase v0.64 shuts down during startup, with no clear error, if `MB_ENCRYPTION_SECRET_KEY` is set and the app database was saved without one. Running `rotate-encryption-key` once with the key fixes it.
7. Start Metabase and validate it with [`tools/validate_orig.py`](../deploy/dev2/tools/validate_orig.py).

There were no API keys, webhooks or alerts in the export. The 8 notification rows are Metabase's built-in templates.

## Operations

All commands run from the deployment folder on the server.

- **Status.** `docker compose --profile app ps` and `curl -s http://127.0.0.1:$WBL_ORIG_PORT/api/health`.
- **Check the dashboard.** `python3 -I tools/validate_orig.py .` signs in as the break-glass admin, runs every dashboard card and each filter, and prints statuses and counts only. With `--set-db` it also repoints the data source to `wbl_reader`; without it, it only reads.
- **Backup.** [`backup.sh`](../deploy/dev2/backup.sh) writes `pg_dump` custom-format dumps of both databases with SHA-256 sums to `backups/<UTC time>/` (mode 700) and keeps 14 days. Backups are on the server only.
- **Restore test.** Run it with Metabase stopped, because Metabase writes activity rows while it runs and the row counts won't match.

  ```
  docker compose --profile app stop metabase
  ./backup.sh && ./restore-test.sh
  docker compose --profile app start metabase   # always, pass or fail
  ```

  [`restore-test.sh`](../deploy/dev2/restore-test.sh) restores the newest backup into a throwaway container with no network and compares row counts, table owners and `wbl_reader`'s privileges.
- **Updating the Metabase image.**
  1. Stop Metabase and run `backup.sh`.
  2. Change only the image digest in `compose.yaml`.
  3. Run `docker compose --profile app up -d --no-deps metabase`.
  4. Run `validate_orig.py`.

  Metabase migrates its app database on first start, and that can't be undone. Rolling back means restoring the `metabase_app` dump taken before the update along with the old image. Backups belong with the image version they were taken under.
- **Security updates are manual.** No automated job updates `metabase/metabase`.

## Known issues

- The Date filter isn't connected to any card. It was the same in Grant's export.
- 11 dashboard cards point to questions that were archived, so Metabase hides them. The dashboard shows 28 question cards across 3 tabs.
- `MB_SESSION_SECRET_KEY` isn't set, and Metabase logs a warning about it. Setting it signs everyone out.
- Metabase uses about 1.4 GB of its 2 GB memory limit.
