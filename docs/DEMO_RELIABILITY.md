# Demo reliability checklist

Local demonstration only (`127.0.0.1`). Use this checklist before and during any live pitch.

## 1. One-command launch and preflight

```bash
make demo-up
```

`scripts/demo_up.sh` runs the full preflight automatically before confirming readiness:

1. **External data volume:** verifies `/Volumes/2TB/Bangladesh-Digital-Twin/.volume-identity.json`,
   `.env` `DATA_VOLUME_UUID`, and macOS `diskutil` Volume UUID all match
   `EEE2F25F-3236-361A-B097-6FFF7AF72E97` (fails closed; never recreates data on internal SSD).
2. **Disk space:** requires ≥ 5 GiB free on `/` (warns below 10 GiB before image builds) and reports
   external free space.
3. **Host swap pressure:** reads `vm.swapusage`; warns when swap usage exceeds 75% and blocks above
   95% unless `DEMO_ALLOW_HIGH_SWAP=1` is set explicitly.
4. **Database, migrations, and least-privilege role:** ensures `db`, `redis`, `minio`, `migrate`
   (`alembic upgrade head && bdtwin ensure-db-roles`), `api` (`bdtwin_api_user`), and `web-prod`
   (or `web`) start cleanly and `/api/v1/health/ready` reports `database=ok`, `migrations=ok`, and
   `data_volume=ok`.
5. **Frontend verification:** confirms `http://127.0.0.1:3000/` and `/healthz` return HTTP 200 and
   that the Phase 2 status banner (`Phase 2 — Engineering Validated`) is live.

If you need to inspect live source edits without rebuilding `bdtwin-web:prod`, use
`make demo-web-dev` (stop with `make demo-web-dev-down`).

## 2. Pre-pitch 60-second verification

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health/ready | python3 -m json.tool
curl -fsS http://127.0.0.1:8000/api/v1/admin-units/summary | python3 -m json.tool
# Expect: division=8, district=64, upazila=507 (cod-ab-bgd-v03)
```

Open `http://127.0.0.1:3000/map` and confirm:
- Boundaries load on the 2D map and clicking a district opens the drawer with ADM3 children.
- Layer panel toggles WorldCover 2021 and HydroRIVERS with attribution and limitations visible.
- Selecting **Bandarban** and switching to **3D** renders relief and shows the datum/coverage notice.

## 3. Mid-pitch fallbacks (if something fails live)

| Failure | Immediate recovery (in-app, < 5 seconds) |
| --- | --- |
| **3D / WebGL / terrain tiles fail** | Click **Return to 2D map** in the error banner (preserves the selected district and layers). Cesium also falls back automatically to the labelled WGS84 ellipsoid if heightmap tiles fail to load. |
| **Raster or vector map tiles fail** | Use the **64-district list** and **Search** box in the right-hand panel—they query `/api/v1/admin-units` and `/api/v1/spatial/admin/search` directly and open the full district drawer without map tiles. Click **Reset map** to clear transient errors. |
| **WorldCover / HydroRIVERS slow on external disk** | Toggle off the heavy layer in the Layer Panel; COD-AB boundaries stay cached in PostGIS and stay responsive. |
| **Container or port hiccup** | Re-run `make demo-up` (never `make reset`—that deletes Docker volumes). |

## 4. What must stay visible on screen

- Status badges (`Phase 2 — Engineering Validated`, `DEMO` if synthetic, `Placeholder` for unbuilt
  modules).
- Dataset attribution, licence/audience limits, and non-certification notices.
- No presenter verbal disclaimers needed to avoid misrepresenting reference layers as crop maps,
  forecasts, or flood models.
