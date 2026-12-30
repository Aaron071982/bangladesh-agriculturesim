# Certification readiness

Opened 30 October 2026; updated 30 December 2026 (Milestone F — Phase 7 Pilot & Institutional
Readiness). This is a preparation packet. Nothing in it is a certification, a legal approval,
or a scientific validation.

Government certification has not been obtained. `GOV-01` remains `BLOCKED`. `SCI-08` and
`SEC-12` remain `NOT_STARTED`. `SCIENTIFICALLY_VALIDATED` remains **0**. The running system is
a localhost (`127.0.0.1`) engineering build.

## Records already in the repository

These are engineering records that support an independent review; they do not complete one.

| Record | What exists | Limit |
| --- | --- | --- |
| Dataset provenance & SLAs | Checksummed manifests for COD-AB v03, BRRI/BBS rice (`2012-13`–`2023-24`), NASA POWER 30-yr climate, WFP prices, FAOSTAT producer prices & food balance, FAO EVE floods, ESA WorldCover, ISRIC SoilGrids, HydroRIVERS, Bandarban GLO-30; live `/api/v1/system/freshness` SLA monitor | Covers ingested open/internal sources; restricted agency feeds (`SRDI`, `BWDB`, `BADC`, `DAM`, `MoF`) remain explicitly `NULL`/`BLOCKED` |
| Licensing files | Stored evidence for WorldCover (CC BY 4.0), Copernicus DEM PDF hash ([COPERNICUS_DEM.md](COPERNICUS_DEM.md)), WFP/FAOSTAT (CC BY-IGO 3.0), Protomaps OSM (ODbL 1.0, internal only), HydroRIVERS v1 redistribution block | Files are archived; written government legal approval (`GOV-01`) has not been granted |
| Scientific model cards & drift | Complete model cards in [MODEL_CARDS.md](MODEL_CARDS.md) & DB `model_versions` (`supports_causal_claims = false`), leak-free chronological backtests, live `FCST-08` drift monitor, [SCIENTIFIC_VALIDATION_PROTOCOL.md](SCIENTIFIC_VALIDATION_PROTOCOL.md) | Automated software & statistical tests only; independent domain peer review (`SCI-08`) has not been completed |
| Security & RBAC controls | [SECURITY.md](SECURITY.md), [infra/DEPLOYMENT_HARDENING.md](../infra/DEPLOYMENT_HARDENING.md), least-privilege DB roles (`SEC-06`), persona RBAC (`SEC-08`), append-only PostgreSQL `audit_events` trigger (`AUD-01`), rate limiting & security headers (`SEC-10`), CI Gitleaks secret scanning (`SEC-01`) | Localhost controls; federated government OIDC IdP (`SEC-07`), TLS/KMS deployment, and independent penetration test (`SEC-12`) remain open |
| Operations & recovery | [OPERATIONS_RUNBOOK.md](OPERATIONS_RUNBOOK.md), checksummed external-volume backups (`scripts/backup_db.sh`), non-destructive restore verifier (`scripts/restore_verify.sh`), Prometheus metrics & alert rules (`PLAT-15`), MinIO private artifact archiving (`PLAT-12`) | Localhost Compose topology; sovereign hosting/data residency (`GOV-02`) awaits government counterparts |
| Agency data intake | [AGENCY_DATA_AGREEMENTS.md](AGENCY_DATA_AGREEMENTS.md) detailing exact schemas and MoU prerequisites for SRDI, BWDB, BADC, DAM, MoF, SoB/BBS/BARC, and BCC/a2i | Request packets prepared; no signed agency data-sharing agreements yet |
| Accessibility notes | Automated axe-core 4.14 checks, keyboard-accessible district listbox, bilingual `EN / বাংলা` UI with verified 8/64 Bangla names | Live VoiceOver/NVDA screen-reader audit not performed; not a WCAG conformance claim |

## Institutional gates still open

| Gate | Requirement | Authority / Reviewer Required | What Waits on It |
| --- | --- | --- | --- |
| Written legal review of every dataset & software licence (incl. MinIO AGPL, HydroRIVERS, COD-AB, OSM PMTiles) | `GOV-01`, `GEO-09` | Government legal counsel | Public basemap, public overlays/terrain, any off-localhost deployment |
| Independent domain peer review of forecasts, water/climate balances, and policy simulator assumptions | `SCI-07`, `SCI-08` | BARC / BRRI / BUET-IWFM / BIDS / Survey of Bangladesh | Any `SCIENTIFICALLY_VALIDATED` status or official policy reliance |
| Independent security assessment & federated government IdP | `SEC-07`, `SEC-12` | Accredited security auditor + BCC / a2i SSO | Production authentication & external exposure |
| Signed agency data-sharing agreements | `LAND-02`, `ENV-05`, `WATER-04/05`, `ECON-02`, `FIN-01` | SRDI, BWDB, BADC, DAM, MoF | Coastal salinity, river/groundwater supply, official input costs & subsidy budgets |
| Hosting, data residency, ownership & procurement | `GOV-02` | Ministry of Agriculture / BCC National Data Center | Sovereign production hosting |
