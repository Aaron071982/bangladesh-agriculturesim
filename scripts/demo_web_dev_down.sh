#!/usr/bin/env bash
# Stop the host Next.js process started by scripts/demo_web_dev.sh.
# Does not stop API/db/redis/minio. Does not restart web-prod.
# Does not delete volumes, datasets, or caches.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PID_FILE="${ROOT}/.demo-web-dev.pid"
WEB_PORT="${WEB_PORT:-3000}"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi
WEB_PORT="${WEB_PORT:-3000}"

stop_tree() {
  local pid="$1"
  if ! kill -0 "$pid" 2>/dev/null; then
    return 0
  fi
  # Next.js spawns children; stop the process group when possible.
  local pgid
  pgid="$(ps -o pgid= -p "$pid" | tr -d ' ')"
  if [[ -n "$pgid" && "$pgid" != "1" ]]; then
    kill -TERM "-$pgid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  else
    kill -TERM "$pid" 2>/dev/null || true
  fi
  for _ in $(seq 1 20); do
    if ! kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
    sleep 0.5
  done
  kill -KILL "$pid" 2>/dev/null || true
}

if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE")"
  echo "Stopping host Next.js pid $PID"
  stop_tree "$PID"
  rm -f "$PID_FILE"
else
  echo "No $PID_FILE — looking for next on :${WEB_PORT}"
fi

# Catch orphaned next/node listeners on the demo port (host only).
while read -r pid; do
  [[ -z "$pid" ]] && continue
  cmd="$(ps -o comm= -p "$pid" 2>/dev/null || true)"
  case "$cmd" in
    node|next|*node*)
      echo "Stopping leftover listener pid $pid ($cmd)"
      stop_tree "$pid"
      ;;
  esac
done < <(lsof -nP -iTCP:"${WEB_PORT}" -sTCP:LISTEN -t 2>/dev/null || true)

echo "Host frontend stopped. Backend Compose services were left running."
echo "To stop everything: make down"
echo "To restore the previous production web image (outdated banner):"
echo "  docker compose --profile prod up -d --no-deps --wait web-prod"
