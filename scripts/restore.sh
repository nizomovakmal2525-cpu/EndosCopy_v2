#!/bin/sh
set -eu

: "${1:?Usage: restore.sh ENCRYPTED_BACKUP.age}"
: "${POSTGRES_HOST:=postgres}"
: "${POSTGRES_DB:?}"
: "${MIGRATION_DB_USER:=endoscan_migrator}"
: "${MIGRATION_DB_PASSWORD:?}"
: "${MINIO_ALIAS:=local}"
: "${MINIO_BUCKET:=endoscan-private}"
: "${AGE_IDENTITY_FILE:?AGE_IDENTITY_FILE is required}"

archive="$1"
workdir="$(mktemp -d)"
trap 'rm -rf "${workdir}"' EXIT INT TERM

sha256sum -c "${archive}.sha256"
age -d -i "${AGE_IDENTITY_FILE}" "${archive}" | tar -xzf - -C "${workdir}"
(
  cd "${workdir}"
  sha256sum -c SHA256SUMS
)
PGPASSWORD="${MIGRATION_DB_PASSWORD}" pg_restore \
  --clean \
  --if-exists \
  -h "${POSTGRES_HOST}" \
  -U "${MIGRATION_DB_USER}" \
  -d "${POSTGRES_DB}" \
  "${workdir}/postgres.dump"
mc mirror --overwrite "${workdir}/minio" "${MINIO_ALIAS}/${MINIO_BUCKET}"
echo "Restore completed and checksums verified from ${archive}"
