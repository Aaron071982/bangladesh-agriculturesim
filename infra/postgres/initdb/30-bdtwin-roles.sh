#!/bin/bash
# Runs once when the Postgres data volume is first initialised.
# Creates least-privilege login roles if their passwords are provided.
# Alembic migration b4e7c9a12f01 creates the NOLOGIN group roles and grants,
# and `bdtwin ensure-db-roles` (run by the migrate service) also handles
# existing volumes idempotently.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-SQL
	DO \$\$
	BEGIN
		IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bdtwin_owner') THEN
			CREATE ROLE bdtwin_owner NOLOGIN;
		END IF;
		IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bdtwin_ingest') THEN
			CREATE ROLE bdtwin_ingest NOLOGIN;
		END IF;
		IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bdtwin_api') THEN
			CREATE ROLE bdtwin_api NOLOGIN;
		END IF;
	END
	\$\$;
SQL

if [[ -n "${POSTGRES_API_PASSWORD:-}" ]]; then
  API_USER="${POSTGRES_API_USER:-bdtwin_api_user}"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v api_user="$API_USER" -v api_password="$POSTGRES_API_PASSWORD" <<-'SQL'
	SELECT format(
		'CREATE ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT PASSWORD %L',
		:'api_user', :'api_password'
	) WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'api_user') \gexec
	SELECT format('GRANT bdtwin_api TO %I', :'api_user') \gexec
SQL
fi

if [[ -n "${POSTGRES_INGEST_PASSWORD:-}" ]]; then
  INGEST_USER="${POSTGRES_INGEST_USER:-bdtwin_ingest_user}"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v ingest_user="$INGEST_USER" -v ingest_password="$POSTGRES_INGEST_PASSWORD" <<-'SQL'
	SELECT format(
		'CREATE ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT PASSWORD %L',
		:'ingest_user', :'ingest_password'
	) WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'ingest_user') \gexec
	SELECT format('GRANT bdtwin_ingest TO %I', :'ingest_user') \gexec
SQL
fi
