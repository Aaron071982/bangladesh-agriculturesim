# Milestone I: Map Unit Profiles and District Simulations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every district and upazila opens a sourced profile, the map can be coloured by any metric with data, and scenarios can be run and read across all 64 districts.

**Architecture:** A one-shot CLI computes landscape metrics into a long-form table. One server-side metric registry feeds both the profile and the map endpoints. The existing Redis worker fans one batch run out to 64 district runs and aggregates them. The browser joins values to the existing vector tiles with feature state.

**Tech stack:** FastAPI, SQLAlchemy 2, Alembic, PostGIS, rasterio, shapely, pyproj; Next.js 16, React 19, MapLibre 5.24, ECharts 6, Astryx; pytest, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-31-map-unit-profiles-design.md` (approved)

## Global Constraints

- No new always-on services. Redis stays queue-only; no Redis eviction policy change; no server-side value cache (see Deviations).
- Unknown stays NULL and shows "No verified data"; nothing invented, interpolated or zero-filled.
- Every shown value carries source, unit, data nature and period. DEMO data stays badged and unmixed.
- `supports_causal_claims = false` everywhere. Nothing marked `SCIENTIFICALLY_VALIDATED`, certified or legally approved.
- `bandarban-2024-1-v2` is read-only. No DEM download or DEM processing.
- Default tile responses (no `level`) stay byte-identical.
- New UI strings in EN and বাংলা through `LocaleContext`; new UI uses Astryx where a component exists.
- `make check` green after each task; `make ci` green at the end. One concern per commit.
- Never stop or change containers outside the `bdtwin` project. Never commit `.env` or data.

## Review Focus

1. Units with islands, holes or offshore area (Bhola, Sandwip): shares plus unclassified total 100%, no crash. (Task 3)
2. Fast metric or level switching: a slow earlier response must never paint over a later choice. (Task 14)
3. Worker killed mid-batch: the batch finishes after restart, with no duplicate or missing district. (Task 9)
4. A shared link naming an unknown metric, a removed period, or a level the metric lacks: the map opens with a clear message, not blank or miscoloured. (Task 14)
5. Zero or missing baseline: Δ% is NULL with a reason, never infinite or 0%. (Task 10)

## Deviations from the design

- **No in-process server cache** (design 4.4). Latest run ids cannot prove data is unchanged, because a run row exists before its data is published. The queries return at most 507 rows, so they run on each request; the browser revalidates with an ETag. If Task 7 measures a cold profile above 500 ms, fix the query first.
- **Batch inputs are frozen up front** (design 6 left this open): all district baselines and one food balance are read in a single snapshot before any district runs.

## Commands

- API test: `docker compose exec -T api pytest <path> -q`
- Web test: `cd apps/web && npx vitest run <path>`
- All API tests share one database, so never run two API pytest processes at once. Lint, type checks, models tests and web tests may run beside them when free memory allows.

## File structure

| File | Responsibility |
| --- | --- |
| `services/api/app/services/tiles.py`, `api/v1/spatial.py` | Optional tile `level` |
| `services/api/app/db/models/profiles.py` + migration `f1b6d2c80a47` | `admin_unit_metrics` |
| `services/api/app/etl/zonal.py` | Pure raster, river and terrain statistics for one polygon |
| `services/api/app/geo/landscape.py` | Landscape thresholds and rule |
| `services/api/app/etl/unit_profiles.py` | CLI orchestration, provenance, upsert |
| `services/api/app/services/metric_registry.py` | Metric definitions and value queries |
| `services/api/app/services/unit_profile.py`, `schemas/profile.py`, `api/v1/profiles.py` | Profile, catalogue and value endpoints |
| `services/api/app/services/simulation_batch.py` + migration `a83e5f19c6d4` | Fan-out, aggregation, recovery |
| `apps/web/src/features/map/choropleth.ts` | Pure classification and legend |
| `apps/web/src/features/map/engines/adminLayers.ts` | Level sources, feature state, hatch |
| `apps/web/src/features/map/hooks/useMapMetric.ts`, `useMapLevel.ts` | Metric and level state |
| `apps/web/src/features/map/controls/*.tsx` | Selector, legend, level switch, tooltip, breadcrumb |
| `apps/web/src/features/map/profile/*.tsx` | Panel, tabs, value row, compare |
| `apps/web/src/features/scenarios/DistrictResultsMap.tsx` | Batch results map |

---

### Task 0: Baseline

- [ ] Copy `.env` from the main checkout to the worktree root; confirm `git status` does not list it.
- [ ] Run `make backup` against the running database and note the file and checksum.
- [ ] `docker compose build api web && docker compose up -d --wait`; confirm the `api` mount points at the worktree.
- [ ] Run `make check` unchanged. Record counts and any existing failure before touching code.
- [ ] With Playwright, screenshot every existing route (`/`, `/map`, `/geography`, `/crops`, `/economics`, `/water`, `/food-security`, `/scenarios`, `/analytics`, `/datasets`, one dataset, `/system`, one district report, one scenario report) at 1440×900 and 390×844 into the session scratchpad.
- [ ] Record `docker stats --no-stream`, naming the other projects' containers that are running.

### Task 1: Tiles by level

**Files:** Modify `services/api/app/services/tiles.py`, `services/api/app/api/v1/spatial.py`. Test `services/api/tests/test_spatial_api.py`.

**Produces:** `TileRef(..., level: AdminLevel | None = None)`; query `level=division|district|upazila` on `GET /spatial/tiles/{layer}/{version}/{z}/{x}/{y}`.

- [ ] Write failing tests:

```python
def test_level_param_returns_only_that_level_at_low_zoom(...):
    features = decode(get(f"{tile_z6}?level=district"))["admin"]["features"]
    assert features and {f["properties"]["level"] for f in features} == {"district"}

def test_level_param_works_where_the_default_has_no_units(...):   # z4: default is country only
    for level in ("division", "district", "upazila"):
        assert {f["properties"]["level"] for f in decode(get(f"{tile_z4}?level={level}"))["admin"]["features"]} == {level}

def test_default_tile_bytes_unchanged(...):   # expected bytes from the pre-change SQL run in the test
    assert get(tile_z6).content == legacy_bytes(tile_z6)

def test_level_rejected_for_rivers_and_unknown_level(...):
    assert get(f"{river_tile}?level=district").status_code == 400
    assert get(f"{tile_z6}?level=village").status_code == 422
```

- [ ] Run; expect failures. Implement: compute one effective level list (`[level]`, or `_levels(z)` without it) and derive both `has_levels` and `levels_csv` from it; with `level`, set `include_country` false, and use tolerance `min(_tolerance_m(z), 300)` so neighbours do not show 1200 m gaps.
- [ ] Run; expect pass. `make openapi`. Commit `feat(tiles): optional admin level on vector tiles`.

### Task 2: `admin_unit_metrics` table

**Files:** Create `db/models/profiles.py`, migration `20261231_f1b6d2c80a47_admin_unit_metrics.py` (down_revision `e7a1c4b89f23`). Modify `db/models/__init__.py`, `tests/conftest.py` (`TABLES`). Test `tests/test_schema_integrity.py`, `tests/test_db_roles.py`.

**Produces:** `AdminUnitMetric(admin_unit_id, metric_code, value, value_text, unit, period_label, data_nature, dataset_id, ingestion_run_id, null_reason, method_note, is_demo)`; unique `uq_admin_unit_metrics_unit_metric`; check `num_nonnulls(value, value_text, null_reason) = 1`; check `length(trim(unit)) > 0`.

- [ ] Failing tests: a row with both value and null reason is rejected; a row with none is rejected; `bdtwin_api` can SELECT but not INSERT; `bdtwin_ingest` can upsert but not DELETE; downgrade then upgrade succeeds.
- [ ] Implement, run, commit `feat(db): sourced per-unit metrics table`.

### Task 3: Land-cover shares and landscape type

**Files:** Create `etl/zonal.py`, `geo/landscape.py`. Test `tests/test_unit_profiles.py`.

**Produces:**
- `land_cover_shares(polygon: BaseGeometry, rasters: Sequence[Path], *, block: int = 1024) -> LandCoverResult` with `shares_pct: dict[int, float] | None` (all 11 classes; `None` when no cell is classified), `unclassified_pct: float`, `pixel_count: int`
- `equal_area_km2(polygon) -> float` (EPSG:6933)
- `classify_landscape(result: LandCoverResult, rules=DEFAULT_RULES) -> tuple[LandscapeType | None, str | None]` (type or reason)

Rules, first match wins: mangrove (95) ≥ 10; built-up (50) ≥ 25; water (80) + herbaceous wetland (90) ≥ 30; tree cover (10) ≥ 50; cropland (40) ≥ 50; else mixed. Rules apply only when classified cells make up at least 90% of the unit (`MIN_CLASSIFIED_PCT`); below that the type is NULL and the reason states the coverage.

- [ ] Failing tests on synthetic EPSG:4326 rasters:

```python
def test_known_class_counts():            # 10x10, 60 px class 40, 40 px class 80, at the equator
    r = land_cover_shares(full_box, [tif])
    assert r.shares_pct[40] == pytest.approx(60.0, abs=1e-3)
    assert r.shares_pct[80] == pytest.approx(40.0, abs=1e-3)
    assert set(r.shares_pct) == WORLDCOVER_CLASSES

def test_latitude_weighting():            # top row at 60N, bottom row at 0: weights 1:2
    assert r.shares_pct[bottom_class] == pytest.approx(66.67, abs=0.1)

def test_polygon_spanning_two_rasters_counts_each_pixel_once(): ...
def test_island_hole_and_nodata_total_100():
    assert sum(r.shares_pct.values()) + r.unclassified_pct == pytest.approx(100.0)
def test_no_classified_cells():           # all nodata, and separately outside every raster
    assert r.shares_pct is None and r.unclassified_pct == 100.0      # never zeros
    assert classify_landscape(r)[0] is None                          # never "mixed"
def test_low_coverage_has_shares_but_no_type(): ...  # 89.9% NULL with reason, 90.0% classified
def test_hole_cells_are_not_counted(): ...           # exact expected shares and unclassified
def test_nodata_and_illegal_code_differ(): ...       # 0 is nodata; code 37 raises ZonalError
def test_rule_order_and_boundaries(): ...          # 9.99 / 10.0 mangrove; mangrove beats cropland
```

- [ ] Implement with cell-centre `geometry_mask` per window, row weight `cos(lat)`, at most one block in memory. Code 0 is nodata; any other code outside the legend raises. Nodata cells and parts of the unit covered by no raster count as unclassified.
- [ ] Run, commit `feat(etl): zonal land-cover shares and descriptive landscape type`.

### Task 4: Rivers and terrain statistics

**Files:** Modify `etl/zonal.py`. Test `tests/test_unit_profiles.py`.

**Produces:**
- `river_stats(session, admin_unit_id: int, feature_set_id: int) -> RiverStats(length_km, max_stream_order: int | None, reach_count)`: PostGIS intersection, `ST_Length(geography)` in 4326
- `terrain_stats(polygon, release_dir: Path, geoid_path: Path) -> TerrainStats(min_m, mean_m, max_m, post_count, coverage_pct)`; stats are `None` when `coverage_pct < 100`

- [ ] Failing tests: a known 10 km line half inside gives 5 km ± 0.1%; no river gives length 0.0 and order `None` (a measured zero, noted as "no mapped reach"); ellipsoid 60 m with undulation −50 m gives 110 m; 99.6% covered gives `None`; the release directory's file hashes and mtimes are unchanged afterwards.
- [ ] Implement using `unpack_heightmap`, `tile_posts` and the EGM2008 grid; zoom-12 posts inside the polygon only; deduplicate shared edge posts.
- [ ] Sanity check on real data: Bandarban results fall within the source DEM range recorded in `processing.json` (−15.3 to 1684.1 m, 1 m tolerance).
- [ ] Commit `feat(etl): river and terrain statistics per unit`.

### Task 5: CLI `bdtwin ingest unit-profiles`

**Files:** Create `etl/unit_profiles.py`. Modify `cli.py`. Test `tests/test_unit_profiles.py`.

**Consumes:** Tasks 2 to 4. **Produces:** `ingest_unit_profiles(session, *, data_root, boundary_version_code, actor, codes: Sequence[str] | None = None) -> dict[str, Any]`.

Metric codes: `area_km2`, `lc_10`…`lc_100`, `lc_unclassified`, `river_length_km`, `drainage_density_km_km2`, `max_stream_order`, `elevation_min_m`, `elevation_mean_m`, `elevation_max_m`, `landscape_type`.

- [ ] Failing tests: two runs give identical rows with no duplicates; one `IngestionRun` per source dataset, with input checksum, code version and `pipeline="unit_profiles"`; terrain NULLs carry a reason with the coverage percentage; an error at unit 26 of 30, with older published rows present, marks the runs failed and leaves every older row and its run reference unchanged; a reader during the run sees only old rows; demo units are refused.
- [ ] Implement: verify the data volume, checksum inputs, load one polygon at a time and hold only its small result rows in memory (about 11,000 in all). Validate the full set, then upsert every row and mark the runs succeeded in one transaction. Run rows are first committed as `running`; a failure marks them `failed` in a separate transaction. Print JSON with wall time and `ru_maxrss`. Add `--codes` for partial runs.
- [ ] Run for BD2003 and BD6090, inspect, then all 571 units as a background job while sampling `docker stats`. Expected: 571 units, all totals 100% ± 0.01, area within 1% of `source_area_sqkm` or listed as an exception.
- [ ] Review the landscape distribution. If thresholds change, document why in `geo/landscape.py`.
- [ ] Commit `feat(cli): one-shot unit profile ingestion`.

### Task 6: Metric registry and map values

**Files:** Create `services/metric_registry.py`, `schemas/profile.py`, `api/v1/profiles.py`. Modify `api/v1/router.py`. Test `tests/test_unit_profile_api.py`.

**Produces:**
- `MetricDef(id, label_en, label_bn, unit, levels, group, data_nature, dataset_slug, note_en, note_bn)`
- `metric_values(session, bv, metric_id, level, period) -> MetricValues`
- `GET /map/metrics?boundary_version=`; `GET /map/metrics/{metric_id}?level=&period=&boundary_version=` returning the resolved `boundary_version`, `values: {code: float | null}`, `null_reasons: {code: str}`, unit, period, data nature, slug, citation, `available_periods`
- `SourcedValueOut`: a validator requires unit, period, nature and slug whenever a value is present, and `null_reason` whenever it is not

| Metric id | Levels | Period rule |
| --- | --- | --- |
| `boro_yield`, `boro_production`, `boro_area` | district | latest crop year; any year selectable |
| `spei3` | district | latest month |
| `heat_stress_months` | district | latest calendar year with all 12 months |
| `flooded_cropland` | district | latest 10-day period |
| `rice_price_yoy` | district | latest month with at least one same-month pair a year earlier |
| `cropland_share`, `tree_cover_share`, `water_share`, `drainage_density` | district, upazila | 2021 / static |

- [ ] Failing tests: every unit of the level appears, with a value or a reason; YoY with a gap in the series uses the same calendar month and is NULL if that month is missing; heat-stress months need twelve distinct months that each have a temperature and a flag, so a flag of 0 beside a NULL temperature counts as missing and gives NULL with the coverage; district-only metric at upazila level returns every upazila as NULL with the reason that it is held by district only, and division level returns 400 naming the valid levels (changed after the code review: 400 left the map with an error instead of "No verified data"); unknown metric 404, unknown period 400; audience and token checks match existing routes; another boundary version returns only its own units; rows published after a first read appear in the next read, including when an older run finishes after a newer one; an unchanged body returns 304 for its ETag, a changed one 200.
- [ ] Separate commit first, failing test first: `models/bdtwin_models/water.py` writes a NULL heat flag, not 0, when the month has no temperature; check every reader of the column accepts NULL. No live row is affected (checked 31 Dec 2026). `fix(water): unknown heat stress stays null`.
- [ ] Implement without a server cache. The ETag is a hash of the response body; responses send `Cache-Control: private, no-cache` so the browser always revalidates. In the same commit, the web proxy (`apps/web/src/lib/api/proxy.ts`) forwards `If-None-Match`; today it drops it, so the API would never answer 304. Proxy test, failing first: unchanged gives 304 with no body and the ETag, changed gives 200 with a new one.
- [ ] Run, `make openapi`, commit `feat(api): metric registry and map values`.

### Task 7: Profile endpoint and price-alert correction

**Files:** Create `services/unit_profile.py`. Modify `api/v1/profiles.py`, `services/analytics.py` (`_price_alerts`). Test `tests/test_unit_profile_api.py`, `tests/test_advanced_analytics.py`.

**Produces:** `GET /admin-units/{code}/profile?boundary_version=` (same ETag rule as Task 6) returning the resolved `boundary_version`, `identity`, `hierarchy`, `landscape`, `crops`, `climate`, `drought_heat`, `flood`, `soil`, `prices`, `alerts`, `simulations`, `sources`, and for upazilas `parent_district {code, name_en, name_bn, sections}`.

- [ ] Commit A, failing test first: `_price_alerts` compares with the same calendar month one year earlier and raises no alert without that pair (today it uses the 12th earlier observation). `fix(alerts): true year-on-year rice price comparison`.
- [ ] Commit B, failing tests: the `simulations` section lists only runs allowed by `visible_scenarios` once Task 8 adds it (until then the section is NULL with a reason); an upazila's own sections contain no district dataset; its district values appear only under `parent_district`; soil salinity is NULL with the SRDI reason; every value passes `SourcedValueOut`; a profile value equals the map value for the same metric and period; a division code returns 400; an unknown code returns 404.
- [ ] Implement from the registry and existing services. Run, `make openapi`, commit `feat(api): sourced unit profiles`.
- [ ] Against real data, request all 571 profiles once: all 200, no value without source, unit and period. Record median and maximum timings.

### Task 8: No invented simulation baselines

**Files:** Create migration `20261231_c4d72e9b1f35_scenario_boundary_version.py` (down_revision `f1b6d2c80a47`). Modify `db/models/phase6.py`, `api/v1/scenarios.py`, `services/phase6.py` (`_resolve_baseline`, `create_scenario`), `services/analytics.py`. Test `tests/test_phase6_scenarios.py`, `tests/test_advanced_analytics.py`.

**Produces:** `class BaselineUnavailableError(AppError)`; `_resolve_baseline(db, scenario, admin_unit_id: int | None) -> SimBaseline`; `_resolve_food_balance(db, is_demo) -> FoodBalanceBaseline`.

- [ ] First commit, failing tests first: nullable `scenarios.boundary_version_id`, set by `create_scenario`. The migration backfills from the unit's version, or for a national scenario from the only version with the same `is_demo`; if there is not exactly one, it stays NULL. (Live data has three scenarios, all for a district, so none stays NULL.) `feat(db): record a scenario's boundary version`.
- [ ] Same commit: `scenario_version(session, scenario, audience) -> BoundaryVersion`, called before a run row is created on every path. It checks the stored version with `geography.resolve_boundary_version` for the requesting audience. A NULL version is never guessed: 409, asking the user to create the scenario again. A withdrawn version, or one published only to another audience, gives the same 404 as elsewhere. The resolver uses only this stored version. Tests: an ambiguous legacy national rerun, a withdrawn version, another audience's version, and that none of them leaves a run row or a queued job.
- [ ] Second commit, failing tests first: scenario reads respect the audience (today they ignore it). One helper, `visible_scenarios(audience)`, limits scenarios to boundary versions published to that audience and not withdrawn, using the same publication rule as `geography`. The scenario list, its total, `latest_run_id`, run detail and the Markdown brief all use it; a hidden run gives the same 404 as a missing one. Runs are always checked through their owning scenario, so later child runs are covered. A scenario with a NULL version is visible to the internal audience only. Tests, for internal-only, withdrawn and NULL versions: absent from public lists and totals; 404 on public run detail and brief; internal reads of an active version are unchanged. `fix(security): scenario reads respect the publication audience`.
- [ ] Same commit: fill the profile's `simulations` section from runs allowed by `visible_scenarios`, with a test that a public profile never lists an internal-only run.
- [ ] Failing tests: missing crop area, production, water balance or food balance each fails the run with a message naming what is missing; no output rows are written. Also: a newer demo series or a second dataset with the same variable code changes nothing; area without its paired production fails; national scope with 63 of 64 districts fails and names the missing one; a null required water or food field fails instead of being skipped by an average; seasons with very different values are averaged exactly as today, for a district and nationally; a district missing one season fails.
- [ ] Select inputs explicitly: the three slugs in `_collect_dataset_checksums`, `is_demo` equal to the scenario's, and units of the scenario's boundary version. Period rules differ by input: **crop** uses the latest crop year in its dataset; **food balance** uses the latest year; **water** keeps today's average over every season held for that crop (13 per district in the live data). Each district must hold the same set of seasons, each once, with no null field; otherwise the run fails and names the gap. Check paired, non-null, unduplicated rows before aggregating. National scope needs every district of the version. (The live data already passes: 64 of 64 districts, one source per input, no nulls, checked 31 Dec 2026.)
- [ ] Remove every numeric fallback (120,000 ha, 4.35, 4.20, 705, 230, 195, 0.60, 2023 food balance). Give `_seed_phase6` real fixture rows. Update `run_ensemble_sensitivity_api` in `services/analytics.py`: resolve the audience's boundary version for district and national scope alike, set the transient scenario's `is_demo` and version, and pass the unit id. A missing input returns its reason as a client error, not a 500. Give `tests/test_advanced_analytics.py` fixtures the pinned slugs and a food balance, and test both scopes under another version and with an input missing.
- [ ] Verify a run on real data gives the same outputs as before for BD5064 and NATIONAL with the same seed, and the same sensitivity result. Commit `fix(sim): fail instead of substituting baselines`.

### Task 9: Batch execution

**Files:** Create `services/simulation_batch.py`, migration `20261231_a83e5f19c6d4_simulation_batches.py` (down_revision `c4d72e9b1f35`). Modify `db/models/phase6.py`, `services/simulation_engine.py`, `services/phase6.py`, `worker/scenarios.py`, `services/object_storage.py`, `api/v1/scenarios.py` (run creation only). Test `tests/test_simulation_batch.py`.

**Produces:**
- Columns `simulation_runs.run_kind` (`single` | `batch` | `district`, default `single`), `parent_run_id`, `admin_unit_id`; `attempts` (default 0), `baseline_json`, `baseline_sha256`; unique (`parent_run_id`, `admin_unit_id`); partial unique index allowing one `batch` in `queued` or `running`
- Columns `scenarios.scope` (`single` | `all_districts`, default `single`, existing rows backfilled `single`). A check forbids `all_districts` with an `admin_unit_id`
- `request_run(session, scenario, audience, seed, actor) -> SimulationRun`: the single entry point for immediate, deferred and repeated runs; applies Task 8's `scenario_version`, then reads `scenario.scope`
- `process_run(session, run_id) -> list[int]`: executes and returns run ids to enqueue
- `finalize_batch(session, parent_id) -> bool`; `reconcile_batches(session) -> list[int]`
- `execute_simulation(..., include_draws: bool = False)`; default output unchanged

- [ ] Failing tests:

```python
def test_child_equals_standalone_run_with_same_seed(): ...
def test_batch_is_reproducible(): ...                    # two batches, identical outputs
def test_national_totals():                              # sums, and yield = production / area
    assert nat["production_mt"] == pytest.approx(sum(child_production))
def test_national_interval_adds_draws_index_by_index(): ...
def test_kill_after_10_children_then_recover(): ...      # 64 distinct children, one aggregate
def test_kill_before_children_are_created(): ...         # parent claimed, no children: batch still completes
def test_kill_after_last_child_before_finalize(): ...    # all children terminal: reconcile finalizes once
def test_job_lost_after_blpop_recovers_without_restart(): ...
def test_child_that_always_crashes_fails_after_3_attempts(): ...   # and the batch ends
def test_ingestion_between_children_does_not_change_inputs(): ...  # new crop year mid-batch: all use the frozen one
def test_baseline_checksums_match_inputs_used(): ...
def test_child_outputs_and_reads_name_their_district(): ...        # outputs, run read and brief; never NATIONAL
def test_deferred_and_repeated_runs_keep_scope(): ...    # national and all-district, run_immediately=False, then rerun
def test_artifact_sync_keeps_batches_visible(): ...      # 64 children do not push the parent out of the latest 20
def test_redelivered_child_is_skipped(): ...
def test_concurrent_delivery_while_first_is_paused(): ...  # paused after its attempt commit; second delivery
                                                         # and reconcile both skip; attempts stays 1, one output set
def test_owner_connection_loss_releases_the_claim(): ...
def test_failed_district_makes_national_null_with_count(): ...
def test_default_engine_output_unchanged(): ...          # golden result from before the change
```

- [ ] Implement fan-out. In one `REPEATABLE READ` transaction the batch job reads all district baselines and the food balance, stores each on its child (`baseline_json`, `baseline_sha256`) and the food balance and dataset checksums on the parent, and inserts the 64 children. A district without a valid baseline is inserted as failed with its reason; a missing food balance fails the batch. Only then are children enqueued.
- [ ] Implement children. A child runs only from its stored baseline. Ownership is a Postgres advisory lock on the run id, taken with `pg_try_advisory_xact_lock` in a transaction on its own pinned connection and held until the result is committed; it survives the attempt commit and is released by the database if the worker dies. A delivery that cannot get the lock, or finds the run terminal, skips without counting an attempt. The owner commits `attempts`, executes, then writes outputs and terminal status in one transaction that locks the run row and stops if it is already terminal. Unique (`run_id`, `metric_code`) on outputs is a second guard (check existing rows before adding it). After 3 attempts the child is failed. The parent's fan-out uses the same lock. A child commits, then calls `finalize_batch`, which locks the parent, returns `False` if any child is unfinished or the parent is terminal, and otherwise aggregates once.
- [ ] Aggregate by re-deriving draws from the stored baselines and seed. National yield is production ÷ area, irrigation depth is volume ÷ area, margin is weighted by scenario area, and the food balance uses summed production draws.
- [ ] Use the run's district, falling back to the scenario's, when writing outputs and in `_build_run_out`, so run reads and briefs name the right place. Children store and return no `national_*` metrics or food-security block.
- [ ] `reconcile_batches` looks at every active parent: no children, fan out; all terminal, finalize; otherwise return the unfinished ids. The worker calls it at start and then at most every 30 seconds, re-enqueuing only when the queue is empty. No wall-clock failure rule: a batch interrupted by a long shutdown resumes. Without Redis, returned ids are processed inline, and a new batch request first reconciles any active one.
- [ ] `object_storage.py`: choose the latest 20 runs with no parent; a batch manifest lists its children's run id, district code, status and `baseline_sha256`.
- [ ] Audit events: batch requested, completed or failed, and any failed child. Not one per successful child.
- [ ] Run, commit `feat(sim): 64-district batch runs on the existing worker`.

### Task 10: Batch API

**Files:** Modify `schemas/phase6.py`, `api/v1/scenarios.py`, `services/phase6.py`. Test `tests/test_simulation_batch.py`.

**Produces:** `ScenarioCreateIn.scope: Literal["single", "all_districts"] = "single"`; run output gains `run_kind`, `districts_total`, `districts_done`, `districts_failed`; `GET /scenarios/runs/{id}/districts` returning, per district and metric, baseline, scenario, delta, delta %, intervals, `spans_zero: bool | None` and `null_reason`. The response names the scenario's boundary version.

**Percentage contract, used everywhere:** Δ% is computed only when the baseline, rounded as it is served (4 decimals), is not zero. Otherwise `delta_pct` is NULL and `delta_pct_null_reason` is `baseline_zero`. A missing baseline fails the run or district, so it has no Δ% row. `_metric_row` applies this, and run output, district results and briefs all carry the reason.

- [ ] Failing tests: `all_districts` with an `admin_code` returns 422; a second active batch returns 409; `spans_zero` is true exactly when `lower_95 <= baseline <= upper_95`, and `None` without an interval; zero and rounds-to-zero baselines give NULL Δ% with a reason in run output, district results and brief, while a true 0% change stays 0; `national_*` metrics are absent; `ScenarioSummaryOut` carries `scope` and `boundary_version` from both places that build it, and an all-district scenario is named "All 64 districts (run separately)" in both languages; listing deferred national and all-district scenarios before any run tells them apart; scenario lists and `latest_run_id` ignore child runs; roles are enforced; `/districts`, child run detail and child briefs use Task 8's `visible_scenarios`, so a public caller gets 404 for an internal-only or withdrawn version; a visible `single` or `district` run id returns 400 on `/districts`.
- [ ] Implement, `make openapi`. Run one real batch; record wall time and peak memory of worker, API and database. Commit `feat(api): all-district scenarios and results`.

### Task 11: Astryx foundation

**Files:** Modify `apps/web/package.json`, lockfile, `src/app/globals.css`, `src/app/layout.tsx`; files written by `astryx init`.

- [ ] Install `@astryxdesign/core`, `@stylexjs/stylex`, `@astryxdesign/theme-neutral`, `@astryxdesign/cli` at one matching release; run `npx astryx init`. Keep the Next.js block in `apps/web/AGENTS.md`.
- [ ] Put `@layer reset, theme, base, astryx-base, astryx-theme, components, utilities;` above `@import "tailwindcss"`, then the Astryx imports. Leave out `tailwind-theme.css`. Rename any app token Astryx also defines.
- [ ] Rebuild the web image. Retake Task 0's screenshots and compare: no visible change on any existing route. If one changes, fix the layer or token cause before continuing.
- [ ] `npm audit --omit=dev`, web tests, build. Commit `build(web): add Astryx without changing existing pages`.

### Task 12: Classification

**Files:** Create `apps/web/src/features/map/choropleth.ts`. Test `tests/unit/choropleth.test.ts`.

**Produces:** `classify(values: Record<string, number | null>, method: "quantile" | "equal", opts: {diverging: boolean}) -> Classification { classes: {min, max, color}[]; classByCode: Record<string, number | null> }`.

- [ ] Failing tests: five classes for spread data; all-equal values give one class; ties never produce empty or overlapping classes; NULL and non-finite values give `null`, never class 0; signed metrics centre on zero with separate colours each side; negative-only and positive-only data work.
- [ ] Implement. Ramps pass a colour-vision check, and adjacent classes stay distinguishable. Commit `feat(map): metric classification`.

### Task 13: Engine layers

**Files:** Create `engines/adminLayers.ts`. Modify `engines/MapLibreEngine.tsx`, `types.ts`. Test `tests/unit/admin-layers.test.ts`.

**Produces:** `MapEngineProps` gains `level: "division" | "district" | "upazila"` and `thematic: {colorByCode, noDataCodes, uncertainCodes, key} | null`; functions `ensureLevelSource(map, level, template)`, `applyThematic(map, level, thematic)`.

- [ ] Failing tests with a fake map: the tile URL has `?level=`; each unit gets feature state; codes absent from new data are reset; no-data and uncertain hatches use two patterns, and opacity reads feature state; `setTiles` is not called on a metric change; state is reapplied after a source is added.
- [ ] Implement: one source per level, loaded on first use; fill colour `["coalesce", ["feature-state", "color"], neutral]`; parent outlines above. Keep selection, hover, overlays, error reporting and reduced motion as today.
- [ ] Run existing map unit tests unchanged. Commit `feat(map): level sources and feature-state colouring`.

### Task 14: Map controls

**Files:** Create `hooks/useMapMetric.ts`, `hooks/useMapLevel.ts`, `controls/{MetricSelector,ChoroplethLegend,LevelSwitch,MapTooltip,MapBreadcrumb}.tsx`. Modify `NationalMap.tsx`, `map-state.ts`, `LocaleContext.tsx`, `lib/api/schemas.ts`. Test `tests/unit/{map-state,map-metric,national-map}.test.*`.

**Produces:** URL keys `metric`, `period`, `level`, `cls`, `pin` beside the existing `bv`; `useMapMetric(metricId, level, period, boundaryVersion) -> {values, meta, status, error}`.

- [ ] Failing tests: a slow first response arriving after a second choice is discarded, including when only the boundary version changed; a shared link with `bv` restores that version's tiles and values; an unknown metric or period in the URL falls back with a visible message; district-only metric at upazila level shows "No verified data" for all and offers "Show districts"; automatic level change skips levels without data, and a manual choice holds until reset; divisions are uncoloured with a note; the tooltip shows name, code, value, unit and period; the legend always lists "No verified data"; all strings exist in both locales.
- [ ] Implement. `/map` opens on Boro yield by district; the overview map stays uncoloured. 3D disables the selector with an explanation. Loaded values are kept in memory, keyed by boundary version, metric, level and period (the same key as `thematic.key`). A kept value paints at once and is always revalidated by ETag; changed data repaints, and a 304 keeps the held values (tested through the proxy). The catalogue, values and profile all use the version resolved for the tiles.
- [ ] Measure warm metric switch from selection to rendered frame, 20 switches; median and maximum under 300 ms. Commit `feat(map): colour by metric, levels, legend and breadcrumb`.

### Task 15: Profile panel

**Files:** Create `profile/{ProfilePanel,ProfileTabs,SourcedValue,LandCoverBar,CropTrend}.tsx`. Modify `NationalMap.tsx`; remove `DistrictDrawer.tsx` once nothing uses it. Test `tests/unit/profile-panel.test.tsx`.

- [ ] Failing tests: seven tabs with keyboard navigation; every value shows unit, period and source; NULL shows "No verified data" with its reason; upazila district values sit in a block headed "District-level value (Bandarban)"; the landscape label shows the WorldCover disclaimer; elevation shows its datum note; missing Bangla name shows the English name; the profile request carries the selected boundary version; existing links, demo badge, focus return and `district-drawer` test id still work; axe clean.
- [ ] Implement: docked on desktop, sheet on mobile. ECharts for the land-cover bar and the 12-year crop trend, each with a text table alternative; gaps in the trend stay gaps.
- [ ] Impeccable critique on desktop and mobile; fix material findings. Commit `feat(map): sourced profile panel`.

### Task 16: Compare

**Files:** Create `profile/ComparePanel.tsx`. Modify `NationalMap.tsx`. Test `tests/unit/compare-panel.test.tsx`.

- [ ] Failing tests: at most three pins, and the fourth explains the limit; pins restore from the URL; a district beside an upazila shows district-only rows as "No verified data" for the upazila; units and periods appear once per row and match.
- [ ] Implement, commit `feat(map): compare up to three units`.

### Task 17: Scenario Lab and results map

**Files:** Create `features/scenarios/DistrictResultsMap.tsx`. Modify `ScenarioLabWorkspace.tsx`, `reports/scenario/[runId]/page.tsx`. Test `tests/unit/district-results-map.test.tsx`.

- [ ] Failing tests: a run still active after 25 polls keeps updating and reaches the results map; polling stops on unmount and when another run is opened; after 10 minutes the page says the run is still going and offers "Check again"; an undefined Δ% shows no bar and reads "Not defined: baseline is zero" in the chart, tooltip, table, map and report, while a true 0% shows 0%; "All 64 districts" scope posts `scope: "all_districts"`; a saved all-district scenario with no run is labelled as such in the list and reopens with that scope; progress shows districts done; 409 shows a clear message; the map opens on production change in tonnes; Δ% toggle works; `spans_zero` districts are hatched with "change not distinguishable from zero"; metrics without intervals say so and are not hatched; the coefficient note is always visible, in both languages, with the design's exact wording; the correlated-error note appears by the national interval; clicking a district shows baseline and scenario with 80% and 95% intervals.
- [ ] Replace the fixed 25-poll timer with one poller for all runs: 0.5 s rising to 5 s, one request at a time, aborted on change or unmount. Remove `delta_pct ?? 0` and the `?? 0` defaults in both charts.
- [ ] Implement by reusing Tasks 12 and 13. Batch reports print the same notes. Commit `feat(scenarios): all-district runs and results map`.

### Task 18: Documentation and proof

- [ ] `REQUIREMENTS_MATRIX.md`: update affected rows and counts; add **SIM-10** `NOT_STARTED` as in design section 9. Update `CHANGELOG.md`, `API.md`, `LAYER_SYSTEM.md`, `MODEL_CARDS.md` (batch aggregation, uniform coefficients), `ARCHITECTURE.md`, `DATA_CATALOG.md`; add an ADR for the metrics table and level tiles.
- [ ] Playwright `e2e/profiles.spec.ts`: 3 districts, 2 upazilas, 3 metrics, one all-district scenario, one district result; desktop and mobile; axe on each new screen; screenshots.
- [ ] Security review of the new and changed endpoints; `code-review` on the branch; fix findings.
- [ ] `make ci`. Fresh Codex inspection against the pre-build commit; resolve findings and rerun affected checks.
- [ ] Report: changes, test results, screenshots, memory and timings with what else was running, and anything not done.
