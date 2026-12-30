# Operations Runbook — Backup/Restore, Data Refresh SLAs & Incident Response (`PLAT-15`, `PLAT-16`, `PLAT-17`)

Recorded 30 December 2026 (Milestone F — Phase 7 Pilot & Institutional Readiness).

## 1. Backup & Restore Verification (`PLAT-16`)

Backups are stored **exclusively on the verified external data volume**
(`$HOST_DATA_ROOT/backups/postgres/`), never on internal machine disk.

### Creating a Checksummed Backup
```bash
make backup
```
`scripts/backup_db.sh` verifies `.volume-identity.json` against `DATA_VOLUME_UUID`, runs
`pg_dump -Fc --no-owner --no-acl`, writes `.dump`, `.sha256`, and `.manifest.json` containing the
Alembic revision and row counts across 9 core tables (`admin_units`, `datasets`, `observations`,
`forecasts`, `market_prices`, `water_balance_records`, `food_balance_records`, `scenarios`,
`audit_events`).

### Non-Destructive Restore Verification
```bash
make restore-verify
# Or against a specific archive:
./scripts/restore_verify.sh /Volumes/2TB/Bangladesh-Digital-Twin/backups/postgres/<file>.dump
```
`scripts/restore_verify.sh`:
1. Verifies the `.sha256` checksum of the archive.
2. Creates an ephemeral database `${POSTGRES_DB}_restore_verify`.
3. Restores the dump via `pg_restore --no-owner --no-acl`.
4. Asserts PostGIS availability, exact Alembic head match, and exact row-count parity for all 9
   tables against `.manifest.json`.
5. Asserts that `audit_events_immutable_trigger` still blocks `DELETE` on `audit_events`.
6. Drops the ephemeral database unconditionally on exit (`trap cleanup EXIT`).

**Target cadence (pilot / staging):** Daily automated backup; weekly automated restore
verification; 30-day rolling retention + quarterly off-host snapshot inside Bangladesh (`GOV-02`).

---

## 2. Dataset Refresh SLAs (`PLAT-17`)

Live SLA compliance is checked via `GET /api/v1/system/freshness`, the `/system` UI, or
`make freshness-check` (`bdtwin ops freshness-check`, returns exit code `1` if any dataset is
stale).

| Dataset / Series | Custodian / Source | Cadence | Max Age SLA | Ingestion Command |
| --- | --- | --- | --- | --- |
| COD-AB Boundaries (`cod-ab-bgd-v03`) | OCHA / BBS | Static / Periodic | 1,825 days | `bdtwin import-boundaries` |
| BRRI/BBS 64-District Rice (`brri-bbs-rice-2012-2024`) | BRRI / BBS | Annual (post-Boro) | 420 days | `bdtwin ingest-crops-climate` |
| NASA POWER Agroclimatology | NASA Langley | Monthly | 65 days | `bdtwin ingest-crops-climate` |
| WFP Bangladesh Food Prices | WFP / HDX | Monthly | 65 days | `bdtwin ingest-economics` |
| FAOSTAT Producer Prices & Food Balance | FAO | Annual | 420 days | `bdtwin ingest-economics` / `ingest-food-balance` |
| FAO EVE Satellite Flood Exposure | FAO / HDX | Dekadal (10-day) | 30 days | `bdtwin ingest-water-env` |
| ESA WorldCover 10 m & ISRIC SoilGrids 2.0 | ESA / ISRIC | Static / Release | 1,825 days | `bdtwin ingest` / `ingest-water-env` |
| HydroRIVERS v1 & Copernicus GLO-30 DEM | HydroSHEDS / ESA | Static / Release | 1,825 days | `bdtwin ingest` / `bdtwin terrain` |

---

## 3. Model Drift & Calibration Monitoring (`FCST-08`)

Run after every seasonal/monthly data refresh:
```bash
make drift-check
# Or query GET /api/v1/forecasts/drift
```
Thresholds:
- **OK:** `RMSE ratio < 1.25x`, `80% coverage >= 70%`, `95% coverage >= 88%`, `PSI < 0.15`.
- **Warning:** `RMSE ratio >= 1.25x`, `80% coverage < 70%`, `95% coverage < 88%`, or `PSI >= 0.15`.
- **Drift detected (exit code `1`):** `RMSE ratio >= 1.50x`, `80% coverage < 60%`, `95% coverage < 80%`, or `PSI >= 0.25`.
- **Action on drift:** Do **not** hide the alert. Inspect realized observations for data anomalies
  first; if data are valid, re-run chronological expanding-origin backtesting in `bdtwin_models`,
  publish a new `ModelVersion` with updated Model Card, and archive to MinIO via
  `make storage-sync`.

---

## 4. Observability & Incident Response Playbooks (`PLAT-15`, `PLAT-17`)

Prometheus scrape endpoint: `GET /api/v1/system/metrics/prometheus`. Alert rules:
[infra/observability/alerts.yml](../infra/observability/alerts.yml).

### Incident: High 5xx Error Rate (`BdtwinApiHighErrorRate`) {#incident-api-5xx}
1. Inspect structured JSON logs filtered by `status >= 500` and correlate via `x-request-id` / `traceparent`.
2. Check `/api/v1/health/ready` to isolate DB, Redis, MinIO, or external data volume failure.
3. Never relax `bdtwin_api_user` read-only privileges to work around an error.

### Incident: Elevated Latency (`BdtwinApiHighLatencyP95`) {#incident-high-latency}
1. Check `GET /api/v1/system/metrics` per-route `p95_ms` breakdown to identify slow routes (e.g., MVT tile queries or large observation scans).
2. Inspect PostgreSQL slow queries and container CPU/memory/swap (`docs/STORAGE.md`).

### Incident: Rate-Limit Burst (`BdtwinRateLimitBurst`) {#incident-rate-limit}
1. Inspect access logs for `status=429` to distinguish legitimate bulk analytics from abusive traffic.
2. Adjust `RATE_LIMIT_READ_PER_MINUTE` / `RATE_LIMIT_WRITE_PER_MINUTE` only via environment configuration; never disable rate limiting in staging/production.

### Incident: Service Down or Data Corruption (`BdtwinApiDown`) {#incident-service-down}
1. Check container status (`docker compose ps`) and verify external data volume mount (`scripts/verify_storage_cutover.py`).
2. If DB corruption is confirmed, stop `api` and `worker`, verify the latest backup via `make restore-verify`, and restore from the verified `.dump` file.
3. Record an incident postmortem referencing `audit_events` timestamps and `request_id` traces.
