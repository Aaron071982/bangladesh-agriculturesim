# Spatial datasets (Milestone 2C)

This note records the overlay sources that were **actually downloaded and catalogued** on
19 Oct 2026. Ingestion code without a successful run is not treated as an ingested dataset.

Neither product is a current-season crop map, a cadastral layer, or a live hydrological network.

## ESA WorldCover 10 m 2021 v200

| Field | Value |
| --- | --- |
| Publisher | European Space Agency / WorldCover consortium |
| Product | ESA WorldCover 10 m 2021 **v200** |
| Official docs | https://esa-worldcover.org/en/data-access |
| Product grid | `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/esa_worldcover_grid.geojson` (property `ll_tile`) |
| Map COGs | `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{ll_tile}_Map.tif` |
| Licence | Creative Commons Attribution 4.0 International |
| Commercial use | Permitted under CC BY 4.0 (attribution required) |
| Public redistribution | Permitted by the licence; **not** granted `approved_public` on this platform |
| Government certified | **false** (never inferred) |
| Tiles acquired | `N18E087`, `N18E090`, `N21E087`, `N21E090`, `N24E087`, `N24E090` (intersection with COD-AB v03) |
| Catalog slug | `esa-worldcover-2021-v200` |
| Map layer | `land-cover` |
| Temporal type | `reference_year` (calendar 2021). No time slider. |
| Class 40 | **Cropland** (general). Not rice. |

SHA-256 of immutable Map COGs (also in `data/raw/worldcover/v200/2021/SHA256SUMS`):

| File | SHA-256 |
| --- | --- |
| `ESA_WorldCover_10m_2021_v200_N18E087_Map.tif` | `21c1aa0b7189713fd823b8944c4e359695a906813cf109c7c985f9a831941b12` |
| `ESA_WorldCover_10m_2021_v200_N18E090_Map.tif` | `c02778db41b9b4f5586bebd3d1c9905d72c813cb4952158983be7945869db6ee` |
| `ESA_WorldCover_10m_2021_v200_N21E087_Map.tif` | `a652fbd8e327ceb600d309f1934223a8d95d7ab0902dbc524c830aba9587b160` |
| `ESA_WorldCover_10m_2021_v200_N21E090_Map.tif` | `29a2d31b7f8d1a66c0910aa78b4dc3d7d26379f15e34c9fd3907aee0d32da9ee` |
| `ESA_WorldCover_10m_2021_v200_N24E087_Map.tif` | `f9979e90b9b6247a3229efc31493383b4f3333c235c6ced4439726c1b585300e` |
| `ESA_WorldCover_10m_2021_v200_N24E090_Map.tif` | `df5e6544bc5b096c1c9f40d107410a7ae83d3c8c31ebabaf817a000d261a4924` |

Licence evidence: `data/raw/worldcover/v200/2021/evidence/cc-by-4.0-legalcode.txt`, product user
manual PDF, QML legend, data-access HTML.

**Derived 10 m Bangladesh COG was not materialised.** Free disk at ingest was about 4 GiB; a
full-resolution bbox mosaic plus the 2 GiB operating reserve would not fit. Internal tiles are
read from the **unchanged source COGs** with nearest-neighbour resampling
(`…/BGD_WorldCover_10m_2021_v200_cod-ab-bgd-v03.mosaic.json`). Originals were never modified.

## HydroRIVERS v1 (Asia)

| Field | Value |
| --- | --- |
| Publisher | WWF and McGill University (HydroSHEDS) |
| Product | HydroRIVERS v1.0 Asia Shapefile |
| Official docs | https://www.hydrosheds.org/products/hydrorivers |
| Download | `https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_as_shp.zip` (90,510,995 bytes) |
| Licence | **HydroSHEDS v1 License Agreement** (not HydroSHEDS v2 CC BY 4.0) |
| Commercial use | Recorded as permitted for research; customer-terms review still required |
| Public redistribution | **not_permitted** on this platform until legal review |
| Government certified | **false** |
| Archive SHA-256 | `29780b0a75f90024f22e7e2029e5e3045f7325cda0528db65c5cc4c864b98525` |
| Catalog slug | `hydrorivers-v1-asia` |
| Map layer | `rivers` |
| Temporal type | `static` baseline. No time slider. |
| Clip | Reaches **intersecting** COD-AB v03 (not centroid filter) |
| Imported reaches | **25,341** |
| Publication | `approved_internal` only. `approved_public` is refused by the pipeline. |

Inspected archive members (unchanged original ZIP): `.shp` 207,445,068 bytes, `.dbf`
147,183,259 bytes, indexes, `.prj` WGS 84, and the bundled technical PDF.

Source reach identifiers (`HYRIV_ID`) are preserved as `vector_features.source_feature_id`.
Clipped display geometry is **not** a routing network.

Licence evidence: `HydroSHEDS_TechDoc_v1_4.pdf`, `HydroRIVERS_TechDoc_v10.pdf`, product-page HTML.
The Asia ZIP is stored privately (MinIO + `data/raw`); it is not a public download.

## What was not ingested

Crop, soil, irrigation, climate, and basemap products are still absent. An internal Bandarban
Copernicus DEM GLO-30 heightmap, release `bandarban-2024-1-v2`, is ingested and served only to
the internal audience. That release is not a national DEM, not bare earth, and not a scientific
or government certification. The map must not present WorldCover or HydroRIVERS as crop, soil,
irrigation, climate, or basemap products.
