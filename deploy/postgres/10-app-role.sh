#!/bin/sh
# Creates the application role. It is NOT a superuser and has NOBYPASSRLS,
# so PostgreSQL Row-Level Security applies to every query the API makes.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'EOSQL'
\getenv app_password MEDSHIELD_DB_PASSWORD
\getenv db_name POSTGRES_DB
CREATE ROLE medshield_app LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
GRANT CONNECT ON DATABASE :"db_name" TO medshield_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO medshield_app;
EOSQL
