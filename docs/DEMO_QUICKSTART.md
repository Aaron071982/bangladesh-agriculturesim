# Demo quick start

Local demonstration only. Public hosting is not authorized.

## Recommended local launch (current source frontend)

The Compose `web-prod` image can lag behind `apps/web` source (it previously showed
“Phase 1 prototype”). To demo the **current** UI without a production image rebuild:

```bash
make demo-web-dev
```

That runs `scripts/demo_web_dev.sh`. It:

1. Verifies the external HDD Volume UUID `EEE2F25F-3236-361A-B097-6FFF7AF72E97`
   (same fail-closed checks as `demo-up`; no internal data-root fallback).
2. Ensures existing API / db / redis / minio are up **without** rebuilding images.
3. Stops outdated `web-prod` only if it holds port 3000.
4. Applies a conservative host resource gate (swap / free disk / available RAM).
5. Starts host Next.js from `apps/web` against `API_INTERNAL_URL=http://127.0.0.1:8000`.
6. Confirms the banner text **Phase 2 — Engineering Validated**.

Stop the host frontend (leaves the API stack running):

```bash
make demo-web-dev-down
```

Confirm the correct frontend version:

```bash
curl -fsS http://127.0.0.1:3000/ | grep -F 'Phase 2 — Engineering Validated'
# must not match: Phase 1 prototype
```

## Existing stack launch (unchanged)

`make demo-up` remains available and was **not** replaced. It still verifies the HDD and
starts Compose without a forced rebuild. If `web-prod` is already running it may keep
serving the older production image.

```bash
make demo-up
```

Open:

| URL | What |
| --- | --- |
| http://127.0.0.1:3000/map | National map (start the demo here) |
| http://127.0.0.1:3000/ | Overview |
| http://127.0.0.1:3000/geography | Administrative browser |
| http://127.0.0.1:8000/api/v1/health/ready | API readiness JSON |
| http://127.0.0.1:8000/api/docs | Interactive API docs (development only) |

All ports bind to `127.0.0.1`.

## First-time machine setup (once)

```bash
make env          # creates .env; refuses to overwrite
# Edit .env so that:
#   HOST_DATA_ROOT=/Volumes/2TB/Bangladesh-Digital-Twin
#   DATA_VOLUME_UUID=EEE2F25F-3236-361A-B097-6FFF7AF72E97
make up           # first build only; later prefer make demo-up
```

Do **not** run `make reset` for a demo. It deletes local Docker volumes.

Do **not** run `make seed-demo` against a machine that already holds COD-AB. The demo uses
the imported national boundaries (`cod-ab-bgd-v03`), not the synthetic DEMO grid.

## After launch checks

```bash
curl -s http://127.0.0.1:8000/api/v1/admin-units/summary | python3 -m json.tool
# expect division 8, district 64, upazila 507

curl -s 'http://127.0.0.1:8000/api/v1/spatial/admin/search?q=Bandarban'
curl -s -o /dev/null -w '%{http_code} %{size_download}\n' \
  http://127.0.0.1:8000/api/v1/spatial/terrain/bandarban-2024-1-v2/layer.json
# expect 200 and 3377
```

## What this demo is not

- Not government-certified.
- Not scientifically validated.
- Not a public deployment.
- Not crop, price, climate, or policy simulation data. Those modules are planned.
- WorldCover is land cover, not a crop map.
- HydroRIVERS is a reference network, not live river gauges.
- Bandarban terrain is a DSM heightmap for one district, release `bandarban-2024-1-v2`.
- Not nationwide terrain acquisition or Stage 2D-D processing (preflight must be non-BLOCKED first).

## Acceptance note (31 Oct 2026)

Local demo status: **PARTIALLY READY** — see [DEMO_FEATURE_STATUS.md](DEMO_FEATURE_STATUS.md).
National 2D MapLibre (boundaries + WorldCover + HydroRIVERS) and Bandarban 3D DEM were
visually confirmed after BGD country-context and MapLibre resize/layer-order fixes.
Prefer a calm host (swap used ratio ≤0.75) before Stage 2D-D DEM work.

Script for a walkthrough: [DEMO_SCRIPT.md](DEMO_SCRIPT.md).
Status of each feature: [DEMO_FEATURE_STATUS.md](DEMO_FEATURE_STATUS.md).
If something fails: [DEMO_TROUBLESHOOTING.md](DEMO_TROUBLESHOOTING.md).
