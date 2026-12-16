#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 /path/to/backup.sql" >&2
  exit 2
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$1"
mkdir -p "$(dirname "$OUT")"
if [[ -e "$OUT" ]]; then
  echo "Refusing to overwrite existing backup: $OUT" >&2
  exit 1
fi

cd "$HERE"
docker compose --env-file .env -f docker-compose.yml exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$OUT"

test -s "$OUT"
echo "Backup created: $OUT"
echo "Protect and encrypt this file. No restore or deletion was performed."
