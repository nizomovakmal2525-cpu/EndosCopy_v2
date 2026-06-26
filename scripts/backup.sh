#!/bin/sh
set -eu

: "${POSTGRES_HOST:=postgres}"
: "${POSTGRES_DB:?}"
: "${BACKUP_DB_USER:=endoscan_backup}"
: "${BACKUP_DB_PASSWORD:?}"
: "${BACKUP_DIR:=/backups}"
: "${MINIO_ALIAS:=local}"
: "${MINIO_BUCKET:=endoscan-private}"
: "${AGE_RECIPIENT:?AGE_RECIPIENT is required}"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
workdir="$(mktemp -d)"
archive="${BACKUP_DIR}/endoscan-${stamp}.tar.gz.age"
trap 'rm -rf "${workdir}"' EXIT INT TERM
mkdir -p "${workdir}/payload/minio" "${BACKUP_DIR}"

PGPASSWORD="${BACKUP_DB_PASSWORD}" pg_dump \
  -h "${POSTGRES_HOST}" \
  -U "${BACKUP_DB_USER}" \
  -Fc \
  "${POSTGRES_DB}" > "${workdir}/payload/postgres.dump"
mc mirror "${MINIO_ALIAS}/${MINIO_BUCKET}" "${workdir}/payload/minio"
(
  cd "${workdir}/payload"
  find . -type f -exec sha256sum {} \; > SHA256SUMS
  tar -czf - .
) | age -r "${AGE_RECIPIENT}" -o "${archive}"
sha256sum "${archive}" > "${archive}.sha256"
echo "Encrypted backup created at ${archive}"
