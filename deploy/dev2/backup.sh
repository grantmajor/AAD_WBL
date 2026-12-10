#!/usr/bin/env bash
# Dump both databases (custom format) to backups/<UTC time>/, keep 14 days.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
dir="backups/$stamp"
mkdir -p "$dir"; chmod 700 backups "$dir"
for db in aad_data_management metabase_app; do
  docker compose exec -T db pg_dump -U orig_super -Fc -d "$db" > "$dir/$db.dump"
  [[ -s "$dir/$db.dump" ]] || { echo "empty dump: $db"; exit 1; }
done
( cd "$dir" && shasum -a 256 *.dump > SHA256SUMS 2>/dev/null || sha256sum *.dump > SHA256SUMS )
find backups -mindepth 1 -maxdepth 1 -type d -mtime +14 -exec rm -rf {} +
echo "backup ok: $dir ($(du -sh "$dir" | cut -f1))"
