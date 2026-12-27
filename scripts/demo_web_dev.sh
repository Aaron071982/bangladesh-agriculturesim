#!/usr/bin/env bash
# Serve the current apps/web source with Next.js on the host while reusing the
# existing Compose API stack. Avoids a production web image rebuild.
#
# Does not: rebuild images, download DEMs, modify terrain, delete volumes,
# reset the database, or replace `make demo-up`.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

EXPECTED_UUID="EEE2F25F-3236-361A-B097-6FFF7AF72E97"
DATA_ROOT_DEFAULT="/Volumes/2TB/Bangladesh-Digital-Twin"
PID_FILE="${ROOT}/.demo-web-dev.pid"
LOG_FILE="${ROOT}/.demo-web-dev.log"
MAX_SWAP_RATIO="${DEMO_WEB_DEV_MAX_SWAP_RATIO:-0.90}"
MIN_INTERNAL_FREE_G="${DEMO_WEB_DEV_MIN_INTERNAL_FREE_G:-5}"
MIN_AVAIL_RAM_MIB="${DEMO_WEB_DEV_MIN_AVAIL_RAM_MIB:-400}"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

HOST_DATA_ROOT="${HOST_DATA_ROOT:-$DATA_ROOT_DEFAULT}"
DATA_VOLUME_UUID="${DATA_VOLUME_UUID:-$EXPECTED_UUID}"
API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-3000}"

measure_resources() {
  python3 - <<'PY'
import re, subprocess
from pathlib import Path

def df_free_g(path: str) -> float:
    out = subprocess.check_output(["df", "-g", path], text=True).splitlines()[1]
    return float(out.split()[3])

def swap():
    try:
        raw = subprocess.check_output(["sysctl", "-n", "vm.swapusage"], text=True)
    except Exception:
        return None, None, None
    total = used = None
    mt = re.search(r"total\s*=\s*([\d.]+)M", raw)
    mu = re.search(r"used\s*=\s*([\d.]+)M", raw)
    if mt:
        total = float(mt.group(1))
    if mu:
        used = float(mu.group(1))
    ratio = (used / total) if total and used is not None else None
    return total, used, ratio

def avail_ram_mib():
    page = int(subprocess.check_output(["pagesize"], text=True))
    out = subprocess.check_output(["vm_stat"], text=True)
    free = speculative = inactive = purgeable = 0
    for line in out.splitlines():
        if line.startswith("Pages free:"):
            free = int(line.split(":")[1].strip().rstrip("."))
        elif line.startswith("Pages speculative:"):
            speculative = int(line.split(":")[1].strip().rstrip("."))
        elif line.startswith("Pages inactive:"):
            inactive = int(line.split(":")[1].strip().rstrip("."))
        elif line.startswith("Pages purgeable:"):
            purgeable = int(line.split(":")[1].strip().rstrip("."))
    return ((free + speculative + inactive + purgeable) * page) / (1024 * 1024)

total, used, ratio = swap()
print(f"internal_free_g={df_free_g('/')}")
print(f"external_free_g={df_free_g('/Volumes/2TB')}")
print(f"swap_total_m={total if total is not None else 'unknown'}")
print(f"swap_used_m={used if used is not None else 'unknown'}")
print(f"swap_ratio={ratio if ratio is not None else 'unknown'}")
print(f"avail_ram_mib={avail_ram_mib():.1f}")
PY
}

echo "== Demo web-dev preflight =="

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
if [[ "$FOUND_UUID" != "$EXPECTED_UUID" || "$DATA_VOLUME_UUID" != "$EXPECTED_UUID" ]]; then
  echo "BLOCKED: volume UUID mismatch (found=$FOUND_UUID env=$DATA_VOLUME_UUID expected=$EXPECTED_UUID)"
  exit 1
fi
MOUNT_UUID="$(diskutil info "$(dirname "$HOST_DATA_ROOT")" 2>/dev/null | awk -F': *' '/Volume UUID/{print $2; exit}')"
if [[ -n "$MOUNT_UUID" && "$MOUNT_UUID" != "$EXPECTED_UUID" ]]; then
  echo "BLOCKED: diskutil Volume UUID $MOUNT_UUID does not match $EXPECTED_UUID"
  exit 1
fi
echo "Volume UUID OK ($EXPECTED_UUID)"

echo
echo "== Resources (before) =="
BEFORE="$(measure_resources)"
echo "$BEFORE"

if [[ -f "$PID_FILE" ]]; then
  OLD_PID="$(cat "$PID_FILE")"
  if kill -0 "$OLD_PID" 2>/dev/null; then
    echo "Already running host Next.js (pid $OLD_PID). Open http://127.0.0.1:${WEB_PORT}/"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

echo
echo "== Ensuring backend services (no rebuild) =="
docker compose up -d --wait db redis minio migrate api

# Free host port 3000 without rebuilding. Prefer stopping the outdated prod image.
if docker compose --profile prod ps -q web-prod 2>/dev/null | grep -q .; then
  echo "Stopping web-prod so host Next.js can bind :${WEB_PORT} (no rebuild)."
  docker compose --profile prod stop web-prod
fi
if docker compose ps -q web 2>/dev/null | grep -q .; then
  echo "Stopping compose web service to avoid port conflict."
  docker compose stop web
fi

if lsof -nP -iTCP:"${WEB_PORT}" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "BLOCKED: something still listens on 127.0.0.1:${WEB_PORT}"
  lsof -nP -iTCP:"${WEB_PORT}" -sTCP:LISTEN || true
  exit 1
fi

echo
echo "== Resources (after freeing web containers) =="
AFTER_STOP="$(measure_resources)"
echo "$AFTER_STOP"

INTERNAL_FREE_G="$(echo "$AFTER_STOP" | awk -F= '/internal_free_g/{print $2}')"
SWAP_RATIO="$(echo "$AFTER_STOP" | awk -F= '/swap_ratio/{print $2}')"
AVAIL_RAM="$(echo "$AFTER_STOP" | awk -F= '/avail_ram_mib/{print $2}')"

python3 - <<PY
internal = float("$INTERNAL_FREE_G")
swap_ratio = None if "$SWAP_RATIO" == "unknown" else float("$SWAP_RATIO")
avail = float("$AVAIL_RAM")
min_internal = float("$MIN_INTERNAL_FREE_G")
max_swap = float("$MAX_SWAP_RATIO")
min_ram = float("$MIN_AVAIL_RAM_MIB")
errors = []
if internal < min_internal:
    errors.append(f"internal free {internal} GiB < {min_internal} GiB")
if swap_ratio is not None and swap_ratio > max_swap:
    errors.append(f"swap ratio {swap_ratio:.2f} > {max_swap:.2f}")
if avail < min_ram:
    errors.append(f"available RAM {avail:.0f} MiB < {min_ram:.0f} MiB")
if errors:
    print("BLOCKED: unsafe to start host Next.js:")
    for e in errors:
        print(" -", e)
    raise SystemExit(2)
print("Resource gate: PASS (conservative host Next.js thresholds)")
PY

if [[ ! -d apps/web/node_modules/next ]]; then
  echo "BLOCKED: apps/web/node_modules missing. Run npm ci in apps/web when resources allow."
  exit 1
fi

echo
echo "== Starting host Next.js (source tree) =="
cd apps/web
: >"$LOG_FILE"
# Refresh Cesium static assets once (local copy; no network).
node scripts/copy-cesium.mjs >>"$LOG_FILE" 2>&1
# Detach into a new session (portable; macOS has no setsid) so Next survives
# the launcher exiting. Bind 127.0.0.1 only. Prefer webpack for lower peak churn.
DEMO_WEB_ROOT="$ROOT" \
DEMO_WEB_LOG="$LOG_FILE" \
DEMO_WEB_PID_FILE="$PID_FILE" \
DEMO_WEB_API_PORT="$API_PORT" \
DEMO_WEB_PORT="$WEB_PORT" \
python3 - <<'PY'
import os
import subprocess
from pathlib import Path

root = Path(os.environ["DEMO_WEB_ROOT"])
web = root / "apps" / "web"
log = Path(os.environ["DEMO_WEB_LOG"])
pid_file = Path(os.environ["DEMO_WEB_PID_FILE"])
api_port = os.environ["DEMO_WEB_API_PORT"]
web_port = os.environ["DEMO_WEB_PORT"]
env = os.environ.copy()
env["API_INTERNAL_URL"] = f"http://127.0.0.1:{api_port}"
env["INTERNAL_ACCESS_TOKEN"] = os.environ.get("INTERNAL_ACCESS_TOKEN", "")
env["NEXT_TELEMETRY_DISABLED"] = "1"
# Turbopack compiled the Phase 2 shell under lower peak heap than webpack on this
# machine. Cap remains conservative relative to available RAM.
env["NODE_OPTIONS"] = os.environ.get("NODE_OPTIONS", "--max-old-space-size=1536")
cmd = [
    str(web / "node_modules" / ".bin" / "next"),
    "dev",
    "--hostname",
    "127.0.0.1",
    "--port",
    web_port,
    "--turbopack",
]
with log.open("a", encoding="utf-8") as handle:
    proc = subprocess.Popen(
        cmd,
        cwd=str(web),
        env=env,
        stdout=handle,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
pid_file.write_text(f"{proc.pid}\n", encoding="utf-8")
print(proc.pid)
PY
cd "$ROOT"

echo "PID $(cat "$PID_FILE")  log $LOG_FILE"
sleep 2
if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "BLOCKED: Next.js failed to stay running after start. Log:"
  tail -n 50 "$LOG_FILE" || true
  rm -f "$PID_FILE"
  exit 1
fi

echo
echo "== Waiting for frontend =="
READY=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${WEB_PORT}/healthz" >/dev/null 2>&1; then
    READY=1
    break
  fi
  # Abort early if the process died
  if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "BLOCKED: Next.js process exited. Tail of log:"
    tail -n 40 "$LOG_FILE" || true
    rm -f "$PID_FILE"
    exit 1
  fi
  sleep 2
done
if [[ "$READY" != "1" ]]; then
  echo "BLOCKED: frontend did not become ready. Stopping."
  ./scripts/demo_web_dev_down.sh || true
  exit 1
fi

BODY=""
for _ in $(seq 1 30); do
  if BODY="$(curl -fsS --max-time 30 "http://127.0.0.1:${WEB_PORT}/" 2>/dev/null)"; then
    break
  fi
  if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "BLOCKED: Next.js died while compiling /. Log:"
    tail -n 60 "$LOG_FILE" || true
    rm -f "$PID_FILE"
    exit 1
  fi
  sleep 2
done
if [[ -z "$BODY" ]]; then
  echo "BLOCKED: could not fetch / for banner verification. Log:"
  tail -n 60 "$LOG_FILE" || true
  ./scripts/demo_web_dev_down.sh || true
  exit 1
fi
if ! grep -q "Phase 2 — Engineering Validated" <<<"$BODY"; then
  echo "BLOCKED: Phase 2 banner not found in HTML. Stopping."
  ./scripts/demo_web_dev_down.sh || true
  exit 1
fi
if grep -q "Phase 1 prototype" <<<"$BODY"; then
  echo "BLOCKED: stale Phase 1 prototype text still present. Stopping."
  ./scripts/demo_web_dev_down.sh || true
  exit 1
fi

curl -fsS "http://127.0.0.1:${API_PORT}/api/v1/health/ready" | python3 -m json.tool >/tmp/bdtwin-ready-webdev.json
python3 - <<PY
import json
body = json.load(open("/tmp/bdtwin-ready-webdev.json"))
checks = {c["name"]: c["status"] for c in body["data"]["checks"]}
assert checks.get("data_volume") == "ok", checks
assert checks.get("database") == "ok", checks
print("API data_volume:", checks["data_volume"])
PY

echo
echo "== Resources (after Next.js ready) =="
measure_resources

FRONT_RSS="$(ps -o rss= -p "$(cat "$PID_FILE")" | awk '{print $1/1024}')"
API_RSS="$(docker stats --no-stream --format '{{.MemUsage}}' bdtwin-api-1 2>/dev/null | awk '{print $1}')"
echo "frontend_rss_mib=${FRONT_RSS:-unknown}"
echo "api_container_mem=${API_RSS:-unknown}"

echo
echo "OK — host Next.js serving current source"
echo "Open http://127.0.0.1:${WEB_PORT}/map"
echo "Banner check: Phase 2 — Engineering Validated"
echo "Stop with: make demo-web-dev-down"
