#!/bin/sh
set -eu
# Executed once by the official PostgreSQL entrypoint. Never echo secret values.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=app_password="$NIXVERT_APP_PASSWORD" <<'SQL'
CREATE ROLE nixvert_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT, CREATE ON DATABASE nixvert TO nixvert_app;
SQL
