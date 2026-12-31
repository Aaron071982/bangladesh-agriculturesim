# Milestone I: map-centred unit profiles and district simulations (design)

Status: **approved by the user, 31 Dec 2026**. Date: 31 Dec 2026. Branch: `worktree-milestone-i-map-profiles`.
The assistant ("Ask the Twin") is a separate project designed after this one.

## 1. Intent

Make the map the centre of the product. Every one of the 64 districts and 507 upazilas opens a
sourced profile, the map can be coloured by any metric that has data, and a scenario can be run
for all 64 districts and read district by district.

**Goals:** sections A to D of the brief, on the existing stack.

**Non-goals:** visual redesign (Milestone H's restyle stays reverted); new services; upazila-level
simulation or cropland-share allocation; DEM downloads; re-estimating model sensitivity (see 9);
the assistant.

**This fails, even if it works technically, if** a value appears without source, unit, data nature
and period; a district value looks like an upazila measurement; a missing value looks like a low
value; or existing pages change appearance.

## 2. Lessons from Milestone H

The revert commit records no reason, so these are inferences from the diffs.

| Likely fault in H | What this design does |
| --- | --- |
| Map opens at zoom 6, where tiles hold only divisions; H matched colours on district codes, so the first view was all "no data" | Tiles can be requested by level (4.1) |
| Second API replica and Nginx on a 3.8 GB Docker VM; workers cut 14 minutes later | No new services |
| Follow-up set `allkeys-lru` on the Redis that also holds the scenario queue, so queued jobs could be evicted | Redis stays queue-only; caches are in-process |
| 41 files in one commit, mixing restyle, map and infrastructure | One concern per commit; existing pages screenshotted before and after |

## 3. Approaches considered

**Profile storage.** (a) One wide row per unit; (b) one row per unit and metric; (c) compute on
request. **Chosen: b.** Landscape values come from four datasets, and only (b) lets the database
require source, unit, period and data nature on each value. (c) is too slow for raster work.

**District shapes at low zoom.** (a) Optional `level` on the existing tile endpoint; (b) a GeoJSON
source; (c) open at zoom 7. **Chosen: a**, agreed in conversation. It reuses stored shapes. (b)
duplicates geometry in the browser; (c) does not fit the country on screen.

**Results map.** Opens on absolute change in tonnes, with a Δ% toggle and the hatch rule as
written: **the user's decision**.

## 4. Data and API

### 4.1 Tiles
`GET /spatial/tiles/admin-boundaries/{version}/{z}/{x}/{y}` gains optional
`level=division|district|upazila`. Without it, responses are byte-identical to today (tested).
With it, only that level is returned, from the existing `admin_unit_simplified` rows. No geometry
is recomputed or rewritten.

### 4.2 Table `admin_unit_metrics` (Alembic, reversible)
Columns: `admin_unit_id`, `metric_code`, `value`, `value_text`, `unit`, `period_label`,
`data_nature`, `dataset_id`, `ingestion_run_id`, `null_reason`, `method_note`, `is_demo`.
Unique on (`admin_unit_id`, `metric_code`). A check requires exactly one of `value`, `value_text`
or `null_reason`. The API role gets SELECT; the ingest role upserts (it has no DELETE).

### 4.3 CLI `bdtwin ingest unit-profiles`
One-shot, one polygon at a time, for the 64 + 507 units of `cod-ab-bgd-v03`. Each run records
input checksums and code version in `ingestion_runs`. A re-run with unchanged inputs gives
identical values.

| Metric | Method |
| --- | --- |
| `area_km2` | Stored full-resolution geometry in EPSG:6933; compared with the source area as QA |
| 11 WorldCover shares | Windowed reads of the six source COGs, cell-centre rule, pixels weighted by cos(latitude) because the grid is in degrees. Unclassified share is reported so the total is 100% |
| River length, density | HydroRIVERS clipped to the unit, geodesic length. This is a modelled network, not surveyed channels |
| Max stream order | Highest `ORD_STRA` (Strahler) in the unit |
| Elevation min/mean/max | See below |
| Landscape type | See below |

**Elevation.** `bandarban-2024-1-v2` stores heights above the WGS84 ellipsoid. The CLI reads its
zoom-12 posts without modifying them and subtracts the EGM2008 undulation to give approximate
height above mean sea level. Only units 100% inside the release get values: **Bandarban district
and its 7 upazilas**. Others are NULL with the reason, including partly covered ones (Ramu is
99.6% covered). It is labelled an estimate from a surface model with posts about 75 m apart,
not survey-grade.

**Landscape type.** Thresholds live in one documented config file; first match wins:

| Type | Starting rule |
| --- | --- |
| Mangrove / coastal | mangrove ≥ 10% |
| Urban / built-up | built-up ≥ 25% |
| Water and wetland | water + herbaceous wetland ≥ 30% |
| Tree-cover dominated | tree cover ≥ 50% |
| Cropland dominated | cropland ≥ 50% |
| Mixed | otherwise |

I avoid "hill forest" and "haor": land cover alone cannot show hills, or tell a haor from a river.
Thresholds may be tuned once the real distribution is known; changes are documented. The UI says
"Descriptive classification from WorldCover 2021, not an official agro-ecological zone".

### 4.4 Metric registry and endpoints
One server-side registry defines each metric's label (EN/বাংলা), unit, period rule, data nature,
dataset and available levels. Profile and map both read it, so their numbers cannot disagree.

- `GET /admin-units/{code}/profile`: as in the brief. Every field carries value, unit, period,
  data nature, dataset slug and citation, or a NULL reason. For an upazila, district datasets sit
  under `parent_district`.
- `GET /map/metrics`: the catalogue, with available levels and periods.
- `GET /map/metrics/{id}?level=&period=`: values by code for colouring.

Both follow the existing audience and token checks. The in-process cache is small and bounded, and
its key includes the latest ingestion and simulation run ids, so new data is never hidden.

**Where the data differs from the brief**

| Requested | What exists | Design |
| --- | --- | --- |
| Heat days | One heat-stress yes/no flag per month | "Heat-stress months, 2025 (of 12)" |
| Coarse-rice price YoY | Latest month (2026-11) has no year-earlier match. 2026-10 has 27 districts | Use the latest month with matched pairs, name it, and leave the rest NULL |
| Flooded cropland | 10-day periods, 2025-08 to 2026-12 | Latest period by default, with a period selector |
| Upazila colouring by crops, climate, prices | District-level only | Upazilas show "No verified data"; the UI offers the district level |

## 5. Map interface

- **Colouring:** `setFeatureState` on the level tiles. Fill patterns cannot use feature state, so
  hatching is a constant-pattern layer whose opacity does.
- **Legend:** five classes, quantile or equal-interval. Ties collapse, so a uniform metric shows
  one class. "No verified data" is always listed, and its hatch differs from the simulation hatch.
- **Levels:** division / district / upazila switch. Divisions are for navigation and are not
  coloured, because no division values are held. Zooming changes level automatically, but only to a
  level where the chosen metric has data; a manual choice holds until reset.
- **Selection:** tooltip, breadcrumb, fitBounds; reduced-motion settings respected.
- **Panel:** docked on desktop, sheet on mobile. Tabs: Overview, Landscape, Crops, Climate & water,
  Markets, Simulations, Sources. Existing `MetricSlot` placeholders are replaced where data exists.
- **District values in an upazila panel** sit in a separate block labelled "District-level value
  (Bandarban)".
- **Compare:** up to three units, same metrics and units, shared via the URL.
- **Code:** `NationalMap.tsx` (574 lines) is split into focused hooks and components as needed.
- **3D view** keeps working as today; colouring applies to 2D only.

**Astryx.** `@astryxdesign/core`, its `@stylexjs/stylex` peer and `theme-neutral` are added to
`apps/web`. The layer order goes above the Tailwind import and the Tailwind bridge is left out, so
current classes keep their meaning. This is its own commit, with before/after screenshots of
every existing page.

## 6. Simulations by district

- **Scope:** Scenario Lab gains "All 64 districts". `simulation_runs` gains `parent_run_id`,
  `admin_unit_id` and a run kind. Child runs are hidden from the normal scenario list.
- **Fan-out:** the existing worker creates 64 child runs and queues them. The last to finish
  aggregates under a row lock. Finished children are skipped on retry, and a restarted worker
  re-queues unfinished ones. Without Redis, it runs inline as today.
- **Seeds:** every child uses the parent's seed, so a district's result equals the same scenario
  run for that district alone. REPRO-01 is tested on the whole batch.
- **National result:** area, production and volume are summed; yield is area-weighted; the food
  balance is recomputed once from the summed production. Intervals add the 64 districts draw by
  draw. This treats district errors as fully correlated, which is conservative, and the UI says so.
- **No invented baselines:** today the engine substitutes fixed numbers when crop, water or food
  balance data is missing. That fallback is removed; the run fails with a reason, and tests get
  real fixtures. If any district fails, the national total is NULL with the count.
- **Limits:** one all-district batch at a time (409 otherwise), plus the existing role checks,
  rate limit and audit events.

**Results map.** Opens on change in production (tonnes), with a Δ% toggle and a metric selector.
A district is hatched "change not distinguishable from zero" when its baseline lies inside the
scenario's 95% interval. Metrics with no modelled interval (area, subsidy outlay) say so and are
not hatched. The engine's national food-balance rows are not offered as district metrics. This
note is always visible:

> The current engine uses mostly uniform national coefficients (heat, subsidy, area, price), so
> differences between districts mainly reflect baseline production and water balance.

Measured on the 64 Boro baselines: +1°C hatches 64 of 64 districts, +2°C 35, +3°C 1.

Upazila panels show the parent district's result, labelled as district-level.

## 7. Constraints

- 8 GB Mac; Docker VM 3.8 GB, shared with the user's Supabase containers, which are left alone.
  Memory figures will state what else was running.
- The worktree reuses the `bdtwin` Compose project, so its containers mount the worktree while this
  is in progress. A database backup is taken before the migration.
- All new strings in EN and বাংলা. Upazilas have no Bangla names, so the English name is shown.
- Outputs keep `supports_causal_claims = false`; nothing is marked scientifically validated.

## 8. Testing and acceptance

- **ETL:** synthetic raster with known class counts, a unit spanning two rasters, latitude
  weighting, datum correction, partial coverage gives NULL, idempotent re-run.
- **API:** all 571 profiles checked for source, unit, period or NULL reason; district data never
  outside `parent_district` for upazilas; default tiles byte-identical.
- **Batch:** reproducibility, child equals standalone run, crash and retry, failed district,
  aggregation arithmetic.
- **UI:** unit tests plus the Playwright journey in the brief, desktop and mobile, with no new axe
  violations.
- **Measured:** warm metric switch under 300 ms on this Mac, ETL peak memory, batch wall time and
  peak memory.
- `make check` after each step, `make ci` and a security review before completion.

## 9. Tracked follow-up (not in this milestone)

New matrix row **SIM-10**, `NOT_STARTED`: estimate district-specific heat and water sensitivity from
2012-13 to 2023-24 district yields and NASA POWER climate. Adopt it only if it beats the current
engine in time-aware backtests. Update the model card and keep `supports_causal_claims = false`.
Twelve seasons per district is a short record, so partial pooling across districts is the likely
starting point, and "no improvement" is a valid outcome.

## 10. Left to the builder

File layout, component choice within Astryx, colour ramps (must pass contrast and colour-vision
checks), cache size, and which stored simplification tier to use at low zoom.
