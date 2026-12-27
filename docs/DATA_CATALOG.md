# Data catalog

The authoritative catalog is the `sources` / `datasets` / `dataset_variables` / `ingestion_runs`
tables, browsable at `/datasets` and `GET /api/v1/datasets`. This document defines the contract
and tracks datasets that are **not yet verified or ingested**.

Public deployments list only open, non-rejected, non-planned datasets and redact operational
fields (`download_method`, licence verifier, quality notes, ingestion messages). Restricted and
confidential records return `404`. Internal deployments see the stored fields except
`license_evidence_uri`, which is never served.

## Dataset contract

Every dataset must record (catalog column in brackets):

| Requirement | Column(s) |
| --- | --- |
| Publisher / source | `sources.publisher`, `sources.name`, `sources.homepage_url` |
| Title, version, description | `title`, `version`, `description` |
| Data nature | `data_nature` ∈ observed, estimated, forecast, scenario, reference |
| Demo flag | `is_demo` (sources, datasets, boundary versions, admin units) |
| Source URL, access date | `source_url`, `accessed_at` |
| Licence | `license_name`, `license_url`, `license_status`, `license_verified_by`, `license_verified_at` |
| Citation | `citation` |
| Geographic coverage | `geographic_coverage` (text), `coverage_geom`, `spatial_resolution`, `admin_level` |
| Temporal coverage | `temporal_coverage_start`, `temporal_coverage_end`, `temporal_resolution`, `refresh_cadence` |
| Units | `dataset_variables.unit` (mandatory, UCUM-style; `1` dimensionless; `n/a` non-numeric only) |
| Retrieval | `file_format`, `download_method`, `checksum_sha256` |
| Ingestion status | `ingestion_status`, `ingestion_status_message`, `last_ingested_at`, `ingestion_runs` |
| Quality | `quality_notes` (missingness, flags, transformation notes) |

Unknown values stay `NULL` and are shown as "Not recorded" in the UI.

## Currently catalogued

| Slug | Nature | Demo | Licence | Notes |
| --- | --- | --- | --- | --- |
| `demo-admin-boundaries` | reference | **yes** | project fixture | Synthetic rectangular grid created by `scripts/generate_demo_boundaries.py`. Loaded only via `make seed-demo`. |
| `cod-ab-bgd` (and related) | reference | no | COD-AB terms | Imported in 2A/2B; `approved_internal` only. See [BOUNDARY_DATA.md](BOUNDARY_DATA.md). |
| `esa-worldcover-2021-v200` | reference | no | CC BY 4.0 | 2021 v200 Map COGs catalogued; internal land-cover tiles. Not `approved_public`. |
| `hydrorivers-v1-asia` | estimated | no | HydroSHEDS v1 | Asia ZIP catalogued; Bangladesh-intersecting reaches internal-only. Public tiles blocked. |

See [SPATIAL_DATASETS.md](SPATIAL_DATASETS.md) for checksums and licence evidence paths.

## Source / data gap checklist

Updated 27 December 2026 after **Phase 0 Research Intake (Milestone B)**. See
[PHASE_0_SOURCE_INVENTORY.md](PHASE_0_SOURCE_INVENTORY.md) and
`data/manifests/phase0_source_inventory.json` for full live-verified URLs, licences, periods,
and limitations. Legal review (`GOV-01`) remains open for all external sources.

| # | Need | Verified / Candidate Source(s) | Status (27 Dec 2026) | Blocking |
| --- | --- | --- | --- | --- |
| 1 | Admin boundaries: divisions, 64 districts, upazilas | OCHA/HDX COD-AB Bangladesh v03 (`CC BY-IGO 3.0`) | **Ingested (`approved_internal`)**; not government-certified | `GOV-01` for public use |
| 2 | Bengali unit names | `nuhil/bangladesh-geocode` (MIT, 8/8 div & 64/64 dist `BD*` match) | **Verified open (community MIT)**; not BBS-signed; internal-only | Ready for Milestone C (`A11Y-04`) |
| 3 | Crop area, production, yield by district & season | Mendeley `10.17632/h94z4ftts2.1` (`CC BY 4.0`, audited BRRI/BBS 64 districts × Aus/Aman/Boro, 2015–16 to 2023–24) | **Verified open** (HTTP 200; upstream BRRI PDF HTTP 200); internal-only pending `GOV-01` | Ready for Milestone C (`CROP-03/04`) |
| 4 | Pilot crop + districts | Boro rice in Naogaon (`BD5064`), Sunamganj (`BD6090`), Satkhira (`BD4087`), Bandarban (`BD2003`) | **Decided (`CROP-02`)** — 9 verified seasons each | Unblocked for Milestone C |
| 5 | Climate: rainfall, temperature, solar, RH, wind | NASA POWER API v2 (1981–2026, NASA Open Data), CHIRPS v3.0 (CC BY 4.0), ERA5-Land ADM2 (Copernicus C3S) | **Verified open** (live HTTP 200) | Ready for Milestone C (`ENV-01`) & D (`WATER-01/02`) |
| 6 | Soil, salinity, land suitability | ISRIC SoilGrids 2.0 (CC BY 4.0, 250 m COGs); **SRDI salinity** (agency gap) | Soil properties **verified open**; **coastal salinity (ECe) remains BLOCKED** on SRDI agreement | `LAND-02` (salinity), `ENV-05` |
| 7 | Flood / water | FAO EVE Flood Exposure ADM2 (HDX CC BY 4.0); **BWDB gauges & BADC minor irrigation** (agency gap) | Satellite flood exposure **verified open**; **river flows / groundwater remain BLOCKED** on BWDB/BADC | `WATER-04`, `WATER-05` |
| 8 | Prices & budgets | WFP Food Prices BGD (HDX CC BY-IGO, 1998–2026, 63 districts retail/wholesale) + FAOSTAT Producer Prices (ADM0); **MoF iBAS++ budgets** (agency gap) | Market & national producer prices **verified open**; **input costs & MoF budgets remain agency gaps** | `ECON-02`, `FIN-01` |
| 9 | International crop & food balance cross-check | FAOSTAT Crops/Livestock (1961–2024, HDX CC BY-IGO) + FAOSTAT Food Balance Sheets (Asia Bulk) | **Verified open** (live HTTP 200) | Ready for Milestone C (`CROP-05`) & E (`FOOD-01`) |
| 10 | Basemap tiles for MapLibre | Protomaps OSM PMTiles Bangladesh extract (`ODbL 1.0`, self-hosted internal-only) | **Verified open** (`20261227.pmtiles`); `GEO-09` stays open pending government approval | Ready for Milestone C internal basemap |
| 11 | Boundary crosswalks between releases | `data/manifests/prov08_district_crosswalk.json` (ADM2 stable since 1984; 2 missing aliases identified) | **Audited (`PROV-08` `IN_PROGRESS`)** | DB alias migration in Milestone C |
| 12 | Elevation / terrain for optional 3D view | Copernicus DEM GLO-30 (CDSE, COP-DEM-GLO-30-F, CCM registration) | Bandarban pilot live (`bandarban-2024-1-v2`); remaining 25 cells wait on CDSE credentials & calm host | Stage 2D-D side track |

## Boundary manifest template

`data/manifests/boundaries.template.json` lists every field the importer requires. Layer property
names must be read from the downloaded files; do not assume them.
