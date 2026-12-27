# Demo data-source inventory

Full checksums and paths: [SPATIAL_DATASETS.md](SPATIAL_DATASETS.md),
[COPERNICUS_DEM.md](COPERNICUS_DEM.md), [BOUNDARY_DATA.md](BOUNDARY_DATA.md).

| Dataset | Role in tonight’s demo | Licence / gate | Loaded? |
| --- | --- | --- | --- |
| COD-AB Bangladesh v03 | 8 / 64 / 507 admin units | CC BY-IGO 3.0; `approved_internal` only | Yes |
| ESA WorldCover 10 m 2021 v200 | Land-cover overlay | CC BY 4.0; not `approved_public` | Yes (internal) |
| HydroRIVERS v1 Asia | River overlay | HydroSHEDS v1; redistribution **not_permitted** | Yes (internal) |
| Copernicus DEM GLO-30 (2 cells) | Bandarban heightmap source | COP-DEM-GLO-30-F; public hosting not granted on this platform | Yes (raw); tiles as release below |
| Bandarban release `bandarban-2024-1-v2` | 3D terrain tiles | Derived from GLO-30; internal audience | Yes; **immutable** |
| EGM2008 2.5′ grid | Geoid → ellipsoid | Public Domain (NGA) | Yes |
| Crop / soil / climate / price series | Future modules | Not selected for Phase 3+ | No |
| Nationwide GLO-30 (25 further land cells) | Stage 2D-D | Same licence; acquisition not started | No — research only |

Nothing in the demo is government-certified. Legal review (GOV-01) remains blocked.
