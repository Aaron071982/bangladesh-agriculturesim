# Stage 2D-D — national Copernicus DEM research

30 October 2026. Catalogue walk finished at 2026-10-31T03:51:33Z. This page is research.
It does not acquire data, does not modify `bandarban-2024-1-v2`, and does not validate
elevations.

Stage 2D-D stays a work package inside Milestone 2D. Milestone 2E stays the Part 23
validation pass. See [DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md).

## Product

Authoritative description used here: *Copernicus Digital Elevation Model Product Handbook*,
version 6.1, 9 October 2026, campaign GEO.2018-1988-2 (Airbus Defence and Space). The
handbook is copyrighted. This note cites its specification. It does not reproduce it.

| Item | Record |
| --- | --- |
| Collection | `COP-DEM_GLO-30-DGED` |
| Product type queried | `SAR_DGE_30_A4AD` |
| Catalogue | `https://catalogue.dataspace.copernicus.eu/odata/v1/Products` (public metadata) |
| Download | Authenticated CDSE OData `$value`, plus Copernicus Contributing Missions registration |
| Delivery | 1°×1° DGED GeoTIFF, 32-bit float |
| Horizontal CRS | WGS84-G1150, EPSG:4326 |
| Vertical datum | EGM2008, EPSG:3855 |
| Latitude spacing | 1.0 arc-second for GLO-30 DGED |
| Surface | Edited digital surface model (buildings, infrastructure, vegetation). Not a bare-earth DTM |
| Coverage statement | Handbook §1.3.1: GLO-30 and GLO-90 cover the global landmass of the 2011–2015 acquisition window, stated as 148.5 million km² including inland water |
| Absolute vertical specification | Handbook Table 1: < 4 m (90% linear error), as a global arithmetic mean. Local deviations occur (note 3) |
| Relative vertical specification | Handbook Table 1: < 2 m where slope ≤ 20%, < 4 m where slope > 20%, 90% linear point-to-point error inside 1°×1° |
| ICESat comparison | Handbook §2.1 compares **unedited** TanDEM-X/WorldDEM with ICESat GLAS. Reliability falls where the footprint contains slope, forest, or structures. That comparison is not a Bangladesh validation of the edited DSM |
| NoData | −32,767 is specified for EEA-10. It is not the GLO-30 DGED NoData value in Table 1 |
| Quality layers in the product | EDM, FLM, HEM, WBM, ACM |
| Ocean geocells (handbook Table 10) | N06W163, N15W079, N23E037, N24E036, S20E164. None are in the Bangladesh inventory below |
| Large-lake geocells | Handbook §1.2.10: Caspian Sea and Lake Superior. None are in Bangladesh |

The project licence file remains Licence for Copernicus DEM instance COP-DEM-GLO-30-F.
Its hash is in [COPERNICUS_DEM.md](COPERNICUS_DEM.md). Storing that file does not clear
GOV-01 and does not authorize public hosting.

This project does not use Cesium ion, the Sentinel Hub process API, OpenTopography, or an
unofficial mirror.

## Inventory method

The query is the code in `services/api/app/etl/copernicus.py` (`catalogue_filter` and
`enumerate_catalogue`), with `$expand=Attributes` and `$top=50`. Attributes are required:
a `$select` that drops them omits `gridId`.

Extent, from PostGIS `ST_Extent` of imported COD-AB `cod-ab-bgd-v03` on 30 October 2026:

`88.00816912400006, 20.590608254000188, 92.68005782300008, 26.634548266000024`
(west, south, east, north).

The walk used that extent plus the project's existing 0.05° processing buffer
(`BUFFER_DEG`). Queried rectangle:

`87.958169, 20.540608, 92.730058, 26.684548`.

`enumerate_catalogue` was called with `max_pages=20`. It returned 304 products, every one
with a `gridId`. A separate catalogue request with `$count=true&$top=0` and the same
filter returned `@odata.count` 304. The paged result and the count match, so this
inventory is complete for that filter. It is an intersect with a rectangle. It is not a
clip to the national polygon, and it is not a count of land pixels.

Eight editions were present, 38 cells each: `2019_1`, `2019_2`, `2020_1`, `2020_2`,
`2021_1`, `2022_1`, `2023_1`, `2024_1`. For every cell the lexicographically latest
edition is `2024_1`, the same edition as the Bandarban pilot.

## Latest edition (`2024_1`)

38 cells. Sum of catalogue `ContentLength`: **4,170,996,583 bytes** (about 3.88 GiB of
zip files). Checksums are the catalogue checksum. For the two cells already on disk they
match the zip MD5 in [COPERNICUS_DEM.md](COPERNICUS_DEM.md).

`N21_E092` and `N22_E092` are already acquired. Their product ids match the pilot record.
They are listed so the inventory is complete. They must not be downloaded again.

The seven `E087` cells meet the buffered rectangle and do not meet the unbuffered COD-AB
longitude range (west 88.008°). They are buffer-edge hits. The other 31 cells meet the
unbuffered rectangle. Meeting that rectangle still includes ocean and territory outside
Bangladesh, because a 1° cell is larger than the border.

## Land intersection (exact required cell set)

On 30 October 2026 a PostGIS intersection of every 1° cell in rows N20–N26 / columns
E087–E092 with the COD-AB `cod-ab-bgd-v03` **division** union returned **27 cells with
non-zero Bangladesh land area**. None of the catalogue-only buffer or ocean cells in that
window contain land.

Authoritative land set (27):

`N20_E092`, `N21_E089`, `N21_E090`, `N21_E091`, `N21_E092`, `N22_E088`, `N22_E089`,
`N22_E090`, `N22_E091`, `N22_E092`, `N23_E088`, `N23_E089`, `N23_E090`, `N23_E091`,
`N23_E092`, `N24_E088`, `N24_E089`, `N24_E090`, `N24_E091`, `N24_E092`, `N25_E088`,
`N25_E089`, `N25_E090`, `N25_E091`, `N25_E092`, `N26_E088`, `N26_E089`.

Catalogue cells with **no** Bangladesh land (do not acquire for national land coverage):
`N20_E087`, `N21_E087`, `N21_E088`, `N22_E087`, `N23_E087`, `N24_E087`, `N25_E087`,
`N26_E087`, `N26_E090`, `N26_E091`, `N26_E092`.

Catalogue `ContentLength` for the 27 land cells: **2,965,788,711 bytes** (~2.76 GiB).
Minus the two already acquired cells: **2,744,609,532 bytes** (~2.56 GiB) still needed.
Those figures are zip sizes from the CDSE catalogue, not unzipped rasters and not
processed tiles.

| gridId | Product id | ContentLength (bytes) | Catalogue checksum | Note |
| --- | --- | --- | --- | --- |
| N20_E087 | `b14504bc-16cc-4cf8-83fa-09b91cc0a498` | 108980066 | `4f52f640c105d5047cd3bf0ec5085262` | Buffer edge |
| N20_E092 | `a5862ed5-2d5b-4b6a-bb80-b0520473c012` | 110100654 | `a5194f2d78c9796d921abf9320b83c6d` | |
| N21_E087 | `4f299182-6da3-41a9-ba1a-3921ce57d0ae` | 109276197 | `315af8f8605bdab1d39db8698f3ee09f` | Buffer edge |
| N21_E088 | `8557aa4d-0b45-44a7-a7eb-73cbd1b175f4` | 109521703 | `e39b800972c0128e809078d575a50919` | |
| N21_E089 | `3e22bde1-ba24-4134-803f-72fcaf104c10` | 109369217 | `478dab0b73757ab732430ae98a5e12bc` | |
| N21_E090 | `cd03c787-bc86-4f50-8872-f6f723e1803d` | 109186572 | `6b8b081184e9f304a5e77007b1d2725c` | |
| N21_E091 | `ee7fb89d-bcf7-4ec3-8c6a-4d55ed72bd96` | 109274676 | `d581196ee3dd453de75ceedab40bdd0d` | |
| N21_E092 | `09ba43b6-06c3-4145-b3ee-18d4ff5e4e89` | 110622515 | `585e88eb2979b76702bd1d1ad30924c6` | Already acquired |
| N22_E087 | `58a195d7-989c-4652-b929-1beff133b016` | 109385881 | `6d098615febd28add985956ca4e20174` | Buffer edge |
| N22_E088 | `6ae7dbed-2b59-4ed2-972a-4db2e685ce81` | 110005621 | `a42ed92d14c4c4c0b006398d0cd2b5d1` | |
| N22_E089 | `93b78521-b039-4384-ad2c-356acbd5fbed` | 110871252 | `384919e55ad44b8b9146d65bf54f55d4` | |
| N22_E090 | `4998fccf-bb73-4156-9a0f-e4037cb0397c` | 110056493 | `c784498ff7a04a7816e4a30bec2362ac` | |
| N22_E091 | `d377fb2a-6d31-4208-b879-b37f1b65c5c0` | 109728260 | `d79f827296aa20e4015bf12b1570e257` | |
| N22_E092 | `463710d2-2564-47d3-9faa-a4ca67ee4856` | 110556664 | `d489603faf259fff8c543a2e35bb78cd` | Already acquired |
| N23_E087 | `80892b0a-b8fa-43d9-a70e-64809e599782` | 109367053 | `2380c3a612dfd1ae0869adf6b2b0ff04` | Buffer edge |
| N23_E088 | `d8c82815-e699-4265-9ef4-9e48040ed661` | 109611944 | `80d43d51977378ddcd9dcf305024087a` | |
| N23_E089 | `3e107b0d-9d89-486f-b102-6e4204ede15a` | 109601405 | `313c2a03fd671f59506b086d8be77482` | |
| N23_E090 | `201fd89c-7b3b-45cd-9fad-b00b63e2b01b` | 110092073 | `2878123e119623f8805ac2dde5d7d399` | |
| N23_E091 | `e2c7de3c-2c55-4b04-b432-53ff2624ce10` | 109467743 | `bea94ea7948b4e1d9def2c98ca4dcaa5` | |
| N23_E092 | `9c89efb5-e88f-47a4-a329-39001f99eb27` | 110281649 | `7af153c1edc84e8e8c7ee2a42d22e49b` | |
| N24_E087 | `8c7c97a2-5d86-4ef7-a2f2-863b65e691b3` | 109328862 | `2d1c81023422a1de9212fd5a3eb5d1a4` | Buffer edge |
| N24_E088 | `2cc97d7a-40f0-4fe6-b99d-4febd6848630` | 109724437 | `bf178c413d13bbfa3c6d934596ddd7b4` | |
| N24_E089 | `5780c219-d58c-41e8-a185-01292757ade6` | 109908234 | `ecc842a8d97e1545d62052816263fae4` | |
| N24_E090 | `51e6b4ee-db61-4d2f-b165-eb793fd33e1a` | 109780701 | `2b45d8b2c53364509348756f37a3d136` | |
| N24_E091 | `9142beed-9e41-4def-833c-ec7076a229bc` | 109797111 | `dd1231a71faa8bb0d2417fd7084cc793` | |
| N24_E092 | `acfa73bd-e015-49aa-9977-d10a6a55e9e9` | 109708888 | `29fdd46004348e50c2771753c4b201a5` | |
| N25_E087 | `21032fb4-ae41-441d-b1b4-dc082c762fc3` | 109634641 | `bfe91db6d0c8cd75ab2bc186f5ab801c` | Buffer edge |
| N25_E088 | `d62d177d-d7d6-4e9a-a455-40779e1c0717` | 109513611 | `1c36d782d3f9cc4bde53ba6f8e1b3fcb` | |
| N25_E089 | `2dc994a1-f503-4691-b521-aab1c0da7652` | 110008190 | `9ca4e086ee66829b99c45af2c9a46362` | |
| N25_E090 | `5a2ec45f-6982-4835-a1fc-9717ecb110d5` | 109596872 | `750900bc97a597acbfcc8d80fcae2be8` | |
| N25_E091 | `8c0c261f-5e2e-4355-b1f1-3e26d09055f8` | 109683865 | `cf420415e5b2d820ff68aa9d73ee4a36` | |
| N25_E092 | `63724dbd-33d5-4268-addb-c2d1d39deaa6` | 109515987 | `94ab80183fa9b7fe5bda063cfc3a1dc9` | |
| N26_E087 | `9b158f75-9074-424a-996d-31d73499f3db` | 109675656 | `7202644b335cf73f09a2079b515b57c6` | Buffer edge |
| N26_E088 | `88ff4243-0d70-40a8-831f-d97e6f9e8e18` | 109611092 | `dfa7d0c28dbad9a3947c30aeae8aec39` | |
| N26_E089 | `0b74c285-ca0f-424e-b623-79d321d863d7` | 110112985 | `8596af4dd17013fc451fd3818007e9c0` | |
| N26_E090 | `58ff93cc-9dd7-492b-aad0-45ffd25ab644` | 110205153 | `ce05b28d0304b342042612d087a8389b` | |
| N26_E091 | `6e2c5a74-33bf-439e-8c89-89c7fa8984b4` | 109999085 | `bc204c0e86ffd6cac11ea2d49bc11453` | |
| N26_E092 | `41f2203f-1a5b-4f52-b3d0-643070f70214` | 109833575 | `fdb8455de996c01166b58b488fe6197a` | |

Catalogue `ContentLength` of the two acquired zips is 221,179,179 bytes. The other 36
latest-edition zips sum to **3,949,817,404 bytes**. That figure is the catalogue's
declared zip size. It is not a measured download and it is not the unzipped raster size.

## Processing requirements, from the Bandarban pilot

A national tileset would follow the same scientific constraints as the pilot, at national
extent:

- Heights stay geoid-referenced until `h = H + N` using `us_nga_egm08_25.tif`. A constant offset is refused.
- Delivery stays versioned heightmap releases on the external data root. [TERRAIN_ARCHITECTURE.md](TERRAIN_ARCHITECTURE.md) forbids one nationwide physical mosaic. `bandarban-2024-1-v2` is not edited to become the national set.
- Quantized-mesh is still the intended production mesh. It is not what the pilot publishes.
- Each zip also carries quality layers. A working directory is larger than `ContentLength`.
- `assert_space` still requires a 2 GiB reserve. The internal-disk guidance in [STORAGE.md](STORAGE.md) is unchanged: about 10 GiB free before an image build, and unsafe under about 5 GiB.

## Licence (COP-DEM-GLO-30-F)

Source: official PDF
`https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf`
(stored locally; SHA-256 in [COPERNICUS_DEM.md](COPERNICUS_DEM.md)).

| Topic | Finding from the licence text |
| --- | --- |
| Product covered | Copernicus WorldDEM-30 / COP-DEM-GLO-30-F. WorldDEM-10 is excluded |
| Rights (Art. 4) | Non-exclusive worldwide rights: reproduction; distribution; communication to the general public; adaptation, modification, and combination with other data |
| Cost (Art. 5) | Free of charge |
| Attribution (Art. 6) | Required notice for unmodified and modified / derived products (the project already uses the “produced using …” form for terrain) |
| Liability (Art. 6–7) | “As is”; no endorsement impression; subsequent users must see the Copernicus non-liability sentence |
| IPRs (Art. 9) | User does not receive IPR title to the DEM |

**Platform policy (separate from the licence text):** this project has **not** set
`approved_public`, has **not** completed GOV-01 legal review, and does **not** host public
terrain. Licence rights are not the same as government certification or an internal
publication decision.

## Resource assessment (30 October 2026)

| Resource | Reading | Consequence |
| --- | --- | --- |
| External data volume | about 1,851 GiB free | The ~2.76 GiB land-cell zips (and the wider 3.88 GiB buffered set) fit |
| Internal disk | about 7 GiB available (`df -g`) | Below the 10 GiB comfort line for an image build |
| Swap | ~6.7–7.2 GiB used of 8 GiB | A national raster job is not safe on this machine tonight |
| Credentials | CDSE download plus CCM registration, required by the existing acquisition code | Not exercised. No product bytes were requested |
| Release | `bandarban-2024-1-v2` | Not opened for write |

**Acquisition is not started.** External capacity is enough for the zips. This 8 GiB Mac
is not a safe processing host for a 27-cell national run tonight.

`enumerate_catalogue` now raises `AcquisitionError` if a page cap is hit while
`@odata.nextLink` is still set. This inventory was under that cap (304 products, page size
50, cap 20). The default cap of 8 pages also covers 304 products. A later edition set
larger than 400 products has to raise the cap or the call fails closed instead of writing
a partial catalogue.

## Scientific limits

GLO-30 heights are a 2011–2015 DSM, edited, on EGM2008. The handbook's accuracy figures
are global means. They are not a Bangladesh error budget. Forest, slope, and built-up
areas are where the handbook says the ICESat comparison is less reliable. Successful
rendering of the Bandarban pilot is not scientific validation. The tiles are not flood
depth, irrigation design, drainage design, river bathymetry, or parcel elevation.

GEO-12 stays `IMPLEMENTED` / `TESTED` / validation `NOT_STARTED`.

## Architecture for an 8 GiB Mac

Safe pattern (derived from the Bandarban pilot, not a measured national run):

1. Keep all rasters, scratch, and releases on the external volume (`assert_space`, UUID check).
2. Process **one cell at a time** (or one district clip), then free scratch before the next.
3. Do not build a nationwide physical mosaic. Publish versioned heightmap releases.
4. Do not run Docker image rebuilds in the same window as DEM processing.
5. Prefer a machine with ≥16 GiB RAM (or remote workers) for a multi-cell batch. On this
   Mac, only a single-cell trial is a candidate, and only when swap is calm and internal
   free space is ≥10 GiB.

Peak temporary storage is not measured for 27 cells. The Bandarban path used job-scoped
scratch under `scratch/terrain` plus quality layers inside each zip. Budget **at least**
zip size + uncompressed GeoTIFF + quality layers + tile staging per cell before starting,
and re-measure on the first new cell.

## Validation methodology (planned; not executed)

1. Catalogue MD5 (or algorithm named by CDSE) on every zip before unpack.
2. GeoTIFF SHA-256 after extract (as for the two Bandarban cells).
3. Structural tile checks: byte size, `layer.json` hash, sample posts vs independent
   heightmap decode (as in Phase 2 validation).
4. Scientific validation (GEO-12) separately: compare against Survey of Bangladesh
   benchmarks or a cited independent altimetry product after its licence clears GOV-01.
   Handbook global LE90 figures are **not** that validation.

## Estimated effort (Stage 2D-D, after an approved acquisition plan)

| Step | Estimate | Depends on |
| --- | --- | --- |
| Reviewed acquisition plan + credentials check | 0.5 day | Legal note that internal ingest is in scope |
| Download + verify 25 remaining land cells | 1–2 days wall time | CDSE/CCM; external disk; no parallel heavy builds |
| Single-cell processing trial on calm hardware | 1 day | Free RAM/swap; existing pipeline |
| National tiled release(s) + registry + tests | 3–5 days | Trial success; do not touch Bandarban v2 |
| Documentation + internal QA only | 1 day | Release hashes |
| Scientific validation | Separate work package | Independent control data |

These are engineering estimates, not commitments.

## Step 1 trial (31 Oct 2026) — BLOCKED BEFORE ACQUISITION

Status file on the data root:
`scratch/terrain/2d-d-trial/STEP1_STATUS.json`.

### Inventory verification

| Check | Result |
| --- | --- |
| National land cells (PostGIS ∩ COD-AB divisions) | **27** confirmed |
| Already on disk | `N21_E092`, `N22_E092` (zip MD5 and GeoTIFF SHA-256 match [COPERNICUS_DEM.md](COPERNICUS_DEM.md)) |
| Missing | **25** |
| Stored `catalogue/products.json` | Pilot-era (2026-10-19): **2** grids only. Not the national inventory |
| Live CDSE check for selected cell | Pass (see below) |
| Licence / CRS / vertical | COP-DEM-GLO-30-F; EPSG:4326; EGM2008 (EPSG:3855). Unchanged |
| Geoid grid | `us_nga_egm08_25.tif` SHA-256 `4191d471…ef17a` present |
| `bandarban-2024-1-v2` | Untouched |

### Selected trial cell

**`N20_E092`** — product `a5862ed5-2d5b-4b6a-bb80-b0520473c012`, edition `2024_1`,
`ContentLength` 110,100,654, catalogue MD5 `a5194f2d78c9796d921abf9320b83c6d`, BLAKE3
`a790a3a114bd74d959595282c7362864caad9defe8ddfd561d056370d800dc62`.

Live CDSE `Products(id)` (31 Oct 2026) matched the research row: `gridId=N20_E092`,
dataset `COP-DEM_GLO-30-DGED/2024_1`, footprint 92–93°E / 20–21°N.

Rationale: intersects Bangladesh (192.52 km², Cox's Bazar `BD2022` only); smallest land
area among the 27 cells; full catalogue integrity fields; coastal southern edge exercises
water/DSM behaviour; independent of the Bandarban release so there is no temptation to
overwrite `bandarban-2024-1-v2`.

### Why acquisition and processing did not start

1. **Memory/swap.** Approx free RAM ~0.17 GiB; swap ~8.6 GiB used of 9.2 GiB. Internal
   free ~6 GiB. Unsafe for unpack + EGM2008 convert + heightmap generation.
2. **Credentials.** `CDSE_USERNAME` / `CDSE_PASSWORD` are not set in `.env`. Official
   OData `$value` download cannot run.
3. **TMPDIR.** Default temporary directory is on the internal Data volume. A future trial
   must set `TMPDIR` under `/Volumes/2TB/Bangladesh-Digital-Twin/scratch/terrain/2d-d-trial/tmp`.

No product bytes were downloaded. No experimental tileset was written.

### Preflight re-check (31 Oct 2026, acceptance pass) — still BLOCKED

Host `bdtwin terrain preflight --cell N20_E092` (no download):

| Gate | Result |
| --- | --- |
| Status | **BLOCKED** |
| Volume UUID | OK `EEE2F25F-3236-361A-B097-6FFF7AF72E97` |
| External free | ~1.85 TiB (OK; ≫5 GiB floor) |
| Internal free | ~5.2 GiB (at floor; below 10 GiB comfort) |
| Swap used ratio | **0.88** (was ~0.93–0.96 earlier) — still >0.75 |
| RAM available | ~1.5 GiB reported by preflight |
| Geoid | Present |
| Credentials | **Not configured** (`CDSE_*` empty in `.env`; separate from CDSE website reachability) |
| Peak memory known | false; `limited_trial_approved` false |
| Scratch | `/Volumes/2TB/Bangladesh-Digital-Twin/scratch/terrain/2d-d-trial/N20_E092` |
| Config | `trial-N20_E092-2024-1` / Cox's Bazar `BD2022` |

Do **not** resume DEM download/processing until swap ≤0.75, credentials are set, and an
operator reviews the unknown peak-RAM gate. A calm restart may help swap; not performed
in this pass.

### Step 1C readiness (31 Oct 2026) — acquisition NOT authorized

Host preflight again (no download/process):

| Gate | Result |
| --- | --- |
| Status | **BLOCKED** (swap used ratio **0.77** > 0.75) |
| Internal free | ~8.4 GiB (floor OK; comfort warning) |
| External free | ~1.85 TiB |
| Credentials | Still missing |
| Peak memory | Still UNKNOWN |
| CDSE website | Up (not maintenance HTML in probe) |
| CDSE catalogue `Products(id)` | Up; live ContentLength/gridId match inventory |
| CDSE identity OpenID | Up |
| CDSE download `$value` | Up; **401** without token (expected) |
| One-cell acquire CLI | **Implemented in Step 1D** (`bdtwin terrain acquire --cell`); pilot `bdtwin acquire copernicus` must not be used for N20_E092 |
| One-cell verify / process CLI | **Implemented in Step 1D** (`terrain verify`, `terrain process`) |
| Real DEM bytes in Step 1D | **Not downloaded / not processed** (implementation + mocked tests only) |

See updated [TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md).

### Recommended architecture — Step 1B prepared (31 Oct 2026)

Cell-by-cell processing into **separate versioned releases** (for example
`trial-N20_E092-2024-1-vN` under `scratch/terrain/2d-d-trial/…` then
`processed/terrain/releases/`). Use district or cell clips snapped to the source lattice.
Do **not** build a nationwide physical mosaic.

**Step 1B (pipeline preparation, no download):**

| Item | Location / command |
| --- | --- |
| Job config | `n20_e092_trial_config()` in `app/etl/terrain_config.py` |
| Bandarban default | `bandarban_job_config()` via `process_terrain_preview` (unchanged) |
| National catalogue snapshot | `raw/copernicus-dem-glo30/catalogue/national_inventory_2024_1.json` (pilot `products.json` preserved) |
| External scratch | `scratch/terrain/2d-d-trial/` + `TMPDIR`/`GDAL_TMPDIR`/`CPL_TMPDIR`/`PROJ_USER_WRITABLE_DIRECTORY` |
| Preflight | `bdtwin terrain preflight --cell N20_E092 [--operation acquire\|process]` |
| Credentials (safe) | `bdtwin terrain credentials` |
| Acquire / verify / process | `bdtwin terrain acquire\|verify\|process --cell N20_E092` (Step 1D) |
| Operator runbook | [TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md) |

No product bytes were downloaded in Step 1B or Step 1D. No experimental tileset was written.

### National resource estimate (still an extrapolation)

Until one cell is measured on calm hardware, use catalogue sizes only:

| Item | Estimate | Basis |
| --- | --- | --- |
| Remaining download (25 cells) | ~2.56 GiB | Sum of catalogue `ContentLength` |
| Uncompressed DEM GeoTIFFs (25) | ~1.2 GiB | 25 × ~52 MB (Bandarban extracted size) |
| Quality layers / package overhead | Unknown | Present in zips; not measured separately |
| Temporary per-cell scratch | ≥ 0.3–1 GiB | Zip + DEM + geoid window + tile staging (Bandarban-order guess) |
| Peak RAM | Unknown on this machine tonight | Trial blocked; prefer ≥16 GiB host or one-cell-only when swap is calm |
| Wall time (25 cells, serial) | Unknown | Linear guess only after one measured cell |

Label: **estimate**. Do not authorize bulk acquisition from these figures alone.

## Dependency-ordered next milestone (2D-D)

1. Free RAM/swap until swap used ratio ≤0.75 and several GiB RAM are free; prefer ≥10 GiB
   internal free. Confirm with
   `bdtwin terrain preflight --cell N20_E092 --operation acquire`.
2. Set `CDSE_USERNAME` / `CDSE_PASSWORD` in `.env` (CCM-capable account). Confirm with
   `bdtwin terrain credentials`. Do not commit them.
3. Confirm external scratch + temp env under `scratch/terrain/2d-d-trial/` (enforced by
   acquire/process CLIs and `process_terrain_job`).
4. `bdtwin terrain acquire --cell N20_E092 --expected-product-id a5862ed5-2d5b-4b6a-bb80-b0520473c012`
   then `bdtwin terrain verify --cell N20_E092`.
5. `bdtwin terrain process --cell N20_E092 --limited-trial-approved` after process
   preflight; record peak RAM, swap, scratch, and wall time. Do not publish.
6. Only after a successful measured trial: decide whether bulk acquisition of the other 24
   missing land cells is safe.
7. Later: GEO-12 scientific validation and GOV-01 public decisions. Never overwrite
   `bandarban-2024-1-v2`.

See [TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md).

## Research still required

| Missing information | Why it is required | Authoritative source | Tasks that wait |
| --- | --- | --- | --- |
| Calm-machine peak RAM/swap/scratch for `N20_E092` | Step 1 trial blocked; no measured scaling basis | One-cell trial after credentials + resource gate | Bulk acquisition authorization |
| CDSE/CCM credentials in the local `.env` | Official `$value` download requires them | CDSE account with CCM registration | Any new cell download |
| BLAKE3 for land cells other than `N20_E092` | Only MD5 + ContentLength + product id were verified for most cells | CDSE Attributes / live Product check | Stronger national integrity policy |
| Independent vertical control in Bangladesh | Handbook figures are global. GEO-12 needs a local comparison | Survey of Bangladesh benchmarks, or a cited altimetry product with GOV-01 licence review | GEO-12 scientific validation |
| Legal review of COP-DEM-GLO-30-F for government use / public tiles | Licence rights ≠ platform approval | Legal reviewer vs stored PDF | Public terrain, GOV-01 |
