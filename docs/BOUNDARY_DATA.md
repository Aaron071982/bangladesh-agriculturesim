# Boundary data (as loaded)

Verified against the local PostGIS database during Milestone 2A / 2B. Do not treat this page as
a licence opinion.

## COD-AB Bangladesh v03

| Field | Value |
| --- | --- |
| Boundary version | `cod-ab-bgd-v03` |
| Dataset | `cod-ab-bgd` |
| Source | HDX / OCHA Common Operational Dataset — Administrative Boundaries |
| Counts | 8 divisions (ADM1), 64 districts (ADM2), 507 ADM3 (upazilas / city corporations) |
| Geometry repairs | 0 |
| Spatial QA | Passes, with a **warning** that 579/579 units have no Bangla name |
| `is_demo` | false |
| `is_default` | true (when published) |
| Publication | `admin-boundaries` / `cod-ab-bgd-v03` / **internal** / active |
| `approved_internal` | Granted by the local steward |
| `approved_public` | **Not granted** |
| `government_certified` | **Never granted** — do not present as official government boundaries |

The importer stored source-reported English names, P-codes / native codes, and any aliases present
in the release. It did not invent Bangla names or repair geometries.

## Synthetic DEMO grid

| Field | Value |
| --- | --- |
| Boundary version | `demo-grid-v1` |
| Counts | 2 divisions, 4 districts, 8 upazilas |
| Purpose | Tests and CI |
| Publication | Tests publish it to `public` via `load_demo()`. The live Compose stack used for 2B publishes COD-AB internal only. |

E2E tests are data-driven: they use whichever version is published for the running API.

## What the map draws

In an approved internal deployment the MapLibre workspace requests versioned vector tiles of the
published release. It does not substitute synthetic polygons when COD-AB is published.
