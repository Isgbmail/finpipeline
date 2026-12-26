#!/bin/bash
set -euo pipefail

if [ "$DASHBOARD_DB_USER" = "$POSTGRES_USER" ]; then
  echo "DASHBOARD_DB_USER must be distinct from POSTGRES_USER" >&2
  exit 1
fi

export PGPASSWORD="$POSTGRES_PASSWORD"

psql \
  --host="$POSTGRES_HOST" \
  --port="$POSTGRES_PORT" \
  --username="$POSTGRES_USER" \
  --dbname="$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=dashboard_user="$DASHBOARD_DB_USER" \
  --set=dashboard_password="$DASHBOARD_DB_PASSWORD" \
  --set=postgres_user="$POSTGRES_USER" \
  --set=database_name="$POSTGRES_DB" <<'SQL'
SELECT format(
    'CREATE ROLE %I LOGIN PASSWORD %L',
    :'dashboard_user',
    :'dashboard_password'
)
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles WHERE rolname = :'dashboard_user'
)
\gexec

ALTER ROLE :"dashboard_user" PASSWORD :'dashboard_password';
GRANT CONNECT ON DATABASE :"database_name" TO :"dashboard_user";
CREATE SCHEMA IF NOT EXISTS gold;
GRANT USAGE ON SCHEMA marts TO :"dashboard_user";
GRANT SELECT ON ALL TABLES IN SCHEMA marts TO :"dashboard_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"postgres_user" IN SCHEMA marts
    GRANT SELECT ON TABLES TO :"dashboard_user";
GRANT USAGE ON SCHEMA gold TO :"dashboard_user";
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO :"dashboard_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"postgres_user" IN SCHEMA gold
    GRANT SELECT ON TABLES TO :"dashboard_user";
SQL
