# Backup and Restore

Backups are encrypted before leaving the temporary working directory.

## Backup

Required variables:

- `POSTGRES_DB`
- `BACKUP_DB_PASSWORD`
- `AGE_RECIPIENT`
- `MINIO_ALIAS`
- `MINIO_BUCKET`

Run from the operations container or a trusted host with `pg_dump`, `mc` and `age`:

```sh
scripts/backup.sh
```

Output:

- `endoscan-YYYYMMDDTHHMMSSZ.tar.gz.age`
- `endoscan-YYYYMMDDTHHMMSSZ.tar.gz.age.sha256`

The plaintext PostgreSQL dump and MinIO mirror are kept only in a temporary directory
and removed by the script trap.

## Restore

Required variables:

- `POSTGRES_DB`
- `MIGRATION_DB_PASSWORD`
- `AGE_IDENTITY_FILE`
- `MINIO_ALIAS`
- `MINIO_BUCKET`

```sh
scripts/restore.sh /backups/endoscan-YYYYMMDDTHHMMSSZ.tar.gz.age
```

Restore order:

1. Stop backend writes and Celery workers.
2. Verify encrypted archive SHA-256.
3. Decrypt with the age identity key.
4. Verify internal file checksums.
5. Restore PostgreSQL with the migration role.
6. Mirror MinIO objects back.
7. Run Alembic migrations.
8. Start services and verify `/health/full`.
9. Test login, tenant isolation and sample image retrieval.

Run a restore drill monthly. Current target RPO is 24 hours; initial target RTO is 4 hours.
