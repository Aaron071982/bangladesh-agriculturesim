# Phase 2 completion report — Milestone 2E (30 Oct 2026)

**Milestone 2E: IMPLEMENTED.** The seven Part 23 activities and the WCAG 2.2 AA audit were
carried out and are evidenced below.

**Post-2E stabilization (same day): source complete. PRODUCTION REBUILD — BLOCKED BY RESOURCES.**
Stored-path escapes are rejected in the API. The district listbox and the "Phase 1 prototype"
banner are fixed in source. The running web image is still
`sha256:b071af4cee58eb5101e2907f483c9716a791bc9fc78f45780d7e0b82cb4475a4`. Details are in
section 19.

**Phase 2: PARTIALLY_IMPLEMENTED — BLOCKED.** Critical exit criteria remain open. This report
does not claim scientific validation, legal approval, WCAG conformance, or government
certification.

Nothing was committed or pushed. The Bandarban release was not modified. National DEM data was
not acquired. Phase 3 was not started. The production image was not rebuilt.

These six statements are independent:

| Question | Result |
| --- | --- |
| Engineering implementation of 2A–2D, plus this validation pass | Milestone 2E implemented. Phase 2 still blocked |
| Automated testing | Complete for the suites that exist. Results below. No failing test was excluded |
| Accessibility audit | Performed. Not a conformance claim. A11Y-03 stays IN_PROGRESS |
| Scientific validation | GEO-12 remains NOT_STARTED |
| Legal approval | GOV-01 remains BLOCKED. Statuses were not changed |
| Government certification | Not claimed. Separate from this milestone |

## 1. Original Phase 2 objectives

Phase 2 is the national geographical digital twin: verified boundaries, a real 2D map, layer
management, and a 3D view, without starting crop intelligence (Phase 3). The 18 October 2026
specification, Part 23, sequences that work as 2A spatial foundation, 2B national 2D map, 2C
geographical layers, 2D 3D digital twin, and 2E validation and stabilization.

Part 24 says Phase 2 is complete only when all twenty exit checks hold. If a critical
requirement is blocked, the status is **PARTIALLY_IMPLEMENTED — BLOCKED**. Government boundary
certification is a separate institutional gate.

## 2. Milestones 2A–2E

| Milestone | What it is | State entering this report |
| --- | --- | --- |
| 2A | Spatial data foundation: schema, catalog, COD-AB import, geometry QA | Implemented and rechecked |
| 2B | MapLibre national map, district selection, ADM3 drill-down, search, drawer | Implemented; production tests passed |
| 2C | Layer registry, attribution, HydroRIVERS, WorldCover, raster tile path | Implemented internally. Not approved for public redistribution |
| 2D | CesiumJS, 2D/3D sync, internal Bandarban heightmap `bandarban-2024-1-v2` | Visualization validated 30 Oct 2026. Release immutable |
| 2E | Part 23 validation and stabilization, plus this WCAG audit | Implemented by this record |

Stage 2D-D (regional or national terrain preview) sits inside Milestone 2D. Milestone 2E
did not start it and did not acquire a national DEM. A 30 October 2026 priority correction
later opened 2D-D as catalogue research. See §20. 2D-D and Milestone 2E remain different
work packages.

## 3. Requirements coverage

The matrix still lists **144** requirements (60 cross-cutting + 84 module rows). None were
removed or renumbered. Implementation and test totals stay **45 implemented**, **42 tested**,
**0 scientifically validated**. A11Y-03 moved from NOT_STARTED to IN_PROGRESS on both the
implementation and test columns. That does not increment the tested total, because IN_PROGRESS
is not TESTED.

Left open on purpose:

| ID | Status | Why it stays open |
| --- | --- | --- |
| GEO-09 | BLOCKED | No approved basemap |
| GOV-01 | BLOCKED | No legal review. Technical gates were checked; approval was not granted |
| GEO-12 | IMPLEMENTED, TESTED, validation NOT_STARTED | Rendering the heightmap is not scientific validation |
| GEO-14 | NOT_STARTED | Multi-year timelines are not implemented |
| A11Y-04 | IN_PROGRESS | `name_bn` exists; the UI is English-only |
| A11Y-03 | IN_PROGRESS | Audit done; conformance not claimed; live screen reader not run |
| Stage 2D-D | Research recorded 30 Oct 2026; acquisition not started | Not a matrix row. See §20. Milestone 2E did not authorize a download |

## 4. Real-data integrity

Rechecked read-only against `/Volumes/2TB/Bangladesh-Digital-Twin`. Sources and the release
directory were not written.

| Check | Evidence |
| --- | --- |
| Volume | UUID `EEE2F25F-3236-361A-B097-6FFF7AF72E97` matches `.volume-identity.json`. Readiness `data_volume` ok |
| 8 / 64 / 507 | `GET /api/v1/admin-units?level=` totals, HTTP 200 |
| WorldCover | All six Map COG SHA-256 values match `SPATIAL_DATASETS.md` |
| HydroRIVERS | Asia zip SHA-256 `29780b0a75f90024f22e7e2029e5e3045f7325cda0528db65c5cc4c864b98525`, 90,510,995 bytes |
| Copernicus DEM | `N21_00_E092_00` SHA-256 `efe66981…b79a`; `N22_00_E092_00` SHA-256 `f148dde5…e02a`; 51,897,972 bytes each |
| EGM2008 | `us_nga_egm08_25.tif` SHA-256 `4191d471…f17a`, 80,585,622 bytes. GeographicLib evidence JSON SHA-256 `4a7f4611…5c22` |
| Release `bandarban-2024-1-v2` | 755 tiles, every tile 8,452 bytes, tiles + `layer.json` = 6,384,637 bytes, `layer.json` SHA-256 `3ed97311…bd0f` |
| Failed v1 | `QA_FAILED.json` present. Live `layer.json` returns 404 |

Import verification is not a new geometry-to-publisher diff, not GEO-12, and not certification.
WorldCover class 40 remains cropland, not rice. The release is a DSM converted with
`h = H + N`, not bare earth.

## 5. Functional testing

| Suite | Result |
| --- | --- |
| `models`: ruff, format, mypy, pytest | Passed. **7 passed** |
| API ruff and `ruff format --check` | Passed |
| API mypy | Passed on 78 files after two `unit_settings` parameters were annotated `Settings` |
| API pytest | **146 passed, 1 skipped**, 10 warnings, 23.28 s |
| Web eslint, `tsc --noEmit`, vitest | Passed. **52 passed** (9 files), including a second run after the listbox edit |
| `verify_storage_cutover.py` | `status=ok` |

The skipped API test is `tests/test_openapi_export.py`: the frontend contract is not mounted in
the API container. `make openapi-check` is the intended cover; it was not re-run as a separate
production step. The skip is reported, not hidden.

Warnings that did not fail the run: Shapely `ops.transform` deprecation in HydroRIVERS ingest,
and Alembic's inability to compare two `gin_trgm_ops` index expressions.

The first web eslint run failed on `react-hooks/refs` in `NationalMap.tsx` and `CesiumEngine.tsx`
(pitch written during render). The writes moved into effects. Lint then passed. That change is
source-only.

## 6. Production testing

Server: `bdtwin-web-prod-1` on `127.0.0.1:3000`, image
`sha256:b071af4cee58eb5101e2907f483c9716a791bc9fc78f45780d7e0b82cb4475a4`.
API readiness 200: PostGIS 3.5.3, migrations at `c2e0a11a7e25`, Redis ok, MinIO ok, data volume ok.
Playwright used `E2E_BASE_URL` so it did not build or start another server. Workers: 1.
Browsers from the external scratch path.

**24 passed, 8 skipped, 0 failed, 1.3 min.**

Desktop passed overview, navigation, hierarchy drill-down, provenance, unknown-dataset 404,
skip link, all-districts drawer, search and ADM3, focus recovery, 2D/3D switch, Bandarban tile
load, Cesium decode (992 m, −60 m, 30.6 m), ellipsoid fallback, public-route probe, and the
layer panel. The mobile-only navigation test was skipped on desktop.

Terrain samples from the production page: decoded `[992, -60, 30.6]`, observed
`[992, -60, 30.6]`. Camera `92.6093, 21.7193, 8000 m`, heading 0 / 360 treated as the same
direction. Ellipsoid height in the URL round-trip was 8,023.2 m (0.29% above 8,000). Console
and page errors asserted empty. `window.__bdtwinCesium` is not exposed.

## 7. Mobile testing

Pixel 7 project. Passed: overview, primary navigation, hierarchy drill-down, provenance,
unknown dataset, district list and drawer, layer panel, the public terrain route probe, and
mobile navigation into the map workspace.

Skipped on mobile, by existing test design: skip link, search keyboard checks, reset-map focus
recovery, 2D/3D switch, both real-terrain tests, and ellipsoid fallback. **3D terrain is
desktop-only.** This milestone does not claim mobile 3D support.

Reflow at 320 CSS pixels: `/`, `/map`, `/geography`, and `/datasets` had
`scrollWidth == clientWidth`. Data tables use `overflow-x-auto`, which is the allowed
two-dimensional exception for tables.

## 8. Accessibility audit

Method: axe-core 4.14.0 injected into the production pages, WCAG 2.2 AA tag set, plus manual
keyboard traversal, focus-outline measurement, accessible-name and accessibility-tree review,
320 px reflow, target-size measurement, and `prefers-reduced-motion: reduce`. A live
VoiceOver or NVDA session was **not** run. Automated results alone are not treated as
conformance.

Pages, desktop and Pixel 7: `/`, `/map`, `/geography`, `/datasets`, `/crops`, `/scenarios`,
`/system`, `/datasets/does-not-exist` (HTTP 404).

| Criterion | Component | Evidence | Severity | Reproduction | Remediation | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1.3.1, 4.1.2 (axe `aria-required-children`, `aria-required-parent`, `listitem`) | District `role="listbox"` | 64 `role="option"` buttons inside `li` whose parent role is listbox, so the options are not exposed as listbox children. Critical on `/map`, both viewports | Serious | Open `/map`, run axe, or inspect the district list | `role="presentation"` on the `li`. Same pattern in search results. Empty search is `role="status"` | Fixed in source. **Not in the production image** |
| 1.4.3 Contrast | Opacity percents and district rows inside the scrollport; geography and dataset tables on Pixel 7 | axe `incomplete`, not a violation: background could not be determined because another element obscures the node | Needs review | Scroll the district list or a wide table at phone width | Do not treat incomplete as a failure. `text-slate-600` on white remains the intended pair | Open, unscored |
| 2.4.7 Focus visible | Skip link and primary nav | First eight Tab stops on `/` report `outline: 3px solid` | — | Tab from `/` | None | Passed on the sampled stops |
| 2.4.3 Focus order | Home and map | Tab order starts at skip link, then banner, then primary nav, then main | — | Keyboard walk in the audit script | District list still tabs through 64 buttons. An arrow-key listbox is a larger change | Sampled pass. 64-stop list left as-is |
| 2.4.1, 1.3.1 Landmarks | App shell | Skip link, `main`, primary nav, breadcrumb on geography, layer headings | — | Production pages | None | Passed axe on non-map pages (0 violations) |
| 2.5.8 Target size | Radios, checkboxes, range, skip link | Several controls measure under 24 CSS px. Native checkbox/radio size was not restyled. Skip link is visually hidden until focused | Not scored as a failure | Measure bounding boxes on `/map` | Enlarging native controls would be a visual redesign | Exception applied for user-agent controls. Not changed |
| 1.4.4, 1.4.10 | Pages at 320 px | No page-level horizontal overflow | — | 320×640 viewport | Tables scroll inside `overflow-x-auto` | Passed for page reflow |
| 2.3.3 / 2.2.2 Motion | CSS and Cesium | Reduced motion forces CSS transitions to 0.01 ms. MapLibre already uses duration 0. Cesium `flyTo` stays 1.2 s and 0.6 s | Not an AA failure (2.3.3 is AAA; flights are under 5 s) | Emulate reduced motion, then enter 3D | Honour reduced motion in Cesium flights | Documented. Not changed |
| 1.1.1, map alternative | Map canvas and district list | Canvas name: "Interactive map of Bangladesh administrative boundaries". 64 district buttons. Terrain notice states DSM limits. Heights are not in a table | Gap for terrain values | Open 3D Bandarban with a screen reader | A short non-visual terrain summary (range, datum, three control posts) | District list exists. Terrain table not built |
| 3.3.1 Errors | Tile error and dataset 404 | Tile errors use `role="alert"`. Unknown dataset renders "Page not found" | — | `/datasets/does-not-exist` | None from this audit | 404 page had 0 axe violations |
| 4.1.2 Names | Search, layers, view mode | Search input has a visible label. Checkboxes and opacity sliders have accessible names. View mode is a fieldset with an sr-only legend | — | `/map` | None | Passed on the inspected controls |
| 3.1.1 Language | Document | UI is English. A11Y-04 is a separate requirement | — | — | Bengali UI is not this audit's fix | Unchanged |

A11Y-03 may not be marked compliant. It is IN_PROGRESS because the matrix text asks for a
manual screen reader and because the production bundle still contains the listbox defect.

## 9. Security

- Readiness requires the expected volume UUID. A missing or different disk fails closed. The
  2 GiB `assert_space` reserve was not weakened. Storage cutover check passed.
- Terrain versions that are not an active publication return 404, including `bandarban-2024-1-v1`
  and `not-a-release`.
- `GET /api/v1/spatial/terrain/..%2F..%2Fetc/layer.json` returned 404. The version pattern is
  not a path join.
- Stored keys are contained by `resolve_data_path` (section 19). URL versions still cannot
  supply a filesystem path. A parent-directory swap between the check and a later open remains
  a local TOCTOU limit. Fixing it is a storage-path change and was left out of this milestone.
- Audience is the process setting `SPATIAL_AUDIENCE`. The header `x-spatial-audience: public`
  does not make this internal server public. Public denial is
  `test_public_terrain_tiles_denied` (passed): a public test client receives 404 for terrain
  tiles. The live Playwright probe allows 200 or 404 on the internal host and does not, by
  itself, prove public denial.
- Restricted sources were not copied to a public path. Compose remains on localhost.

## 10. Licensing

Provenance and attribution are on the terrain status payload (Copernicus WorldDEM-30 credits)
and on the layer panel for boundaries, HydroRIVERS, and WorldCover. WorldCover is CC BY 4.0
and internal only. HydroRIVERS public redistribution stays blocked. `approved_public` was not
granted for terrain. GOV-01 was not edited. MinIO AGPL and the remaining legal review are still
open. No licence status was promoted.

## 11. Performance

There is no approved latency target. Numbers are measurements.

Warm Playwright on the current image: 2D→3D **1,821 ms**, 3D→2D **133 ms**, 12 terrain tile
requests in the switch test, first real-terrain paint **673 ms**, 56 tiles, levels 0–2 and
4–6 and 12, JS heap **65 MiB**. Samples matched the pinned posts. Compared with §14 of the
validation record (warm paint 1,292 ms, heap 59 MiB, 2D→3D 2,286 ms), this run is faster in
the way a hot cache is faster. It is not comparable to the cold paint of 7,728 ms. That cold
run was not repeated: after the measurement pass, swap was **9.7 GiB used of 10.2 GiB** and
internal free space was **6.79 GiB**. External free space was **1,851.40 GiB**.

API timings, n=20, warm: ready p50 15.28 ms; district list p50 12.64 ms; search p50 9.19 ms;
layers p50 6.60 ms; terrain status p50 8.22 ms; `layer.json` via the web p50 8.88 ms (earlier
5.6 ms); one z12 tile via the web p50 5.30 ms (earlier 4.3 ms). Web `/healthz` p95 was 55.5 ms
against an earlier p95 of 3.8 ms. That is a real increase on a millisecond-scale health check,
on a machine whose swap was almost full. It is not a map-regression.

The Playwright terrain test's console and page-error assertions passed, so no WebGL error was
reported in that run.

## 12. Documentation consistency

Updated: `README.md` milestone status, `docs/ROADMAP.md` (2E defined, 2D-D kept separate),
`docs/SPATIAL_DATASETS.md` (Bandarban terrain is ingested; national DEM, crops, soil,
irrigation, climate, and basemap are not), `docs/PHASE_2_VALIDATION.md` §15,
`docs/REQUIREMENTS_MATRIX.md` (A11Y-03 only), `docs/CHANGELOG.md`, and this file.

The production shell still says "Phase 1 prototype." Playwright asserts that sentence. The
image was not rebuilt, so the banner was left unchanged. It is a remaining UI inconsistency.

## 13. Known scientific limitations

Copernicus DEM GLO-30 is a digital surface model. Served heights are WGS84 ellipsoidal after
EGM2008 `h = H + N`. The pilot covers Bandarban `BD2003` plus a 0.05° buffer, z0–z12,
heightmap-1.0, no vertex normals. It is not survey-grade, not flood depth, not irrigation or
drainage design, not bathymetry, and not parcel elevation. Default exaggeration is 1.0. The
2× control is labelled display-only. Successful rendering is not GEO-12.

## 14. Open requirements

GEO-09, GOV-01, GEO-12 validation, GEO-14, A11Y-03 completion, A11Y-04, Stage 2D-D
acquisition (catalogue research is §20), deck.gl,
quantized-mesh, SEC-06 before any shared deployment, and the Phase 1 banner. The matrix still
holds the other NOT_STARTED module rows for phases 3–7. They were not narrowed.

## 15. Remaining research needs

No new dataset was required to finish this validation pass. Later work still needs:

| Missing information | Why it matters | Authoritative source | What waits on it |
| --- | --- | --- | --- |
| Written legal approval for each source, including HydroRIVERS redistribution, WorldCover government use, Copernicus public hosting, and MinIO AGPL | GOV-01 cannot be cleared from technical checks | The project's legal reviewer, against the stored licence files | Public terrain, public overlays, shared deployment |
| An approved basemap whose terms allow the intended government use | GEO-09 | The basemap publisher's licence | Replacing the neutral background |
| A scientific validation protocol for the Bandarban DSM against independent control | GEO-12 | A named domain review, not this engineering pass | Any claim that heights are validated |
| Official Bengali names where COD-AB did not supply `name_bn` | A11Y-04 | The boundary publisher or the competent authority | Bengali UI |
| Government acceptance of the boundary release | Certification, separate from import QA | The competent national authority | Any certification claim |

## 16. Legal and certification blockers

GOV-01 remains BLOCKED. No approval flag was edited. The boundary set is `approved_internal`
COD-AB v03, not a government-certified operational release. Terrain and overlays are internal.
Certification was not requested and is not implied by checksums or by Playwright.

## 17. Readiness for Phase 3

Not ready. Phase 3 is crop intelligence. Part 24 is not satisfied, GEO-09 and GOV-01 are
blocked, and GEO-12 is not scientifically validated. This milestone does not authorize Phase 3.

## 18. Recommended next actions

1. Rebuild the production web image only when internal free space and swap are safe, so the
   listbox fix and the pitch-ref lint fix are what Playwright tests.
2. Run a live VoiceOver pass on `/`, `/map`, and `/geography`, then decide whether A11Y-03
   can move. Do not mark it compliant from axe alone.
3. Obtain the legal review in GOV-01 before any public terrain or overlay URL.
4. Choose an approved basemap (GEO-09) or keep the neutral background explicitly blocked.
5. Commission GEO-12 separately. Do not treat the 992 / −60 / 30.6 m render check as that review.
6. Continue Stage 2D-D from the catalogue research in
   [NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md). Acquisition stays blocked
   until the polygon intersection, a processing plan, and safe machine resources exist.
   Leave `bandarban-2024-1-v2` unchanged.
7. The stored-path check is now in `resolve_data_path`, with tests. Rebuild the web image
   when internal free space is at least 10 GiB and swap is not already near capacity, then
   re-run production Playwright.
8. Do not start Phase 3 from this report.

## Part 24 exit checks

Scored individually from the 18 October 2026 specification. "Met" means the engineering check
holds on this internal deployment. It does not mean the phase is certified.

| # | Check | Score | Evidence |
| --- | --- | --- | --- |
| 1 | The existing application remains functional | Met | Health 200. Playwright app specs passed |
| 2 | A real MapLibre national map works | Met | Desktop and mobile map specs passed |
| 3 | All 64 districts from a verified operational boundary release are selectable | Met | API total 64. District drawer spec passed. Release is COD-AB v03, internal, not government-certified |
| 4 | Available upazilas can be browsed | Met | API total 507. Hierarchy spec and Bandarban search hits |
| 5 | Administrative hierarchy and codes are validated against the source | Met for the stored import | Counts match the imported release. A new shapefile re-diff was not run |
| 6 | Boundary versions and provenance are preserved | Met | Provenance spec passed. Version `cod-ab-bgd-v03` is on the geography table |
| 7 | Spatial APIs work | Met | `test_spatial_api.py` inside the 146. Live search, layers, and terrain status 200 |
| 8 | Vector tile delivery works | Met | Overlay ingest tests passed inside the API suite. Layer panel spec passed |
| 9 | The layer-management system works | Met | Layer panel spec. No crop data invented |
| 10 | Source attribution is visible | Met | Terrain status attribution string. Layer panel renders each layer's attribution |
| 11 | Licensed river and land-cover overlays work | Met internally | HydroRIVERS and WorldCover visible. Public redistribution remains blocked |
| 12 | A real CesiumJS 3D mode works | Met | Desktop terrain specs passed. Not claimed on mobile |
| 13 | Terrain integration works with a properly acquired source, or remains explicitly blocked | Met for the Bandarban pilot | Checksums match. National coverage remains explicitly not started |
| 14 | 2D/3D state synchronization works | Met | Switch spec, 1,821 ms / 133 ms, district kept |
| 15 | Mobile interactions work | Met for the supported surface | Pixel 7 specs passed. 3D tests skipped on purpose |
| 16 | Accessibility requirements are tested | Partial | Audit performed. Not conformant. Live screen reader not run. A11Y-03 IN_PROGRESS |
| 17 | Licensing restrictions are enforced | Met technically | Public test client 404. v1 and unknown versions 404. GOV-01 still blocked |
| 18 | Existing tests remain passing | Met | Counts in §5 and §6. One intentional API skip |
| 19 | New Phase 2 tests pass | Met | Spatial, terrain, overlay, and production Playwright tests passed |
| 20 | Documentation accurately reflects the implementation | Partial at the 2E audit | Banner text is corrected in source (section 19). The running image still shows "Phase 1 prototype" until a rebuild |

Checks 16 and 20 are partial. Checks 3 and 11 are met only inside the internal licence.
GEO-09 and GOV-01 remain blocked critical requirements. That is why Phase 2 stays
**PARTIALLY_IMPLEMENTED — BLOCKED** even though Milestone 2E's validation activities are done.

## 19. Post-2E stabilization

Status: **source complete. PRODUCTION REBUILD — BLOCKED BY RESOURCES.**

### Security root cause

`resolve_data_path` joined a relative key with `root / key`, which keeps `..` components, and
returned an absolute path unchanged when that file already existed. Terrain URL versions were
not the bug. The stored `storage_key`, and source paths inside a mosaic JSON, were.

### Fix

Relative keys and `/data/...` container keys are accepted. The `/data/` prefix is stripped and
checked again. Empty keys, NUL, backslashes, drive letters, `..`, other absolute paths, a
missing root, broken symlinks, and symlinks that resolve outside the root are rejected.
`Path.relative_to` is the containment test. In-root symlinks to existing files are followed.
Missing ordinary files are not created. Terrain bytes are read with `O_NOFOLLOW`. MinIO keys
are not passed through this function. A wrong volume UUID still fails closed.

### TOCTOU

The check and a later open are not one operation. `O_NOFOLLOW` covers the final component at
open time. Replacing a parent directory in between, and Rasterio's own open of a COG, are
still possible for someone who can already write the data volume. A directory-file-descriptor
walk was not added. That residual is not closed.

### Tests

API: ruff, format, and mypy passed. pytest **168 passed, 1 skipped** (the same OpenAPI skip).
The new 22 containment tests passed, including the live release. Web: eslint, tsc, and vitest
**55 passed**. axe-core 4.14 on the rendered listbox and search popup reported no violations.
Production Playwright was not re-run. The running image does not contain the banner or the
listbox keyboard change, so the updated assertion would fail against it.

### Accessibility and wording

District options are buttons with `role="option"` inside `li role="presentation"`, so the
listbox owns the options. Arrow Up, Arrow Down, Home, and End move focus. Tab still reaches
each button. An empty search result is `role="status"`.

**MANUAL SCREEN-READER VALIDATION — NOT PERFORMED.** VoiceOver was not started on this
machine. A human tester can: turn VoiceOver on, open `/`, confirm the banner is read as
"Phase 2 — Engineering Validated" and that it does not say the system is certified; open
`/map`, move to the district list, confirm each district name and code are spoken, confirm
arrow keys move between districts, and confirm selecting one announces the drawer. Then search
for a nonsense string and confirm "No matching administrative units" is announced.

The banner text is `Phase 2 — Engineering Validated.` It also says agricultural observations
are not loaded and that the system is not government-certified or scientifically validated.
Crop and scenario pages no longer say "Phase 1". The header still says the product is not an
official government system.

### Production and performance

Image digest: unchanged, `sha256:b071af4cee58eb5101e2907f483c9716a791bc9fc78f45780d7e0b82cb4475a4`.
Live API after the resolver change: layer.json 200, the sample z12 tile 200 and 8,452 bytes,
failed v1 404, unknown version 404, three WorldCover raster tiles 200. Release integrity in
the test: 755 tiles, every tile 8,452 bytes, layer SHA-256 unchanged.

Warm API p50: readiness 13.47 ms, layer.json 2.37 ms, tile 2.53 ms. The 2E warm API figures
were 15.28 ms, 5.72 ms, and 4.88 ms. This is the same hot cache, not a cold run, and it is
not slower. Browser paint, switch time, heap, and WebGL were not measured again.

Internal free space **6.37 GiB**. Swap **8.6 GiB used of 10.2 GiB**. External free
**1,851.40 GiB**. Project guidance asks for 10 GiB free before an image build and treats
under 5 GiB as unsafe. A web rebuild was not started. Previous production image kept for
rollback, which is this same running image.

### Still blocked

GEO-09, GOV-01, GEO-12 validation, GEO-14, A11Y-03 (no live screen reader, no conformance
claim), A11Y-04, Stage 2D-D acquisition, and the production web image. Phase 3 was not started.

## 20. Priority correction (30 Oct 2026)

[DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md) supersedes the earlier priority
sentences that set national terrain, production engineering, and certification preparation
aside. Milestone definitions are unchanged. Part 23 is still Milestone 2E. Stage 2D-D is
still a work package inside Milestone 2D.

Catalogue research, not a download, is in
[NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md): 304 `SAR_DGE_30_A4AD`
products, 38 `2024_1` cells, `@odata.count` 304. `bandarban-2024-1-v2` was not modified.
Certification preparation, not a certification, is in
[CERTIFICATION_READINESS.md](CERTIFICATION_READINESS.md).

At the time of that note, internal free space was about 7 GiB and swap was 7,227 MB used
of 8,192 MB. A production web image rebuild was not started. Public deployment was not
authorized. Matrix totals stay 45 implemented, 42 tested, 0 scientifically validated.
GOV-01 stays blocked. GEO-12 validation stays not started.
