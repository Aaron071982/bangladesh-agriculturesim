#!/usr/bin/env bash
# Local demo launch for the Bangladesh National Agricultural Digital Twin.
# Verifies the external data volume, starts required services without a forced
# image rebuild, and checks API + frontend readiness.
#
# Does not: rebuild production images, delete volumes, reset databases,
# download DEMs, modify terrain releases, or bind beyond 127.0.0.1.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

EXPECTED_UUID="EEE2F25F-3236-361A-B097-6FFF7AF72E97"
DATA_ROOT_DEFAULT="/Volumes/2TB/Bangladesh-Digital-Twin"

if [[ -f .env ]]; then
  # shellcheck disable=SC1091
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

HOST_DATA_ROOT="${HOST_DATA_ROOT:-$DATA_ROOT_DEFAULT}"
DATA_VOLUME_UUID="${DATA_VOLUME_UUID:-$EXPECTED_UUID}"
API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-3000}"

echo "== Demo preflight =="

if [[ ! -d "$HOST_DATA_ROOT" ]]; then
  echo "BLOCKED: data root missing: $HOST_DATA_ROOT"
  exit 1
fi

IDENTITY="$HOST_DATA_ROOT/.volume-identity.json"
if [[ ! -f "$IDENTITY" ]]; then
  echo "BLOCKED: missing $IDENTITY"
  exit 1
fi

FOUND_UUID="$(python3 - <<PY
import json
print(json.load(open("$IDENTITY"))["volume_uuid"])
PY
)"
if [[ "$FOUND_UUID" != "$EXPECTED_UUID" ]]; then
  echo "BLOCKED: volume UUID $FOUND_UUID does not match $EXPECTED_UUID"
  exit 1
fi
if [[ "$DATA_VOLUME_UUID" != "$EXPECTED_UUID" ]]; then
  echo "BLOCKED: .env DATA_VOLUME_UUID=$DATA_VOLUME_UUID does not match $EXPECTED_UUID"
  exit 1
fi

# macOS Volume UUID of the mount that holds the data root
MOUNT_UUID="$(diskutil info "$(dirname "$HOST_DATA_ROOT")" 2>/dev/null | awk -F': *' '/Volume UUID/{print $2; exit}')"
if [[ -n "$MOUNT_UUID" && "$MOUNT_UUID" != "$EXPECTED_UUID" ]]; then
  echo "BLOCKED: diskutil Volume UUID $MOUNT_UUID does not match $EXPECTED_UUID"
  exit 1
fi

INTERNAL_FREE_G="$(df -g / | awk 'NR==2{print $4}')"
EXTERNAL_FREE_G="$(df -g "$HOST_DATA_ROOT" | awk 'NR==2{print $4}')"
echo "Volume UUID OK ($EXPECTED_UUID)"
echo "Internal free: ${INTERNAL_FREE_G} GiB  External free: ${EXTERNAL_FREE_G} GiB"
if [[ "${INTERNAL_FREE_G:-0}" -lt 5 ]]; then
  echo "BLOCKED: internal free space under 5 GiB (unsafe)."
  exit 1
fi
if [[ "${INTERNAL_FREE_G:-0}" -lt 10 ]]; then
  echo "NOTE: internal free space under 10 GiB — skipping image rebuilds."
fi

# Host swap pressure check (macOS)
SWAP_LINE="$(sysctl -n vm.swapusage 2>/dev/null || true)"
if [[ -n "$SWAP_LINE" ]]; then
  echo "Swap: $SWAP_LINE"
  python3 - "$SWAP_LINE" "${DEMO_ALLOW_HIGH_SWAP:-0}" <<'PY'
import re, sys
line, allow = sys.argv[1], sys.argv[2]
m_tot = re.search(r"total\s*=\s*([0-9.]+)M", line)
m_used = re.search(r"used\s*=\s*([0-9.]+)M", line)
if m_tot and m_used:
    tot, used = float(m_tot.group(1)), float(m_used.group(1))
    ratio = (used / tot) if tot > 0 else 0.0
    if ratio >= 0.95 and allow != "1":
        print(f"BLOCKED: swap usage {ratio*100:.1f}% >= 95% (set DEMO_ALLOW_HIGH_SWAP=1 to override).")
        sys.exit(1)
    if ratio >= 0.75:
        print(f"WARN: swap usage {ratio*100:.1f}% >= 75% — close heavy apps before 3D/DEM work.")
PY
fi

echo
echo "== Starting services (no forced rebuild) =="
# Prefer already-running web-prod on :3000 to avoid a rebuild. Otherwise start the
# default Compose stack (dev web) without --build.
WEB_CONTAINER="$(docker compose ps -q web-prod 2>/dev/null || true)"
if [[ -n "$WEB_CONTAINER" ]]; then
  echo "Reusing running web-prod on 127.0.0.1:${WEB_PORT}"
  docker compose up -d --wait db redis minio migrate api
  docker compose --profile prod up -d --no-deps --wait web-prod
else
  docker compose up -d --wait
fi

echo
echo "== Readiness =="
READY_URL="http://127.0.0.1:${API_PORT}/api/v1/health/ready"
WEB_URL="http://127.0.0.1:${WEB_PORT}/"
WEB_HEALTH="http://127.0.0.1:${WEB_PORT}/healthz"

for _ in $(seq 1 30); do
  if curl -fsS "$READY_URL" >/tmp/bdtwin-ready.json 2>/dev/null; then
    break
  fi
  sleep 2
done
curl -fsS "$READY_URL" | python3 -m json.tool
curl -fsS -o /dev/null -w "frontend:%{http_code}\n" "$WEB_URL"
curl -fsS -o /dev/null -w "frontend_healthz:%{http_code}\n" "$WEB_HEALTH"

python3 - <<PY
import json
body = json.load(open("/tmp/bdtwin-ready.json"))
checks = {c["name"]: c["status"] for c in body["data"]["checks"]}
assert checks.get("data_volume") == "ok", checks
assert checks.get("database") == "ok", checks
assert checks.get("migrations") == "ok", checks
print("Preflight OK — database, migrations, data_volume all ready.")
print("Open the demo at $WEB_URL")
print("API docs (development): http://127.0.0.1:${API_PORT}/api/docs")
print("Map: http://127.0.0.1:${WEB_PORT}/map")
PY
if curl -fsS "$WEB_URL" | grep -Fq "Phase 2 — Engineering Validated"; then
  echo "Frontend banner OK: Phase 2 — Engineering Validated"
else
  echo "WARN: frontend banner did not match 'Phase 2 — Engineering Validated' (rebuild web-prod?)"
fi
