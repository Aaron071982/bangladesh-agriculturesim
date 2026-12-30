#!/usr/bin/env bash
# Checksummed PostgreSQL backup to the verified external data volume (PLAT-16).
# Writes a compressed custom-format dump (.dump), SHA-256 checksum (.sha256),
# and JSON manifest (.manifest.json). Never writes backups to internal disk.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "ERROR: ${ENV_FILE} not found. Run 'make env' first." >&2
  exit 1
fi

set -a
# shellcheck source=/dev/null
source "${ENV_FILE}"
set +a

DATA_ROOT="${HOST_DATA_ROOT:-}"
if [[ -z "${DATA_ROOT}" || ! -d "${DATA_ROOT}" ]]; then
  echo "ERROR: HOST_DATA_ROOT (${DATA_ROOT:-unset}) does not exist. Mount the external data volume first." >&2
  exit 1
fi

if [[ -n "${DATA_VOLUME_UUID:-}" && -f "${DATA_ROOT}/.volume-identity.json" ]]; then
  FOUND_UUID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("volume_uuid",""))' "${DATA_ROOT}/.volume-identity.json")"
  if [[ "${FOUND_UUID}" != "${DATA_VOLUME_UUID}" ]]; then
    echo "ERROR: Volume UUID mismatch (expected ${DATA_VOLUME_UUID}, found ${FOUND_UUID}). Refusing backup." >&2
    exit 1
  fi
fi

BACKUP_DIR="${DATA_ROOT}/backups/postgres"
mkdir -p "${BACKUP_DIR}"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BASE_NAME="bdtwin_${POSTGRES_DB}_${STAMP}"
DUMP_PATH="${BACKUP_DIR}/${BASE_NAME}.dump"
SHA_PATH="${BACKUP_DIR}/${BASE_NAME}.sha256"
MANIFEST_PATH="${BACKUP_DIR}/${BASE_NAME}.manifest.json"

echo "Backing up PostgreSQL database '${POSTGRES_DB}' to ${DUMP_PATH} ..."
docker compose -f "${ROOT_DIR}/docker-compose.yml" exec -T db \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -Fc --no-owner --no-acl > "${DUMP_PATH}"

if [[ ! -s "${DUMP_PATH}" ]]; then
  echo "ERROR: Backup file is empty." >&2
  rm -f "${DUMP_PATH}"
  exit 1
fi

SHA256="$(shasum -a 256 "${DUMP_PATH}" | awk '{print $1}')"
echo "${SHA256}  ${BASE_NAME}.dump" > "${SHA_PATH}"

BYTES="$(wc -c < "${DUMP_PATH}" | tr -d ' ')"
ALEMBIC_REV="$(docker compose -f "${ROOT_DIR}/docker-compose.yml" exec -T db \
  psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -tAc "SELECT version_num FROM alembic_version LIMIT 1;" | tr -d '[:space:]')"
ROW_COUNTS_JSON="$(docker compose -f "${ROOT_DIR}/docker-compose.yml" exec -T db \
  psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -tAc "
    SELECT json_build_object(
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

python3 - "${MANIFEST_PATH}" "${BASE_NAME}.dump" "${SHA256}" "${BYTES}" "${ALEMBIC_REV}" "${ROW_COUNTS_JSON}" "${STAMP}" <<'PY'
import json, sys
manifest_path, filename, sha256, size_bytes, alembic_rev, counts_raw, stamp = sys.argv[1:]
manifest = {
    "created_at_utc": stamp,
    "archive_filename": filename,
    "sha256": sha256,
    "size_bytes": int(size_bytes),
    "alembic_revision": alembic_rev,
    "table_counts": json.loads(counts_raw),
}
with open(manifest_path, "w", encoding="utf-8") as fh:
    json.dump(manifest, fh, indent=2, sort_keys=True)
    fh.write("\n")
PY

echo "Backup complete:"
echo "  Archive:  ${DUMP_PATH} (${BYTES} bytes)"
echo "  SHA-256:  ${SHA256}"
echo "  Manifest: ${MANIFEST_PATH}"
