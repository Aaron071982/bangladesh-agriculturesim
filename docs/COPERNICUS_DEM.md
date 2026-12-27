# Copernicus DEM GLO-30

## Official source

- Portal: Copernicus Data Space Ecosystem (CDSE).
- Collection: `COP-DEM_GLO-30-DGED` (productType `SAR_DGE_30_A4AD`).
- Delivery edition used for the Bandarban pilot: **2024_1**.
- Licence: **Licence for Copernicus DEM instance COP-DEM-GLO-30-F**. Official PDF:
  `https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf`
- Catalogue (public): `https://catalogue.dataspace.copernicus.eu/odata/v1/Products`
- Download: authenticated OData `$value`. GLO-30 on CDSE additionally requires **Copernicus
  Contributing Missions (CCM)** registration.

This project does **not** use Cesium ion, Sentinel Hub process API, OpenTopography, or any
unofficial mirror.

## Bandarban pilot products (acquired; do not re-download)

The Browser download workflow previously returned HTTP 503. Authenticated OData returned HTTP
200. Files live under `raw/copernicus-dem-glo30/` on the data root
(`/Volumes/2TB/Bangladesh-Digital-Twin`, mounted read-only in Compose) and must not be modified
or published as static assets.

| gridId | product Id | zip MD5 (catalogue) | official GeoTIFF name | GeoTIFF SHA-256 |
| --- | --- | --- | --- | --- |
| N21_E092 | `09ba43b6-06c3-4145-b3ee-18d4ff5e4e89` | `585e88eb2979b76702bd1d1ad30924c6` | `Copernicus_DSM_10_N21_00_E092_00_DEM.tif` | `efe66981abbeae3de58f438c51a18151ff340b6dfd0b7d90bef479a7f11db79a` |
| N22_E092 | `463710d2-2564-47d3-9faa-a4ca67ee4856` | `d489603faf259fff8c543a2e35bb78cd` | `Copernicus_DSM_10_N22_00_E092_00_DEM.tif` | `f148dde50beaa76c4cf4592bb5a35df40f280001e0631f2cf909c2aeb204e02a` |

Evidence: `evidence/pilot_acquisition_2024_1.json` (acquired 2026-10-25T03:17:00Z, CCM General
Public). Licence PDF SHA-256
`9cd37d37ea654bbcaf0a2e059e6a3a5b5f76072824d8dd860ccf274ada8951bd`.

Raster inspection (rasterio 1.5.2): 3601×3601, float32, EPSG:4326, `AREA_OR_POINT=Point`, no
declared NoData, 0 void pixels. Product XML (`INSPIRE.xml` / DSM XML) identifies vertical
CRS **EPSG:3855 (EGM2008)**.

Observed elevation ranges (reference observations, not hardcoded gates): N21 ≈ −15.33–1210.71 m;
N22 ≈ −0.35–1684.06 m. Maxima above Bangladesh’s ~1,050 m peak are outside the district
(Myanmar / Mizoram hills inside the 1° cells).

Grid mapping uses the acquisition manifest, not a `N21_E092` filename substring. Official
names contain `N21_00_E092_00`.

## Vertical datum

Source heights are geoid-referenced (H). Cesium requires ellipsoidal heights:

`h = H + N` with spatially varying N from `us_nga_egm08_25.tif` (PROJ CDN / NGA EGM2008 2.5′).

A constant offset is refused. A PROJ “ballpark” / no-op pipeline is a hard failure.

Geoid grid: `processed/terrain/geoid/us_nga_egm08_25.tif` on the data root, 80,585,622 bytes,
SHA-256 `4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a`, Public Domain (US
NGA). Over Bandarban N runs from −53.5 to −50.8 m. PROJ agrees with GeographicLib GeoidEval
(`egm2008-1`) to 4.8 mm at 12 points. See [PHASE_2_VALIDATION.md](PHASE_2_VALIDATION.md).

## Bandarban release

`processed/terrain/releases/bandarban-2024-1-v2`: Cesium heightmap-1.0, z0–z12, 755 tiles,
6.4 MB, ellipsoidal heights −60.1 to 992.1 m. The lowest values are GLO-30 DSM heights of
about −7 m near drainage lines plus N ≈ −52.6 m. Published for the internal audience only.
`bandarban-2024-1-v1` failed QA, was never registered, and is marked `QA_FAILED.json`.

## Characteristics

- Sampling: approximately 30 m / 1 arc-second.
- Digital **surface** model, not bare-earth DTM.
- Pilot clip: Bandarban `BD2003` (COD-AB) + 0.05° buffer. Not a national inventory.

## Scientific limits

Not survey-grade elevation. Not flood-depth. Not irrigation or drainage design. Not river
bathymetry. Not parcel-level truth. Successful rendering is not scientific validation.

## Public publication

`approved_public` is **not** set. Terrain tiles 404 for the public audience. Public hosting
needs an explicit legal decision (GOV-01).

## National inventory

The Bandarban clip is not a national inventory. The 30 October 2026 CDSE catalogue walk
is recorded in [NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md). It found 38
latest-edition cells intersecting the buffered COD-AB rectangle. No further cells were
downloaded. `bandarban-2024-1-v2` was not modified.
