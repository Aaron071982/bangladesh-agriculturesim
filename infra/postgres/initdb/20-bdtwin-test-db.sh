#!/bin/bash
# Runs once, when the Postgres data volume is first initialised.
# Creates a separate "<POSTGRES_DB>_test" database (with PostGIS) for integration tests.
# Schema objects are created by Alembic migrations, not here.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-SQL
	CREATE EXTENSION IF NOT EXISTS postgis;
	CREATE DATABASE "${POSTGRES_DB}_test";
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "${POSTGRES_DB}_test" \
  -c "CREATE EXTENSION IF NOT EXISTS postgis;"
