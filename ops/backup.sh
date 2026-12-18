#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups; chmod 700 backups
stamp=$(date -u +%Y%m%dT%H%M%SZ)
umask 077
docker compose exec -T db pg_dump -U eip -d eip -Fc > "backups/db-$stamp.dump.tmp"
mv "backups/db-$stamp.dump.tmp" "backups/db-$stamp.dump"
docker compose exec -T app tar -czf - -C /data . > "backups/files-$stamp.tar.gz"
find backups -type f \( -name '*.dump' -o -name '*.tar.gz' \) -mtime +14 -delete
