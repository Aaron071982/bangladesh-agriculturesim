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

None of the following has been verified by this project. URLs and licence terms must be checked
by a data steward before any import; entries are candidates from the blueprint, not facts.

| # | Need | Candidate source(s) | Status | Blocking |
| --- | --- | --- | --- | --- |
| 1 | Admin boundaries: divisions, 64 districts, upazilas | OCHA/HDX COD-AB Bangladesh; BBS; geoBoundaries | **Not verified** — licence, release date, P-code scheme, attribution wording | Real map, district selection |
| 2 | Bengali unit names | Same as #1 or BBS | Not verified | `name_bn` column |
| 3 | Crop area, production, yield by district & season | BBS Yearbook of Agricultural Statistics; DAE | Not verified — access method, licence, machine-readable form | Phase 2 |
| 4 | Pilot crop + districts | Blueprint recommends Boro rice, 2–4 districts | Decision pending | Phase 2 scope |
| 5 | Climate: rainfall, temperature | BMD; NASA POWER; ERA5-Land; CHIRPS | Not verified | Phase 2/4 |
| 6 | Soil, salinity, land suitability | SRDI; BARC | Not verified | Phase 4 |
| 7 | Flood / water | BWDB; FFWC | Not verified | Phase 4 |
| 8 | Prices | DAM; Bangladesh Bank | Not verified | Phase 3 |
| 9 | International crop series for cross-check | FAOSTAT; World Bank | Not verified | Phase 2 validation |
| 10 | Basemap tiles for MapLibre | Self-hosted OSM-derived tiles or a provider whose terms permit government use | Not chosen | Phase 2 map |
| 11 | Boundary crosswalks between releases | Depends on #1 | Not started | Time series across boundary changes |
| 12 | Elevation / terrain for optional 3D view | Copernicus DEM GLO-30 (CDSE, COP-DEM-GLO-30-F, CCM registration) | Catalogue enumerated; **download blocked** (no CDSE/CCM credentials) | GEO-12. Ellipsoid fallback in CesiumJS. Not scientifically validated |

## Boundary manifest template

`data/manifests/boundaries.template.json` lists every field the importer requires. Layer property
names must be read from the downloaded files; do not assume them.
