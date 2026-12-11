#!/usr/bin/env bash
# Create fresh random credentials for this host. Prints nothing secret.
# secrets/ is mode 700 (only the deploying user can open it). The password files
# are 644 inside it so the container users (postgres, metabase) can read their
# bind-mounted copy; nobody else on the host can reach them through the 700 dir.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
mkdir -p secrets
chmod 700 secrets
make_one() { # name, mode
  local f="secrets/$1"
  if [[ -e "$f" ]]; then echo "keep   $f"; return; fi
  openssl rand -hex 24 > "$f"
  chmod "$2" "$f"
  echo "create $f"
}
make_one pg_super_pw 644
make_one mb_app_pw 644
make_one wbl_reader_pw 644
make_one mb_admin_pw 600
if [[ ! -e secrets/metabase.env ]]; then
  printf 'MB_ENCRYPTION_SECRET_KEY=%s\n' "$(openssl rand -hex 32)" > secrets/metabase.env
  chmod 600 secrets/metabase.env
  echo "create secrets/metabase.env"
else
  echo "keep   secrets/metabase.env"
fi
