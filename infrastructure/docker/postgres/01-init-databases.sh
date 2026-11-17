#!/bin/bash
set -e

create_database_and_user() {
    local database="$1"
    local username="$2"
    local password="$3"

    psql --username "$POSTGRES_USER" --dbname postgres \
        --set=db_name="$database" \
        --set=db_user="$username" \
        --set=db_password="$password" <<'SQL'
SELECT format('CREATE USER %I WITH PASSWORD %L', :'db_user', :'db_password')
WHERE NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = :'db_user')
\gexec

SELECT format('CREATE DATABASE %I OWNER %I', :'db_name', :'db_user')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'db_name')
\gexec
SQL
}

create_database_and_user auth_db auth_user "$AUTH_DB_PASSWORD"
create_database_and_user issue_db issue_user "$ISSUE_DB_PASSWORD"
create_database_and_user activity_db activity_user "$ACTIVITY_DB_PASSWORD"
create_database_and_user notify_db notify_user "$NOTIFY_DB_PASSWORD"
