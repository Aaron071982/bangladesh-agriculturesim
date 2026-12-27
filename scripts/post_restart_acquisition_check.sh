#!/usr/bin/env bash
# Stage 2D-D Step 1F — post-restart acquisition readiness check (no download).
# Verifies HDD identity, free space, RAM/swap, CDSE credential presence (booleans),
# national catalogue row for N20_E092, trial show-config, and acquire preflight.
#
# Does not: download DEM, process terrain, bypass gates, print secrets, prune volumes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

EXPECTED_UUID="EEE2F25F-3236-361A-B097-6FFF7AF72E97"
DATA_ROOT_DEFAULT="/Volumes/2TB/Bangladesh-Digital-Twin"
CELL="N20_E092"
PRODUCT_ID="a5862ed5-2d5b-4b6a-bb80-b0520473c012"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

HOST_DATA_ROOT="${HOST_DATA_ROOT:-$DATA_ROOT_DEFAULT}"
DATA_VOLUME_UUID="${DATA_VOLUME_UUID:-$EXPECTED_UUID}"

echo "== Post-restart acquisition check =="
echo "Repo: $ROOT"
echo "Data: $HOST_DATA_ROOT"
echo "Cell: $CELL  product: $PRODUCT_ID"
echo

fail=0

if [[ ! -d "$HOST_DATA_ROOT" ]]; then
  echo "FAIL: data root missing: $HOST_DATA_ROOT"
  exit 1
fi

IDENTITY="$HOST_DATA_ROOT/.volume-identity.json"
FOUND_UUID="$(python3 -c "import json; print(json.load(open('$IDENTITY'))['volume_uuid'])")"
MOUNT_UUID="$(diskutil info /Volumes/2TB 2>/dev/null | awk -F': *' '/Volume UUID/{print $2; exit}')"
echo "Volume identity: $FOUND_UUID"
echo "diskutil UUID:   ${MOUNT_UUID:-unknown}"
if [[ "$FOUND_UUID" != "$EXPECTED_UUID" || "$DATA_VOLUME_UUID" != "$EXPECTED_UUID" ]]; then
  echo "FAIL: volume UUID mismatch"
  fail=1
else
  echo "PASS: external HDD identity"
fi

echo
echo "== Storage =="
df -h / "$HOST_DATA_ROOT" | awk 'NR==1 || /\/$/ || /2TB|Bangladesh/'
INTERNAL_FREE_G="$(df -g / | awk 'NR==2{print $4}')"
EXTERNAL_FREE_G="$(df -g "$HOST_DATA_ROOT" | awk 'NR==2{print $4}')"
echo "Internal free GiB: $INTERNAL_FREE_G  External free GiB: $EXTERNAL_FREE_G"
if [[ "${INTERNAL_FREE_G:-0}" -lt 5 ]]; then
  echo "FAIL: internal free < 5 GiB hard floor"
  fail=1
fi

echo
echo "== Memory / swap =="
sysctl -n hw.memsize | awk '{printf "RAM total bytes: %d (%.1f GiB)\n", $1, $1/1024/1024/1024}'
sysctl -n vm.swapusage

echo
echo "== Catalogue / Bandarban release (existence only) =="
test -f "$HOST_DATA_ROOT/raw/copernicus-dem-glo30/catalogue/national_inventory_2024_1.json" \
  && echo "PASS: national catalogue present" || { echo "FAIL: national catalogue missing"; fail=1; }
test -f "$HOST_DATA_ROOT/processed/terrain/releases/bandarban-2024-1-v2/layer.json" \
  && echo "PASS: bandarban-2024-1-v2 present (immutable)" || echo "WARN: Bandarban layer.json missing"
test -f "$HOST_DATA_ROOT/raw/copernicus-dem-glo30/tiles/${CELL}.zip" \
  && echo "NOTE: ${CELL}.zip already on disk" || echo "NOTE: ${CELL}.zip not yet acquired (expected)"

echo
echo "== CDSE credentials (presence only; values never printed) =="
export DATABASE_URL="postgresql+psycopg://${POSTGRES_USER:?}:${POSTGRES_PASSWORD:?}@127.0.0.1:${POSTGRES_PORT:?}/${POSTGRES_DB:?}"
cd "$ROOT/services/api"
PYTHONPATH=. .venv/bin/python -m app.cli terrain credentials

echo
echo "== Trial show-config =="
CFG_JSON="$(PYTHONPATH=. .venv/bin/python -m app.cli terrain show-config --cell "$CELL")"
if python3 -c '
import json,sys
d=json.loads(sys.argv[1])
want="a5862ed5-2d5b-4b6a-bb80-b0520473c012"
ok = d.get("product_ids")==[want] and d.get("edition")=="2024_1" and d.get("auto_publish") is False
print("product_ids", d.get("product_ids"))
print("edition", d.get("edition"))
print("release_prefix", d.get("release_prefix"))
print("auto_publish", d.get("auto_publish"))
print("PASS: trial config" if ok else "FAIL: trial config mismatch")
sys.exit(0 if ok else 1)
' "$CFG_JSON"; then
  :
else
  fail=1
fi

echo
echo "== Acquisition preflight (hard gates; no download) =="
set +e
PYTHONPATH=. .venv/bin/python -m app.cli terrain preflight --cell "$CELL" --operation acquire
acq_rc=$?
set -e
if [[ $acq_rc -eq 0 ]]; then
  echo "PASS: acquisition preflight status is not BLOCKED"
else
  echo "FAIL: acquisition preflight exit $acq_rc (BLOCKED or error)"
  fail=1
fi

echo
echo "== Processing note =="
echo "Acquisition clearance is NOT processing clearance."
echo "Peak DEM RAM remains UNKNOWN. Do not pass --limited-trial-approved unless"
echo "the operator explicitly records that decision in a later step."

echo
if [[ $fail -eq 0 ]]; then
  echo "OVERALL: acquisition gates look clear. Operator may proceed to acquire only."
  exit 0
fi
echo "OVERALL: NOT READY for acquisition. Resolve blockers above, then re-run this script."
exit 2
