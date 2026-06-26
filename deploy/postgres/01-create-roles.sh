#!/bin/sh
set -eu

: "${APP_DB_PASSWORD:?APP_DB_PASSWORD is required}"
: "${MIGRATION_DB_PASSWORD:?MIGRATION_DB_PASSWORD is required}"
: "${BACKUP_DB_PASSWORD:?BACKUP_DB_PASSWORD is required}"

psql -v ON_ERROR_STOP=1 \
  --username "${POSTGRES_USER}" \
  --dbname "${POSTGRES_DB}" \
  --set=app_password="${APP_DB_PASSWORD}" \
  --set=migration_password="${MIGRATION_DB_PASSWORD}" \
  --set=backup_password="${BACKUP_DB_PASSWORD}" <<'EOSQL'
SELECT format('CREATE ROLE endoscan_app LOGIN PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'endoscan_app') \gexec
SELECT format('CREATE ROLE endoscan_migrator LOGIN PASSWORD %L', :'migration_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'endoscan_migrator') \gexec
SELECT format('CREATE ROLE endoscan_backup LOGIN PASSWORD %L', :'backup_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'endoscan_backup') \gexec

GRANT CONNECT ON DATABASE endoscan TO endoscan_app, endoscan_migrator, endoscan_backup;
GRANT USAGE ON SCHEMA public TO endoscan_app, endoscan_backup;
GRANT ALL ON SCHEMA public TO endoscan_migrator;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO endoscan_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO endoscan_app;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO endoscan_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE endoscan_migrator IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO endoscan_app;
ALTER DEFAULT PRIVILEGES FOR ROLE endoscan_migrator IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO endoscan_app;
ALTER DEFAULT PRIVILEGES FOR ROLE endoscan_migrator IN SCHEMA public
  GRANT SELECT ON TABLES TO endoscan_backup;
ALTER ROLE endoscan_app SET statement_timeout = '30s';
ALTER ROLE endoscan_app SET idle_in_transaction_session_timeout = '30s';
EOSQL
