#!/usr/bin/env bash
# Restore a backup made by backup.sh. This REPLACES the database and adds back the uploaded files:
#   ICD_CONFIRM_RESTORE=yes tools/ops/restore.sh /srv/icd-backups/icd-20260101T000000Z
# Ends with a check of the audit trail, against the backup's checkpoint when it has one.
set -euo pipefail
source="${1:?usage: restore.sh BACKUP_DIRECTORY}"
[ "${ICD_CONFIRM_RESTORE:-}" = yes ] || { echo "refused: this replaces the current data; set ICD_CONFIRM_RESTORE=yes" >&2; exit 2; }
(cd "$source" && sha256sum --check --quiet SHA256SUMS)
docker compose stop web worker worker-ai api
docker compose up -d --wait db
# One new, empty database: nothing of the old one can be left between the restored rows.
docker compose exec -T db sh -c 'dropdb --force -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T db sh -c 'pg_restore --exit-on-error --single-transaction --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$source/database.dump"
docker compose run --rm -T migrate          # newer migrations, and the application's rights
docker compose run --rm -T --no-deps migrate tar -C /data/uploads -xf - < "$source/uploads.tar"
docker compose up -d --wait
if [ -s "$source/audit-checkpoint.json" ]; then
  docker compose exec -T -e ICD_AUDIT_KEY api sh -c 'cat > /tmp/checkpoint.json && python -m app.audit verify --checkpoint /tmp/checkpoint.json' < "$source/audit-checkpoint.json"
else
  docker compose exec -T api python -m app.audit verify
fi
