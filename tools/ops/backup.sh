#!/usr/bin/env bash
# Back up the database and the uploaded files into one folder. Run from the repository root:
#   tools/ops/backup.sh /srv/icd-backups
# Set ICD_AUDIT_KEY to add a signed audit checkpoint. Copy the folder to another machine: it holds
# unmasked log data and password hashes, so protect it like the server itself.
set -euo pipefail
umask 077
target="${1:?usage: backup.sh DIRECTORY}/icd-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$target"
# The checkpoint first: an audit record written meanwhile is then only in the dump, which verifies.
# The other way round, the checkpoint would name a record that the dump does not hold.
if [ -n "${ICD_AUDIT_KEY:-}" ]; then
  docker compose exec -T -e ICD_AUDIT_KEY api sh -c 'python -m app.audit checkpoint --out /tmp/checkpoint >&2 && cat /tmp/checkpoint/* && rm -r /tmp/checkpoint' > "$target/audit-checkpoint.json"
else
  echo "note: ICD_AUDIT_KEY is not set, so there is no audit checkpoint in this backup" >&2
fi
# The database before the files: a file uploaded in between is then an extra file, never a missing one.
docker compose exec -T db sh -c 'pg_dump --format=custom --no-owner --no-privileges -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$target/database.dump"
docker compose exec -T api tar -C /data/uploads -cf - . > "$target/uploads.tar"
git rev-parse HEAD > "$target/version.txt" 2>/dev/null || true
(cd "$target" && sha256sum -- * > SHA256SUMS)
echo "$target"
