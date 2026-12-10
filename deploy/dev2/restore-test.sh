#!/usr/bin/env bash
# Restore the newest backup into a throwaway PostgreSQL container with no network,
# then compare row counts with the live databases. Removes the container after.
set -euo pipefail
cd "$(dirname "$0")"
dir=$(ls -1d backups/*/ | sort | tail -1); dir=${dir%/}
img=$(docker compose config --images | grep postgres)
name=aad-wbl-orig-restoretest
( cd "$dir" && (shasum -a 256 -c SHA256SUMS 2>/dev/null || sha256sum -c SHA256SUMS) ) >/dev/null && echo "checksums ok: $dir"
docker rm -f "$name" >/dev/null 2>&1 || true
docker run -d --rm --name "$name" --network none \
  -e POSTGRES_USER=orig_super -e POSTGRES_PASSWORD="$(openssl rand -hex 16)" "$img" >/dev/null
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
for _ in $(seq 1 60); do docker exec "$name" pg_isready -U orig_super -q 2>/dev/null && break; sleep 1; done
sleep 2
# Restore order: roles, then empty databases with the same owners, then data, then app state.
docker exec -i "$name" psql -X -q -U orig_super -d postgres -v ON_ERROR_STOP=1 <<'SQL'
CREATE ROLE mb_app NOLOGIN; CREATE ROLE wbl_owner NOLOGIN; CREATE ROLE wbl_reader NOLOGIN;
CREATE DATABASE aad_data_management OWNER wbl_owner TEMPLATE template0;
CREATE DATABASE metabase_app OWNER mb_app TEMPLATE template0;
SQL
for db in aad_data_management metabase_app; do
  docker exec -i "$name" pg_restore -U orig_super -d "$db" --exit-on-error < "$dir/$db.dump"
done
counts() { # runner, db
  "$1" psql -X -U orig_super -d "$2" -tAc \
    "SELECT string_agg(format('%s=%s', relname, n), ' ' ORDER BY relname) FROM (
       SELECT c.relname, (xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %I.%I', n.nspname, c.relname), false, true, '')))[1]::text AS n
       FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
       WHERE c.relkind = 'r' AND n.nspname = 'public') t"
}
live_run() { docker compose exec -T db "$@"; }
test_run() { docker exec "$name" "$@"; }
fail=0
for db in aad_data_management metabase_app; do
  a=$(counts live_run "$db"); b=$(counts test_run "$db")
  if [[ "$a" == "$b" ]]; then echo "row counts match: $db ($(wc -w <<<"$a" | tr -d ' ') tables)"; else echo "MISMATCH: $db"; fail=1; fi
done
owners=$(docker exec "$name" psql -X -U orig_super -d aad_data_management -tAc "SELECT string_agg(DISTINCT tableowner, ',') FROM pg_tables WHERE schemaname='public'")
grants=$(docker exec "$name" psql -X -U orig_super -d aad_data_management -tAc "SELECT string_agg(DISTINCT privilege_type, ',') FROM information_schema.role_table_grants WHERE grantee='wbl_reader'")
echo "restored aad_data_management table owner: $owners; wbl_reader privileges: $grants"
[[ "$owners" == wbl_owner && "$grants" == SELECT ]] || fail=1
[[ $fail == 0 ]] && echo "RESTORE TEST: PASS" || { echo "RESTORE TEST: FAIL"; exit 1; }
