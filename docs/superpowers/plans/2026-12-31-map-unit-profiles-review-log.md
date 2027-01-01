# Plan review log: Milestone I

- Host and planner: Claude. Plan reviewer and final inspector: Codex. Default builder: Claude.
- Scope: `2026-12-31-map-unit-profiles.md`. Mode: review. Limit: 5 rounds.
- Model: the Codex CLI default (none requested).
- Authorization: the user approved the design and asked for the plan, its Codex review, then the build.

## Round 1

Runner result: `/private/tmp/claude-501/s/996731047609/scratchpad/codex-review-r1/claudex-y3a55q7l/result.json`

```json
{
  "status": "completed",
  "mode": "review",
  "provider": "codex",
  "roles": {
    "host": "claude",
    "planner": "claude",
    "reviewer": "codex",
    "builder": "claude",
    "inspector": "codex"
  },
  "repo": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles",
  "plan": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles/docs/superpowers/plans/2026-12-31-map-unit-profiles.md",
  "plan_sha256": "f3b060d9faf9438f0fdad255d58211955ab252c13d8a9e1ad433f2cddbf5a04c",
  "requested_model": null,
  "requested_effort": null,
  "base": null,
  "snapshot": null,
  "previous": null,
  "started_at": 1798746775.71171,
  "artifacts": "/private/tmp/claude-501/s/996731047609/scratchpad/codex-review-r1/claudex-y3a55q7l",
  "cli_version": "codex-cli 0.180.0",
  "executable": [
    "/Users/aaron/.nvm/versions/node/v22.23.3/bin/codex"
  ],
  "disabled_mcp_servers": [
    "playwright"
  ],
  "exit_code": 0,
  "session_id": "01a2cda9-a4e3-7bf3-958c-46b2ee188bd8",
  "response": {
    "verdict": "REVISE",
    "summary": "The plan matches much of the approved design, but leaves material defects in ingestion atomicity, cache invalidation, simulation scope, recovery, baseline integrity and result presentation. These should be resolved before implementation.",
    "findings": [
      {
        "id": "I-01",
        "severity": "high",
        "path": "docs/superpowers/plans/2026-12-31-map-unit-profiles.md — Task 5",
        "evidence": "The CLI must preserve earlier rows on failure while committing every 25 units. A failure on unit 26 leaves the first 25 units overwritten and potentially referencing ingestion runs subsequently marked failed. The API can also read a mixture of old and new values during ingestion.",
        "fix": "Stage results separately and publish them in one transaction after validation, or defer all metric upserts and successful run transitions to a single atomic commit. Test failure after multiple checkpoints against existing published rows."
      },
      {
        "id": "I-02",
        "severity": "high",
        "path": "docs/superpowers/plans/2026-12-31-map-unit-profiles.md — Tasks 5, 6 and 14",
        "evidence": "Latest run IDs do not reliably identify changes to published data. An ingestion run can already exist when a cache entry is populated and subsequently publish rows without changing its ID. An older concurrent run can also finish after a newer run. The browser additionally retains values for the entire session without a specified invalidation mechanism, bypassing server-side freshness altogether.",
        "fix": "Use a publication revision advanced atomically with each successful data change, including relevant simulation completions. Include it in cache keys and expose it for browser revalidation. Test warming caches during ingestion and completing runs out of ID order."
      },
      {
        "id": "I-03",
        "severity": "high",
        "path": "services/api/app/services/phase6.py:223-329 — Task 8",
        "evidence": "Removing numeric fallback constants does not enforce complete, unmixed baselines. The existing resolver selects crop variables by code across datasets, chooses the latest period globally, sums nullable observations, averages water records and selects the latest rice food balance without filtering demo records. Observation, WaterBalanceRecord and FoodBalanceRecord all have dataset and demo fields. A missing production observation in one district can disappear inside a national SUM, while a newer demo series can change the selected baseline.",
        "fix": "Select the intended published datasets, boundary version, geography and non-demo records explicitly. Validate paired area and production observations and required water and food fields before aggregation. Require complete district coverage for national inputs and test partial, duplicate-source and demo records."
      },
      {
        "id": "I-04",
        "severity": "high",
        "path": "services/api/app/db/models/phase6.py:78-110 and services/api/app/api/v1/scenarios.py:100-180 — Tasks 9 and 10",
        "evidence": "The plan adds scope to ScenarioCreateIn and run_kind to simulation_runs, but does not persist the requested scope on Scenario. Both an ordinary national scenario and an all-district scenario have a null admin_unit_id. With run_immediately=false there is no run from which to recover the distinction. The existing trigger_scenario_run endpoint subsequently loads only the scenario and accepts a seed, so it cannot determine whether to fan out. The selected boundary version is also lost for a scenario with no unit.",
        "fix": "Persist the scenario scope and resolved boundary version, backfill existing scenarios as single, and route immediate, deferred and repeated runs through the same batch admission and execution logic. Test both national and all-district scenarios created without immediate execution."
      },
      {
        "id": "I-05",
        "severity": "high",
        "path": "services/api/app/services/phase6.py:480-500,541-580 and services/api/app/api/v1/scenarios.py:184 onward — Tasks 9 and 10",
        "evidence": "Existing output persistence writes scenario.admin_unit_id, and _build_run_out joins geography through Scenario.admin_unit_id and defaults to NATIONAL. All district children share a scenario with no administrative unit. Merely passing a district override to _resolve_baseline leaves child outputs unassigned and direct run reads or generated briefs labelled national. Filtering the scenario list alone does not address these readers.",
        "fix": "Use the effective run-level district when persisting and serializing child outputs. Either reject direct child access consistently across run and brief endpoints or return correctly labelled district results with national-only metrics excluded. Test direct child reads and persisted geography."
      },
      {
        "id": "I-06",
        "severity": "high",
        "path": "services/api/app/worker/scenarios.py:49-98 and docs/superpowers/plans/2026-12-31-map-unit-profiles.md — Task 9",
        "evidence": "The proposed child commit precedes finalize_batch. If the worker dies after committing child 64 but before finalization, all children are terminal and there are no unfinished IDs to requeue. Startup recovery described in terms of requeuing unfinished children cannot finish that parent. The existing worker also consumes jobs destructively with BLPOP and rolls back exceptions without requeuing them, so a live worker can lose work without triggering startup recovery.",
        "fix": "Make recovery reconcile every active parent, including parents with no children and parents with all children terminal. Finalize terminal sets idempotently, reclaim unfinished work safely, and perform periodic reconciliation or durable retry after worker errors. Test termination after the last child commit and an exception after BLPOP without a restart."
      },
      {
        "id": "I-07",
        "severity": "high",
        "path": "services/api/app/services/phase6.py:223-329,435-480 and docs/superpowers/plans/2026-12-31-map-unit-profiles.md — Task 9",
        "evidence": "Saving each child's baseline after execution permits a batch to mix input vintages. The existing resolver queries the latest crop period and food balance at execution time. If ingestion completes between children, or while a killed worker is offline, later children can use different crop years or food-balance inputs. Replaying saved draws reproduces that mixture and leaves no single defensible national food-balance baseline.",
        "fix": "Freeze the input snapshot for the whole batch before publishing child work. Persist all resolved district baselines and one common national food-balance snapshot, or pin immutable dataset versions and periods. Verify recovery during an intervening ingestion and check that recorded checksums describe the inputs actually used."
      },
      {
        "id": "I-08",
        "severity": "medium",
        "path": "apps/web/src/features/scenarios/ScenarioLabWorkspace.tsx:145-170 — Task 17",
        "evidence": "The existing poller stops after 25 attempts at 500 ms, approximately 12.5 seconds, even if the run is still queued or running. The plan adds progress display without changing this lifecycle. A 64-district batch that takes longer leaves the user with stale progress and no automatic transition to the results map.",
        "fix": "Poll active batches until terminal status with bounded backoff, cancellation on run changes and unmount, and an explicit recoverable timeout or resume action. Test a batch that remains active beyond the current attempt limit."
      },
      {
        "id": "I-09",
        "severity": "medium",
        "path": "apps/web/src/features/scenarios/ScenarioLabWorkspace.tsx:263-292 and services/api/app/services/simulation_engine.py:106-126 — Tasks 10 and 17",
        "evidence": "The existing scenario chart converts null delta_pct to numeric zero and colours it as nonnegative. A zero irrigation-volume baseline can therefore display a 0% bar despite an undefined percentage. The engine also computes delta_pct before rounding the serialized baseline, allowing a sufficiently small nonzero input to serialize as baseline 0 with a non-null percentage. Task 10 tests only the zero case and does not explicitly cover missing baselines across consumers.",
        "fix": "Define one consistent percentage and null-reason contract for zero, missing and rounded-to-zero baselines. Preserve nulls in charts, tooltips, reports and maps, and test each presentation with an undefined percentage and a genuine 0% change."
      },
      {
        "id": "I-10",
        "severity": "medium",
        "path": "apps/web/src/features/map/map-state.ts:17,53,75 and apps/web/src/features/map/NationalMap.tsx:166-175 — Tasks 6, 7 and 14",
        "evidence": "The existing map supports a boundary version in shared URLs and passes it to administrative-unit requests. The proposed useMapMetric signature contains only metric, level and period, and the profile and value endpoint contracts do not specify how the selected version reaches them. Switching boundary versions with the same metric can reuse values for another geography or join default-version values to different tiles by code.",
        "fix": "Propagate the resolved boundary version through catalogue, value and profile requests, client cache keys, request cancellation identities and thematic feature-state keys. Test switching versions while an earlier response is pending and restoring a versioned shared link."
      },
      {
        "id": "I-11",
        "severity": "medium",
        "path": "docs/superpowers/plans/2026-12-31-map-unit-profiles.md — Tasks 3, 5 and 7",
        "evidence": "Task 3 counts uncovered cells as unclassified but provides no rule for a polygon intersecting raster bounds whose in-unit cells are entirely nodata. With eleven zero shares, the proposed first-match classifier returns Mixed. That presents an unsupported landscape classification despite the global requirement that unknown values remain NULL. The existing island test checks only that percentages total 100%, which would also pass this case.",
        "fix": "Track valid classified coverage separately from total in-polygon weight. Return a null landscape type with a reason when there is no classified evidence, and distinguish nodata from invalid legend codes. Add all-nodata, uncovered-area and hole fixtures with explicit expected class and unclassified shares."
      },
      {
        "id": "I-12",
        "severity": "medium",
        "path": "services/api/app/services/object_storage.py:234-259 — Task 9",
        "evidence": "The existing artifact publisher selects the latest 20 SimulationRun rows without distinguishing run kinds. A single batch inserts 64 children after its parent, so the next publication can contain only child manifests and omit the aggregate run entirely. The manifest payload records neither the parent relationship nor the district, making those child artifacts ambiguous.",
        "fix": "Select user-visible runs before applying the publication limit. Publish an aggregate manifest with its child relationships and district identifiers, or publish separately identified child manifests under the parent. Test artifact selection after a complete batch."
      }
    ],
    "coverage": [
      "Verified the on-disk plan SHA256 against the supplied digest and compared the plan with the approved design, including the five requested review-focus areas.",
      "Inspected tile SQL, administrative level definitions, stored simplification tiers and MapLibre source configuration.",
      "Traced simulation baseline queries, observation and balance models, engine draw and percentage calculations, scenario creation and rerun endpoints, output persistence, run serialization, Markdown briefs, Redis consumption and object-storage manifest publication.",
      "Inspected map URL and boundary-version handling, scenario polling, chart null handling, web response schemas and scenario report rendering.",
      "Reviewed proposed ingestion transaction boundaries, cache invalidation, provenance requirements, classification edge cases and batch recovery against the visible repository contracts."
    ],
    "limitations": [
      "Static review only. No files were changed, no tests were run and no work was delegated.",
      "The proposed implementation and migrations do not yet exist in the inspected baseline. Findings concern contradictions or omitted integration requirements in the plan and existing code paths.",
      "Real raster coverage, database contents, execution timings, memory use, browser behaviour and deployed authorization configuration were not independently verified.",
      "Security coverage was limited to static inspection of relevant endpoint and shared-state flows. This was not a comprehensive security audit."
    ]
  },
  "usage": {
    "input_tokens": 207075,
    "cached_input_tokens": 170121,
    "cache_write_input_tokens": 0,
    "output_tokens": 3101,
    "reasoning_output_tokens": 7
  },
  "observed_models": [],
  "effective_model": "gpt-6.3-astra",
  "effective_sandbox": "read-only",
  "elapsed_seconds": 81.75
}

```

### Round 1 dispositions (host)

All 12 findings were checked against the code and accepted. None rejected.

| Id | Decision | Change |
| --- | --- | --- |
| I-01 | Accepted | Task 5 holds results and publishes them in one transaction |
| I-02 | Accepted, different fix | No server cache at all, so there is no key to go stale. ETag revalidation; the browser paints a kept value, then always revalidates |
| I-03 | Accepted | Task 8 pins datasets, demo flag, version and period, and checks completeness. Live data already passes (64/64 districts, single source, no nulls) |
| I-04 | Accepted | `scenarios.scope` and `boundary_version_id` with backfill; one `request_run` entry point |
| I-05 | Accepted | Run-level district used for outputs, reads and briefs; no national metrics on children |
| I-06 | Accepted | `reconcile_batches` at start and every 30 s covers all parent states; row claims; 3 attempts. The 30-minute failure rule is removed because it would kill a batch after a long shutdown |
| I-07 | Accepted | All baselines and one food balance frozen in a single snapshot at fan-out |
| I-08 | Accepted | Poll to terminal status with backoff, cancellation and "Check again" |
| I-09 | Accepted | One percentage contract, based on the served baseline |
| I-10 | Accepted | Boundary version in requests, browser keys, cancellation and feature state |
| I-11 | Accepted | Shares NULL with no classified cells; type NULL below 90% classified |
| I-12 | Accepted | Only parentless runs count toward the 20; batch manifests list their children |

The round 1 `result.json` was in a temporary folder that has since been cleared, so its Codex session cannot be resumed through the runner. Round 2 is a fresh Codex session given the round 1 findings and these dispositions.

## Round 2

Runner result: `/private/tmp/claude-501/s/906163114432/scratchpad/r2/claudex-ch5z79dq/result.json`

```json
{
  "status": "completed",
  "mode": "review",
  "provider": "codex",
  "roles": {
    "host": "claude",
    "planner": "claude",
    "reviewer": "codex",
    "builder": "claude",
    "inspector": "codex"
  },
  "repo": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles",
  "plan": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles/docs/superpowers/plans/2026-12-31-map-unit-profiles.md",
  "plan_sha256": "2765eebc67b7d823b8e284f2e91651f79db0d40071036cae4691328128d83820",
  "requested_model": null,
  "requested_effort": null,
  "base": null,
  "snapshot": null,
  "previous": null,
  "started_at": 1798756032.001455,
  "artifacts": "/private/tmp/claude-501/s/906163114432/scratchpad/r2/claudex-ch5z79dq",
  "cli_version": "codex-cli 0.180.0",
  "executable": [
    "/Users/aaron/.nvm/versions/node/v22.23.3/bin/codex"
  ],
  "disabled_mcp_servers": [
    "playwright"
  ],
  "exit_code": 0,
  "session_id": "01a2ce36-e2b9-7283-be11-c36bd40f36ed",
  "response": {
    "verdict": "REVISE",
    "summary": "The plan hash matches. Most round 1 changes are incorporated, but the revised plan still has material defects in tile selection, batch concurrency, baseline compatibility and missing-data handling.",
    "findings": [
      {
        "id": "I-13",
        "severity": "high",
        "path": "services/api/app/services/tiles.py:50-51,118-127,177-180 — Task 1",
        "evidence": "The SQL requires both has_levels and membership in levels_csv. At zooms 0–4, _levels(z) returns an empty list. Task 1 overrides levels_csv and disables include_country but leaves has_levels false. An explicit district or upazila request at those zooms consequently returns an empty tile. The proposed zoom-6 test misses this branch.",
        "fix": "Derive has_levels and levels_csv from the same effective level list. Test explicit levels at zooms 4 and 6, and preserve the legacy no-level path."
      },
      {
        "id": "I-14",
        "severity": "high",
        "path": "docs/superpowers/plans/2026-12-31-map-unit-profiles.md:253-255 — Task 9",
        "evidence": "The child claim uses FOR UPDATE SKIP LOCKED but commits attempts before execution. That commit releases the row lock. A second worker receiving the same ID can then claim the still-nonterminal child while the first is executing. Reconciliation can also enqueue an executing child when the Redis queue is empty. Duplicate execution or premature exhaustion of the three attempts remains possible.",
        "fix": "Maintain exclusive ownership across the attempt commit and execution, for example with a session advisory lock on a pinned connection, or use a durable ownership token with safe reclamation and fenced output writes. Test concurrent deliveries with the first worker paused after committing its attempt, including reconciliation during that pause."
      },
      {
        "id": "I-15",
        "severity": "high",
        "path": "services/api/app/services/phase6.py:278-299 and docs/superpowers/plans/2026-12-31-map-unit-profiles.md:213-215 — Task 8",
        "evidence": "Task 8 specifies the latest period within each dataset while also requiring unchanged real-data outputs. The existing water baseline averages seasonal irrigation records across multiple years. models/bdtwin_models/water.py:290-355 emits separate records for each complete season. Selecting only the latest season changes rainfall, evapotranspiration and potentially irrigation and production outcomes even when all inputs are complete.",
        "fix": "Specify separate period rules for crop, water and food inputs. Preserve the existing multi-year water average over an explicitly defined, validated set of seasons if unchanged outputs are required. Add a fixture with materially different seasonal values and verify both district and national results."
      },
      {
        "id": "I-16",
        "severity": "high",
        "path": "services/api/app/services/analytics.py:814-828 and services/api/tests/test_advanced_analytics.py:50-137,244-246 — Task 8",
        "evidence": "The sensitivity caller constructs an unpersisted Scenario without is_demo or boundary_version_id and passes only two arguments to the proposed three-argument resolver. Its national path does not resolve the requested boundary version. The existing sensitivity test seeds observations and water under adv-test-ds and supplies no food balance, so it cannot satisfy the revised pinned-source resolver even after updating the call signature. Task 8 only explicitly replaces _seed_phase6 fixtures.",
        "fix": "Resolve the audience-authorized boundary version for both sensitivity scopes, explicitly populate the transient scenario's demo flag and version, and pass the effective unit ID. Update the advanced analytics fixtures with the required source slugs and food balance. Cover district and national sensitivity under alternate versions and missing inputs."
      },
      {
        "id": "I-17",
        "severity": "medium",
        "path": "models/bdtwin_models/water.py:245-273 and services/api/app/etl/water_environment.py:316-353 — Tasks 6 and 7",
        "evidence": "The monthly writer sets heat_stress_months to 0 when tmax is missing while storing max_temp_c as NULL. The ingestion upsert preserves that combination. Twelve monthly rows can therefore include an unobserved month and still produce a seemingly complete annual heat-stress count. The plan's twelve-month completeness rule alone does not prevent this zero-fill.",
        "fix": "Require twelve distinct months with verified temperature and heat flags before returning an annual count. Return NULL with a coverage reason for an incomplete year. Correct the upstream missing-temperature representation where supported and test existing rows with a zero flag and NULL temperature."
      },
      {
        "id": "I-18",
        "severity": "medium",
        "path": "services/api/app/services/phase6.py:635-695, services/api/app/api/v1/scenarios.py:123-145 and apps/web/src/features/scenarios/ScenarioLabWorkspace.tsx:581 — Tasks 9, 10 and 17",
        "evidence": "The revision persists scenario scope but only specifies run_kind on run responses. Both the ordinary scenario summary and creation fallback derive geography from admin_code and default to NATIONAL. The Scenario Lab renders scope_name_en from that summary. A deferred all-district scenario has no run from which the client can infer its scope and remains indistinguishable from a deferred national scenario.",
        "fix": "Expose persisted scope and resolved boundary version in ScenarioSummaryOut, populate them in both summary construction paths, update the browser schema and display an explicit all-district label. Test listing and reopening deferred national and all-district scenarios before either has a run."
      }
    ],
    "coverage": [
      "Verified the supplied plan against SHA-256 2765eebc67b7d823b8e284f2e91651f79db0d40071036cae4691328128d83820 and read the approved design.",
      "Reviewed all plan tasks and the twelve round 1 dispositions. The revised text addresses atomic publication, cache revalidation, source filtering, persisted scope, child geography, recovery states, frozen inputs, polling, percentage nulls, boundary propagation, landscape coverage and artifact selection. The findings identify remaining integration and concurrency gaps.",
      "Inspected tile SQL and endpoint construction, map source promotion, scenario creation and summaries, simulation baseline and engine calculations, output persistence, Markdown briefs, worker queue handling, artifact selection, analytics consumers, browser schemas and scenario presentation.",
      "Traced monthly and seasonal water records from the model writer through ingestion and database uniqueness constraints, and inspected existing analytics fixtures."
    ],
    "limitations": [
      "Static review only. No files were edited, tests executed or work delegated.",
      "The implementation is prospective. Live data completeness, numerical equivalence, concurrency behavior, raster coverage, browser rendering, accessibility and performance were not independently measured.",
      "The prior review session was unavailable. Round 1 reconciliation used the supplied findings and host dispositions."
    ]
  },
  "usage": {
    "input_tokens": 360442,
    "cached_input_tokens": 315751,
    "cache_write_input_tokens": 0,
    "output_tokens": 2478,
    "reasoning_output_tokens": 37
  },
  "observed_models": [],
  "effective_model": "gpt-6.3-astra",
  "effective_sandbox": "read-only",
  "elapsed_seconds": 73.57
}
```

### Round 2 dispositions (host)

All 6 findings were checked against the code and accepted. None rejected.

| Id | Decision | Change |
| --- | --- | --- |
| I-13 | Accepted | One effective level list drives both SQL switches; zoom 4 test added |
| I-14 | Accepted | Advisory lock on a pinned connection, held through the attempt commit and execution; result write is fenced |
| I-15 | Accepted | Separate period rules; water keeps its multi-season average with a checked season set |
| I-16 | Accepted | Sensitivity caller and its fixtures updated in Task 8 |
| I-17 | Accepted | Months need a temperature to count; upstream zero-fill fixed. No live row has the fault |
| I-18 | Accepted | Scope and boundary version in the scenario summary and the web label |

## Round 3

Runner result: `/private/tmp/claude-501/s/906163114432/scratchpad/r3/claudex-e34qrgif/result.json`

```json
{
  "status": "completed",
  "mode": "review",
  "provider": "codex",
  "roles": {
    "host": "claude",
    "planner": "claude",
    "reviewer": "codex",
    "builder": "claude",
    "inspector": "codex"
  },
  "repo": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles",
  "plan": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles/docs/superpowers/plans/2026-12-31-map-unit-profiles.md",
  "plan_sha256": "db90516f9b8cad18a31125f82000200187fddb7a5ec384a0904bfe0671e39e56",
  "requested_model": null,
  "requested_effort": null,
  "base": null,
  "snapshot": null,
  "previous": "/private/tmp/claude-501/s/906163114432/scratchpad/r2/claudex-ch5z79dq/result.json",
  "started_at": 1798756172.682302,
  "artifacts": "/private/tmp/claude-501/s/906163114432/scratchpad/r3/claudex-e34qrgif",
  "cli_version": "codex-cli 0.180.0",
  "executable": [
    "/Users/aaron/.nvm/versions/node/v22.23.3/bin/codex"
  ],
  "disabled_mcp_servers": [
    "playwright"
  ],
  "exit_code": 0,
  "session_id": "01a2ce36-e2b9-7283-be11-c36bd40f36ed",
  "response": {
    "verdict": "REVISE",
    "summary": "The revised plan matches the supplied hash and incorporates all six round 2 dispositions. Two material issues remain in the sequencing and boundary-version handling of simulation baselines.",
    "findings": [
      {
        "id": "I-19",
        "severity": "high",
        "path": "docs/superpowers/plans/2026-12-31-map-unit-profiles.md:217-228 — Tasks 8 and 9",
        "evidence": "Task 8 requires the baseline resolver to use the scenario's boundary version and the sensitivity caller to populate that version. Scenario currently has no boundary_version_id field (services/api/app/db/models/phase6.py:78-111). The model change, migration and backfill are scheduled for Task 9. Consequently Task 8 cannot implement its stated contract for persisted national scenarios or construct the proposed versioned transient scenario while independently satisfying the requirement that make check remain green after every task.",
        "fix": "Move the scenario boundary-version column, migration, backfill and creation-path assignment into Task 8 or a preceding prerequisite task. Keep the batch-specific schema changes in Task 9. Verify the version-aware resolver and sensitivity fixtures before proceeding to fan-out."
      },
      {
        "id": "I-20",
        "severity": "high",
        "path": "docs/superpowers/plans/2026-12-31-map-unit-profiles.md:228-229 and services/api/app/api/v1/scenarios.py:156-180 — Tasks 9 and 10",
        "evidence": "The migration leaves legacy national scenarios without a boundary version when multiple versions share their demo flag and says they resolve as today. The existing national resolver has no boundary-version resolution at all. The rerun endpoint explicitly discards audience and loads the scenario directly by ID. The proposed request_run signature also receives no audience. With two published versions, a legacy national rerun therefore has no defined way to select an authorized version without mixing geography or silently choosing a different baseline. Stored versions can also become withdrawn after scenario creation, whereas geography.resolve_boundary_version explicitly hides withdrawn and other-audience versions.",
        "fix": "Define an explicit legacy-version resolution policy and enforce it before admission. Resolve against the requesting audience, persist the resolved version before enqueueing, and return a clear client error when the intended version cannot be determined safely. Validate stored versions against publication visibility on deferred and repeated runs. Test ambiguous legacy national scenarios, withdrawn versions and versions published only to another audience."
      }
    ],
    "coverage": [
      "Verified SHA-256 db90516f9b8cad18a31125f82000200187fddb7a5ec384a0904bfe0671e39e56 and reviewed the revised plan against the approved design and prior findings.",
      "Confirmed the revised effective tile-level list, separate advisory-lock transaction, multi-season water rule, sensitivity caller and fixture changes, missing-temperature handling, and scenario-summary scope requirements address I-13 through I-18 at the plan level.",
      "Traced scenario persistence, creation and rerun paths, boundary publication resolution, database session handling, sensitivity consumers, seasonal water writers and simulation draw generation."
    ],
    "limitations": [
      "Static review of a prospective implementation. No files were edited, tests run or work delegated.",
      "Live database contents, advisory-lock behavior under process failure, numerical equivalence, raster coverage and browser behavior were not independently exercised."
    ]
  },
  "usage": {
    "input_tokens": 647467,
    "cached_input_tokens": 587807,
    "cache_write_input_tokens": 0,
    "output_tokens": 3723,
    "reasoning_output_tokens": 72
  },
  "observed_models": [],
  "effective_model": "gpt-6.3-astra",
  "effective_sandbox": "read-only",
  "elapsed_seconds": 37.63
}
```

### Round 3 dispositions (host)

Both findings were checked against the code and accepted.

| Id | Decision | Change |
| --- | --- | --- |
| I-19 | Accepted | Version column, migration, backfill and creation-path assignment moved to the start of Task 8; Task 9 keeps only batch columns |
| I-20 | Accepted | `scenario_version` checks the stored version for the requesting audience before admission on every path; an unknown version is refused with 409, never guessed |

## Round 4

Runner result: `/private/tmp/claude-501/s/906163114432/scratchpad/r4/claudex-g8xbrgi0/result.json`

```json
{
  "status": "completed",
  "mode": "review",
  "provider": "codex",
  "roles": {
    "host": "claude",
    "planner": "claude",
    "reviewer": "codex",
    "builder": "claude",
    "inspector": "codex"
  },
  "repo": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles",
  "plan": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles/docs/superpowers/plans/2026-12-31-map-unit-profiles.md",
  "plan_sha256": "076b3bcd933260daf73817ce8dca73cb9ce0fe586d3f5c88d6e2e3266718437f",
  "requested_model": null,
  "requested_effort": null,
  "base": null,
  "snapshot": null,
  "previous": "/private/tmp/claude-501/s/906163114432/scratchpad/r3/claudex-e34qrgif/result.json",
  "started_at": 1798756239.976057,
  "artifacts": "/private/tmp/claude-501/s/906163114432/scratchpad/r4/claudex-g8xbrgi0",
  "cli_version": "codex-cli 0.180.0",
  "executable": [
    "/Users/aaron/.nvm/versions/node/v22.23.3/bin/codex"
  ],
  "disabled_mcp_servers": [
    "playwright"
  ],
  "exit_code": 0,
  "session_id": "01a2ce36-e2b9-7283-be11-c36bd40f36ed",
  "response": {
    "verdict": "REVISE",
    "summary": "I-19 and I-20 are resolved for migration sequencing and run admission. One material audience-isolation defect remains on scenario read paths.",
    "findings": [
      {
        "id": "I-21",
        "severity": "high",
        "path": "services/api/app/api/v1/scenarios.py:78-87,187-209 and services/api/app/services/phase6.py:625-665 — Tasks 8 and 10",
        "evidence": "The revised scenario_version check applies before run creation only. Existing scenario list, run-detail and brief handlers use audience for cache headers but omit it from their service queries. The list counts every scenario and get_simulation_run loads any run by ID. Consequently a scenario created against an internal-only boundary version can still expose its metadata, district results and brief through a public deployment sharing the database. Task 10 also adds district results without specifying boundary-publication visibility checks. Role checks alone do not enforce the deployment's publication audience.",
        "fix": "Apply audience-aware boundary visibility to scenario list queries and counts, run details, briefs and the new district-results endpoint. Check visibility through the owning scenario for child runs. Define safe handling for unresolved legacy versions. Test that internal-only and withdrawn versions are excluded from public listings and return 404 on direct reads, including child runs and briefs."
      }
    ],
    "coverage": [
      "Verified the plan SHA-256 matches 076b3bcd933260daf73817ce8dca73cb9ce0fe586d3f5c88d6e2e3266718437f.",
      "Confirmed the boundary-version migration and creation-path assignment precede baseline resolution in Task 8, with Task 9 correctly chained to that migration.",
      "Confirmed immediate, deferred and repeated run admission now receives the requesting audience and rejects ambiguous, withdrawn and other-audience versions.",
      "Traced scenario creation, reruns, listing, direct run reads, Markdown briefs, geography publication resolution and deployment audience configuration. No superseded admission behavior remains in the revised plan."
    ],
    "limitations": [
      "Static plan and repository review only. No files were edited, tests run or work delegated.",
      "Live database contents, runtime authorization behavior and prospective implementation details were not independently exercised."
    ]
  },
  "usage": {
    "input_tokens": 863229,
    "cached_input_tokens": 789545,
    "cache_write_input_tokens": 0,
    "output_tokens": 4438,
    "reasoning_output_tokens": 80
  },
  "observed_models": [],
  "effective_model": "gpt-6.3-astra",
  "effective_sandbox": "read-only",
  "elapsed_seconds": 21.86
}
```

### Round 4 dispositions (host)

| Id | Decision | Change |
| --- | --- | --- |
| I-21 | Accepted | Existing defect, confirmed: scenario reads ignore the audience. Task 8 adds one `visible_scenarios` rule for list, total, latest run, run detail and brief; Task 10 applies it to district results and child runs; the profile's simulations section uses it too. NULL versions are internal only |

## Round 5 (limit reached)

Runner result: `/private/tmp/claude-501/s/906163114432/scratchpad/r5/claudex-oqhjjo14/result.json`

```json
{
  "status": "completed",
  "mode": "review",
  "provider": "codex",
  "roles": {
    "host": "claude",
    "planner": "claude",
    "reviewer": "codex",
    "builder": "claude",
    "inspector": "codex"
  },
  "repo": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles",
  "plan": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles/docs/superpowers/plans/2026-12-31-map-unit-profiles.md",
  "plan_sha256": "772a48eb79b64897123a87947587927bdd379bb787d2dc599f4a319b766ad17c",
  "requested_model": null,
  "requested_effort": null,
  "base": null,
  "snapshot": null,
  "previous": "/private/tmp/claude-501/s/906163114432/scratchpad/r4/claudex-g8xbrgi0/result.json",
  "started_at": 1798756287.847317,
  "artifacts": "/private/tmp/claude-501/s/906163114432/scratchpad/r5/claudex-oqhjjo14",
  "cli_version": "codex-cli 0.180.0",
  "executable": [
    "/Users/aaron/.nvm/versions/node/v22.23.3/bin/codex"
  ],
  "disabled_mcp_servers": [
    "playwright"
  ],
  "exit_code": 0,
  "session_id": "01a2ce36-e2b9-7283-be11-c36bd40f36ed",
  "response": {
    "verdict": "REVISE",
    "summary": "I-21 is resolved in the revised plan. One integration defect remains in the browser's ETag revalidation path.",
    "findings": [
      {
        "id": "I-22",
        "severity": "medium",
        "path": "apps/web/src/lib/api/proxy.ts:8-35 and apps/web/src/app/api/v1/[...path]/route.ts:39-45 — Tasks 6, 7 and 14",
        "evidence": "The same-origin Next.js proxy forwards response ETags but upstreamApiHeaders omits If-None-Match. A browser revalidating a previously loaded metric or profile therefore sends a conditional request that becomes unconditional before reaching FastAPI. The API returns the full response instead of 304 even when unchanged. The proposed direct API tests would miss this failure.",
        "fix": "Forward If-None-Match through the proxy for conditional reads. Add a proxy-level test covering an unchanged response returning 304 and a changed response returning 200 with a new ETag. Verify the metric hook retains its cached values on 304."
      }
    ],
    "coverage": [
      "Verified the plan SHA-256 matches 772a48eb79b64897123a87947587927bdd379bb787d2dc599f4a319b766ad17c.",
      "Confirmed Tasks 7, 8 and 10 apply visible_scenarios to profile simulations, scenario listings and totals, latest runs, run details, briefs, district results and child reads. Unresolved legacy versions are restricted to internal reads.",
      "Traced existing scenario readers, geography publication filtering, deployment audience semantics, HTTP cache headers and the browser's same-origin API proxy."
    ],
    "limitations": [
      "Static review only. No files were edited, tests run or work delegated.",
      "Runtime audience isolation, browser caching behavior and the prospective implementation were not independently exercised."
    ]
  },
  "usage": {
    "input_tokens": 1294834,
    "cached_input_tokens": 1206770,
    "cache_write_input_tokens": 0,
    "output_tokens": 5225,
    "reasoning_output_tokens": 103
  },
  "observed_models": [],
  "effective_model": "gpt-6.3-astra",
  "effective_sandbox": "read-only",
  "elapsed_seconds": 27.46
}
```

### Round 5 dispositions (host)

| Id | Decision | Change |
| --- | --- | --- |
| I-22 | Accepted | Confirmed: the web proxy drops `If-None-Match`. Task 6 forwards it with a proxy test; Task 14 tests the 304 path |

**Status: not approved.** The round limit ended on REVISE. The I-22 revision has not been reviewed by Codex. Building needs the user's decision.

## Build decision (2027-01-01)

The user was told that the plan is not approved by Codex and that the I-22 revision is unreviewed, was offered a sixth round, and answered "go ahead". The build proceeds as a recorded user override on the unreviewed-spec path. The plan is still **not approved**. Claude builds; a fresh Codex session inspects the final code against the pre-build commit.

## Final inspection 1 (fresh Codex session, at 2bbe6c0)

Runner result: `/private/tmp/claude-501/s/906163114432/scratchpad/i1/claudex-q76wmtmi/result.json`

```json
{
  "status": "completed",
  "mode": "inspect",
  "provider": "codex",
  "roles": {
    "host": "claude",
    "planner": "claude",
    "reviewer": "codex",
    "builder": "claude",
    "inspector": "codex"
  },
  "repo": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles",
  "plan": "/Volumes/2TB/bangladesh-agriculture/.claude/worktrees/milestone-i-map-profiles/docs/superpowers/plans/2026-12-31-map-unit-profiles.md",
  "plan_sha256": "96f5494a6be185e12d02980ebf4f6db3a253d56b27481c114062a64fea04f0f4",
  "requested_model": null,
  "requested_effort": null,
  "base": "a6fca583cdc7ec184ac7bc1b1bcf038cd68bb255",
  "snapshot": "omitted here (file manifest); see the runner result",
  "previous": null,
  "started_at": 1798837963.109291,
  "artifacts": "/private/tmp/claude-501/s/906163114432/scratchpad/i1/claudex-q76wmtmi",
  "cli_version": "codex-cli 0.180.0",
  "executable": [
    "/Users/aaron/.nvm/versions/node/v22.23.3/bin/codex"
  ],
  "disabled_mcp_servers": [
    "playwright"
  ],
  "exit_code": 0,
  "session_id": "01a2d319-0d70-7973-8d8c-70bb8089bb18",
  "response": {
    "verdict": "REVISE",
    "summary": "The implementation has material defects in demo-data isolation, cache invalidation, simulation provenance, and boundary-version preservation. Several additional edge cases can produce misleading results or unsafe test behaviour.",
    "findings": [
      {
        "id": "I-01",
        "severity": "high",
        "path": "services/api/app/services/metric_registry.py; services/api/app/services/unit_profile.py",
        "evidence": "The registry's _record_source filters by boundary, dataset slug and variable but never checks the observation's is_demo flag. The profile's _crops query has the same omission. test_other_series_do_not_change_the_baseline demonstrates that a newer non-demo observation can exist alongside demo observations for the same unit and dataset. That newer observation would become the default map and profile value, with its demo classification derived from the dataset instead of the observation.",
        "fix": "Apply consistent demo isolation to period discovery, value queries, profile sections and source metadata. Require the record, unit, dataset and resolved boundary version to agree on demo status. Add mixed-series tests for both map and profile endpoints."
      },
      {
        "id": "I-02",
        "severity": "high",
        "path": "apps/web/src/features/map/hooks/useRevalidated.ts",
        "evidence": "The unsuccessful-response branch retains keptData for every error. The returned status is ready whenever cached data exists. After a boundary publication is withdrawn or access is revoked, a subsequent 401, 403 or 404 therefore leaves previously cached values or profiles available. NationalMap only reports mapped errors when status is error, so the old colouring can remain without a warning.",
        "fix": "Evict cached responses on authoritative access and availability failures, clear the corresponding rendered state, and propagate the error to consumers. Limit stale-data fallback to explicitly supported transient failures and visibly identify stale results."
      },
      {
        "id": "I-03",
        "severity": "high",
        "path": "apps/web/src/features/scenarios/ScenarioLabWorkspace.tsx",
        "evidence": "reopen restores the scope and six controls but discards scenario.boundary_version. handleRunScenario always posts a new scenario to /scenarios without a boundary_version parameter. Reopening a deferred scenario on a superseded publication can silently execute against the current default publication. The three configurable baseline price and cost parameters declared in schemas/phase6.py are also discarded and replaced by defaults.",
        "fix": "Use the existing scenario rerun endpoint when executing an unchanged saved scenario. For an edited copy, preserve its boundary version and complete parameter set, with an explicit choice if the user wants to switch versions. Test a deferred scenario on a superseded publication with non-default costs."
      },
      {
        "id": "I-04",
        "severity": "high",
        "path": "services/api/app/services/simulation_batch.py",
        "evidence": "request_run records dataset_checksums when the request is created. _fan_out refreshes them inside the batch input snapshot, but _execute resolves standalone baselines later without refreshing those checksums. An ingestion between enqueue and execution therefore produces a successful standalone run whose stored baseline and outputs use newer data while its provenance identifies the older datasets.",
        "fix": "Resolve standalone inputs and their checksums together in one repeatable-read snapshot and persist the matching checksums with the baseline and result. Extend the ingestion-between-request-and-execution test to standalone district and national runs."
      },
      {
        "id": "I-05",
        "severity": "medium",
        "path": "services/api/app/services/analytics.py",
        "evidence": "_price_alerts queries every retail coarse-rice dataset and indexes rows only by district and calendar month. The market_prices uniqueness constraint includes dataset_id, so two providers can legitimately supply the same month. One provider can overwrite another, or a current price from one provider can be compared with a previous-year price from another. The alert then attributes the result to the latest row's dataset. These alerts are also exposed through district_alerts in unit profiles.",
        "fix": "Use the registry's pinned price series for profile alerts or partition comparisons by dataset, currency, unit and demo status. Require both observations to belong to the same series and add overlapping-provider tests."
      },
      {
        "id": "I-06",
        "severity": "medium",
        "path": "apps/web/src/features/map/profile/ProfilePanel.tsx; apps/web/src/app/reports/district/[code]/page.tsx",
        "evidence": "The profile displays unit.boundary_version, but its district report and Markdown links contain only the unit code. The report page also fetches without a version. The existing reports API accepts boundary_version. Opening either report from a historical map can therefore return the current district's data or a 404 when the historical code no longer exists.",
        "fix": "Carry the selected boundary version through both report links and the report page's API request. Add a navigation test using two published versions with different values for the same code."
      },
      {
        "id": "I-07",
        "severity": "medium",
        "path": "apps/web/src/features/scenarios/DistrictResultsMap.tsx; services/api/app/schemas/phase6.py; services/api/app/services/phase6.py",
        "evidence": "DistrictResultsMap hardcodes isDemo to false, and the scenario response schemas do not expose the stored run's demo flag. The batch API test explicitly exercises a four-district demo publication while expecting the label 'All 64 districts (run separately)'. A demo batch can consequently appear to represent the full national dataset without the required DEMO identification.",
        "fix": "Expose scenario and run demo status through the API and browser schemas, propagate it into the map and reports, and display a persistent demo badge. Derive the district count from the resolved publication for demo and other nonstandard versions."
      },
      {
        "id": "I-08",
        "severity": "medium",
        "path": "apps/web/src/features/map/map-state.ts; apps/web/src/features/map/NationalMap.tsx",
        "evidence": "parseMapSettings converts metric and period values that fail METRIC_RE or PERIOD_RE to null. NationalMap uses null as the default selection and only displays its unknown-metric or unknown-period notice when the parsed value is truthy. A shared link such as ?metric=old-metric therefore silently opens Boro yield, and a malformed period silently selects the latest period.",
        "fix": "Preserve a separate invalid-parameter indicator during parsing and display the localized fallback notice whenever a supplied metric or period is rejected. Cover invalid syntax as well as syntactically valid but removed identifiers."
      },
      {
        "id": "I-09",
        "severity": "medium",
        "path": "services/api/tests/test_simulation_batch.py",
        "evidence": "test_owner_connection_loss_releases_the_claim calls pg_terminate_backend for every advisory-lock holder in the current database. Its predicate does not identify the paused worker or even the requested simulation lock. Running this integration test can disconnect unrelated sessions holding advisory locks in the shared test database.",
        "fix": "Capture the paused owner's backend PID and terminate only that verified connection. Alternatively constrain the lock lookup to the exact advisory lock key and assert that exactly one expected owner was found before terminating it."
      },
      {
        "id": "I-10",
        "severity": "low",
        "path": "services/api/app/services/metric_registry.py; services/api/tests/test_unit_profile_api.py",
        "evidence": "Task 6 explicitly specifies HTTP 400 naming valid levels for a district-only metric requested at upazila level. metric_values rejects divisions but returns HTTP 200 with an all-null payload for unsupported upazila requests, and test_a_district_metric_gives_upazilas_a_reason enshrines that different contract. The design's desired browser behaviour can still be provided independently.",
        "fix": "Return the specified 400 for unsupported API levels and let the map construct the all-no-data presentation from catalogue metadata, or explicitly reconcile and document the API contract change in the approved plan and API documentation."
      }
    ],
    "coverage": [
      "Verified the supplied plan's SHA-256 against the workspace and inspected the approved design.",
      "Reviewed the supplied changes and repository implementation across landscape ingestion, profile and metric queries, migrations, scenario baselines, batch execution, worker recovery, API routes, map state, browser caching, scenario UI, reports and associated tests.",
      "Traced shared-state and related consumers including market-price uniqueness constraints, water ingestion and nullable heat-flag readers, scenario artifact synchronization, district report routes, and simulation output readers.",
      "Examined the supplied synthetic coverage for islands, polygon holes, raster nodata, worker interruption, duplicate delivery, delayed map responses, and zero-baseline percentage handling."
    ],
    "limitations": [
      "Static review only. No tests, builds, migrations, benchmarks or live database queries were run.",
      "The supplied tracked diff was truncated. Repository inspection supplemented it, but exhaustive line-by-line verification of every generated artifact and manifest file was not completed.",
      "Real-data coverage, browser rendering, accessibility, performance measurements and actual worker crash recovery remain unverified."
    ]
  },
  "usage": {
    "input_tokens": 1196358,
    "cached_input_tokens": 802008,
    "cache_write_input_tokens": 0,
    "output_tokens": 3186,
    "reasoning_output_tokens": 61
  },
  "observed_models": [],
  "effective_model": "gpt-6.3-astra",
  "effective_sandbox": "read-only",
  "elapsed_seconds": 117.36
}
```

Dispositions: all ten accepted. I-01 to I-09 fixed in code or tests. I-10: the code stands and the plan was changed to match it. The fixes have not been inspected by Codex; one inspection round is left.

## Inspection 2 (final, fresh Codex session, gpt-6.3-astra, 79 s)

Base `2bbe6c0` (the snapshot of inspection 1), head `b829dc0`. A first try against the pre-build
commit did not start: 1,058,854 characters of input, 1,048,576 allowed. So this inspection read the
changes made since inspection 1, not the whole build again. Static review only.

Verdict: **REVISE**, 6 findings, all accepted.

| ID | Finding | Disposition |
|---|---|---|
| R2-01 | District reports mix demo and real rows, and do not say that a district is synthetic | Fixed: observations, climate and forecasts of the unit's own kind only; `is_demo` in the report, badge on the page, line in the Markdown |
| R2-02 | The same code under other boundaries keeps the old unit | Fixed: selection is keyed by code and boundary version |
| R2-03 | A late answer for an earlier choice wins | Fixed: answers for anything but the newest choice are dropped |
| R2-04 | A refusal clears the cache, not the views that are open | Fixed for 401 and 403. Other 4xx answers clear the cache and their own view only, as they concern one resource |
| R2-05 | A demo publication colours the map without a badge | Fixed: badge in the legend and in the comparison |
| R2-06 | A reopened scenario offers the areas of the current boundaries | Fixed: the area is fixed until the current boundaries are chosen; demo badges |

Both inspection rounds are used. **The fixes for R2-01 to R2-06 were tested, but no second model has
inspected them.** The plan itself was never approved by Codex; the user chose to build it anyway.
