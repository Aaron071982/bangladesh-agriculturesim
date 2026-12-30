#!/usr/bin/env bash
# Non-destructive restore verification test (PLAT-16).
# Verifies SHA-256 checksum, restores a PostgreSQL custom-format dump into an ephemeral
# scratch database, checks PostGIS, Alembic head, table row counts, and audit immutability,
# then drops the scratch database cleanly.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "ERROR: ${ENV_FILE} not found." >&2
  exit 1
fi

set -a
# shellcheck source=/dev/null
source "${ENV_FILE}"
set +a

BACKUP_DIR="${HOST_DATA_ROOT:-}/backups/postgres"
DUMP_PATH="${1:-}"
if [[ -z "${DUMP_PATH}" ]]; then
  DUMP_PATH="$(ls -t "${BACKUP_DIR}"/*.dump 2>/dev/null | head -n 1 || true)"
fi
if [[ -z "${DUMP_PATH}" || ! -f "${DUMP_PATH}" ]]; then
  echo "ERROR: No backup dump found. Run 'make backup' first or pass the .dump path." >&2
  exit 1
fi

SHA_PATH="${DUMP_PATH%.dump}.sha256"
MANIFEST_PATH="${DUMP_PATH%.dump}.manifest.json"

if [[ -f "${SHA_PATH}" ]]; then
  EXPECTED_SHA="$(awk '{print $1}' "${SHA_PATH}")"
  ACTUAL_SHA="$(shasum -a 256 "${DUMP_PATH}" | awk '{print $1}')"
  if [[ "${EXPECTED_SHA}" != "${ACTUAL_SHA}" ]]; then
    echo "ERROR: SHA-256 mismatch on ${DUMP_PATH}!" >&2
    exit 1
  fi
  echo "Checksum verified: ${ACTUAL_SHA}"
fi

SCRATCH_DB="${POSTGRES_DB}_restore_verify"
COMPOSE_CMD=(docker compose -f "${ROOT_DIR}/docker-compose.yml" exec -T db)

cleanup() {
  "${COMPOSE_CMD[@]}" psql -U "${POSTGRES_USER}" -d postgres -v ON_ERROR_STOP=1 \
    -c "DROP DATABASE IF EXISTS \"${SCRATCH_DB}\" WITH (FORCE);" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "Creating ephemeral restore-verification database '${SCRATCH_DB}' ..."
"${COMPOSE_CMD[@]}" psql -U "${POSTGRES_USER}" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS \"${SCRATCH_DB}\" WITH (FORCE);" \
  -c "CREATE DATABASE \"${SCRATCH_DB}\";" >/dev/null

echo "Restoring ${DUMP_PATH} into '${SCRATCH_DB}' ..."
"${COMPOSE_CMD[@]}" pg_restore -U "${POSTGRES_USER}" -d "${SCRATCH_DB}" --no-owner --no-acl < "${DUMP_PATH}"

RESTORED_JSON="$("${COMPOSE_CMD[@]}" psql -U "${POSTGRES_USER}" -d "${SCRATCH_DB}" -tAc "
  SELECT json_build_object(
    'postgis', postgis_lib_version(),
    'alembic_revision', (SELECT version_num FROM alembic_version LIMIT 1),
    'admin_units', (SELECT count(*) FROM admin_units),
    'datasets', (SELECT count(*) FROM datasets),
    'observations', (SELECT count(*) FROM observations),
    'forecasts', (SELECT count(*) FROM forecasts),
    'market_prices', (SELECT count(*) FROM market_prices),
    'water_balance_records', (SELECT count(*) FROM water_balance_records),
    'food_balance_records', (SELECT count(*) FROM food_balance_records),
    'scenarios', (SELECT count(*) FROM scenarios),
    'audit_events', (SELECT count(*) FROM audit_events)
  );
" | tr -d '\r')"

echo "Restored state: ${RESTORED_JSON}"

if [[ -f "${MANIFEST_PATH}" ]]; then
  python3 - "${MANIFEST_PATH}" "${RESTORED_JSON}" <<'PY'
import json, sys
expected = json.load(open(sys.argv[1], encoding="utf-8"))
actual = json.loads(sys.argv[2])
assert actual["alembic_revision"] == expected["alembic_revision"], (
    f"Alembic mismatch: {actual['alembic_revision']} != {expected['alembic_revision']}"
)
for tbl, count in expected["table_counts"].items():
    assert actual[tbl] == count, f"Row count mismatch on {tbl}: {actual[tbl]} != {count}"
print("Manifest row-count & revision parity check PASSED.")
PY
fi

# Verify audit_events immutability trigger survived restore
if "${COMPOSE_CMD[@]}" psql -U "${POSTGRES_USER}" -d "${SCRATCH_DB}" -v ON_ERROR_STOP=1 \
  -c "DELETE FROM audit_events WHERE id = (SELECT id FROM audit_events LIMIT 1);" >/dev/null 2>&1; then
  # Only fail if audit_events actually had rows
  ROW_COUNT="$("${COMPOSE_CMD[@]}" psql -U "${POSTGRES_USER}" -d "${SCRATCH_DB}" -tAc "SELECT count(*) FROM audit_events;")"
  if [[ "${ROW_COUNT}" -gt 0 ]]; then
    echo "ERROR: audit_events immutability trigger did not block DELETE after restore!" >&2
    exit 1
  fi
fi

echo "Restore verification PASSED cleanly (scratch DB will be dropped)."
