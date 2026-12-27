# Certification readiness

Opened 30 October 2026. This is a preparation list. Nothing in it is a certification, a
legal approval, or a scientific validation.

Government certification has not been obtained. GOV-01 remains `BLOCKED`. GEO-12 validation
remains `NOT_STARTED`. The running system is a localhost engineering build.

## Records already in the repository

These are engineering records. They can support a later review. They do not complete one.

| Record | What exists | Limit |
| --- | --- | --- |
| Dataset provenance | COD-AB import manifests, `spatial_assets` keys, WorldCover mosaic JSON, HydroRIVERS checksum, Copernicus pilot acquisition JSON, EGM2008 grid checksum | Provenance of ingested files. Not a national data inventory |
| Licensing files | WorldCover CC BY 4.0, stored Copernicus licence PDF (hash in [COPERNICUS_DEM.md](COPERNICUS_DEM.md)), HydroRIVERS terms recorded as blocking public redistribution | Files are stored. A lawyer has not approved them for government use |
| Data-quality checks | Boundary geometry QA (8 divisions, 64 districts, 507 upazilas), Bandarban tile integrity (755 tiles, 8,452 bytes each) | Import and tile checks. Not a vertical-accuracy study |
| Security notes | [SECURITY.md](SECURITY.md), [TERRAIN_SECURITY.md](TERRAIN_SECURITY.md), path-containment tests | Localhost controls. Least-privilege database roles (SEC-06) are still future work |
| Audit trail | API request IDs, ingestion runs, release `layer.json` hash | No certification audit log and no accredited reviewer |
| Accessibility notes | Milestone 2E axe-core audit and the source listbox fix | Not a WCAG conformance claim. Live screen-reader validation was not performed |

## Research still required

Each item below blocks the status named in the last column. Independent engineering
continues while these are open.

| Missing information | Why it is required | Authoritative source to use | Tasks that wait |
| --- | --- | --- | --- |
| Written legal review of each licence for government use and for any redistribution | GOV-01 cannot be cleared from checksums or from a software test | The stored licence files, plus the publisher's current terms for WorldCover, HydroRIVERS, COD-AB, Copernicus DEM instance COP-DEM-GLO-30-F, and MinIO (AGPL) | Public terrain, public overlays, shared deployment, any claim of legal approval |
| The authority and the instrument that would certify a national agricultural digital twin, an official topographic layer, or an official agricultural statistic | Certification readiness has to follow a real requirement. No such instrument has been supplied to this project | Published rules of the competent Bangladesh authority. Candidates to look up, not findings: Survey of Bangladesh for topographic products, Bangladesh Bureau of Statistics for official statistics, and the Department of Agricultural Extension or BARC for agricultural decision-support systems | Any future "government-certified" status |
| A scientific validation protocol and independent control for elevation | GEO-12 asks for scientific validation. Rendering a DSM is not that validation | Copernicus DEM Product Handbook, version 6.1 (9 October 2026), for the product's own global specification; independent control (survey benchmarks or a cited altimetry comparison) for Bangladesh | GEO-12 `SCIENTIFICALLY_VALIDATED`, any use of heights for flood, drainage, or irrigation design |
| Calibration and reference series for crops, soils, climate, and water | Phases 3–5 have no observations loaded | The agencies that publish those series, after the legal review above | Modules M02–M05, model cards, backtests |
| A named reviewer and a retained audit package | Certification needs an identifiable review, not only git history | The reviewing authority's own checklist, once the row above identifies it | Government-certified status |

Do not mark a requirement legally approved, government-certified, or scientifically
validated to reflect this page. The matrix totals stay 45 implemented, 42 tested, and 0
scientifically validated until new evidence changes a row.
