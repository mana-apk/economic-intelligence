#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# == 2 ]] || { echo 'Usage: ops/restore.sh backups/db-...dump backups/files-...tar.gz'; exit 1; }
echo 'WARNING: overwrites current database and reports. Type RESTORE to continue:'
read -r answer; [[ "$answer" == RESTORE ]]
docker compose stop app
docker compose exec -T db pg_restore -U eip -d eip --clean --if-exists --exit-on-error < "$1"
docker compose run --rm --no-deps -T app tar -xzf - -C /data < "$2"
docker compose up -d app
