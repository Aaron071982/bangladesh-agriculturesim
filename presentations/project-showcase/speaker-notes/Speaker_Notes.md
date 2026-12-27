# Speaker notes: Bangladesh National Agricultural Digital Twin project showcase

28 slides. The same notes are embedded in the PowerPoint file (Notes pane). Evidence as of 31 October 2026.

Suggested length: 40 to 50 minutes plus questions (about 1.5 minutes per slide).

## Slide 1: Title

WHAT TO SAY
Good morning. This is the Bangladesh National Agricultural Digital Twin: a geographic foundation that is meant to grow into a national agricultural intelligence, simulation and decision-support platform. Everything in this deck comes from the project repository and its validation records as of 31 October 2026. The map on the right is drawn from the same COD-AB v03 boundary file the application imports: 8 divisions, 64 districts and 507 upazilas.

KEY POINTS
- The platform runs today as an internal, localhost build. It has not been publicly deployed.
- The deck separates what is built and tested from what is planned.

LIMITATIONS TO STATE
- Nothing shown is government-certified, legally approved or scientifically validated.

TRANSITION
Let me start with the project in one slide.

## Slide 2: Executive overview

WHAT TO SAY
In plain terms: we have built the geographic layer of a national digital twin. It is a working web application with a real national map, the full administrative hierarchy, land-cover and river overlays, and real 3D terrain for one pilot district, Bandarban. All of it sits on a tested data and API platform designed to take the agricultural modules that come next.

KEY POINTS
- The requirements matrix tracks 144 requirements. 45 are implemented and 42 have passing automated tests. 0 are scientifically validated.
- The six status words are deliberately kept separate: implemented, tested, scientifically validated, legally approved, government-certified, publicly deployed. Only the first two have been achieved, and only for part of the scope.

LIMITATIONS TO STATE
- No crop, climate, economic or policy model exists yet. Those are later phases.

TRANSITION
Why does Bangladesh need this kind of platform in the first place?

## Slide 3: Why Bangladesh needs integrated agricultural intelligence

WHAT TO SAY
Agricultural decisions depend on many kinds of information: where administrative areas are, what the land is covered by, where rivers run, how high the ground is, what was planted and harvested, weather, soil, prices and budgets. In practice these sit with different institutions, in different formats, with different codes and update cycles. Before anyone can ask "what if", they need one consistent geographic frame where all of it lines up.

KEY POINTS
- The left-hand items marked "Integrated now" are actually loaded in the platform: boundaries, land cover, rivers, and terrain for one district.
- The others are needs recorded in the requirements matrix. Their candidate sources are listed as unverified in the project's data catalogue.

LIMITATIONS TO STATE
- We deliberately make no statistical claims on this slide. The project has not yet ingested agricultural statistics, so it cannot quantify the problem itself.

TRANSITION
So what exactly do we mean by a digital twin?

## Slide 4: What is an agricultural digital twin?

WHAT TO SAY
A digital twin is a living digital representation of a real system. It observes the system, represents it consistently, lets you simulate changes, and supports decisions, with each decision feeding back into what you observe. For agriculture, the system is land, water, crops, markets and the institutions that act on them.

KEY POINTS
- Today's build is the "Represent" stage: a consistent geographic model of Bangladesh with reference layers.
- "Observe" is only partly present. The layers are reference datasets (2021 land cover, a static river network, a terrain snapshot), not live feeds.
- "Simulate" and "Decide" are future stages that depend on data and validated models.

LIMITATIONS TO STATE
- We do not call the current system a full digital twin. It is the foundation one would be built on.

TRANSITION
Here is an honest status dashboard of what exists.

## Slide 5: Capability maturity (current development status)

WHAT TO SAY
This is the capability maturity matrix. Each row is a capability, its status, the evidence behind that status, what it is useful for, and what it needs next. The statuses come from the requirements matrix, the 31 October demo feature status, and the Milestone 2E validation report.

KEY POINTS
- "Implemented and verified" means engineering evidence: automated tests plus a real browser capture. It does not mean scientific validation.
- Land cover, rivers and terrain are "Implemented but limited": they work but are internal-only, reference-year, or a single district.
- Accessibility is partial: an axe-core audit was done and defects were fixed in source, but the production image has not been rebuilt and no live screen-reader pass was run.
- Nationwide terrain, legal approval and certification are blocked. The agricultural modules are planned.

LIMITATIONS TO STATE
- The production web image predates the latest source fixes. The current source runs in the dev server used for the demo.

TRANSITION
Let's look at the working product, starting with the national map.

## Slide 6: Interactive national map

WHAT TO SAY
This is a real screenshot of the national map, captured from the running application on 31 October. Three layers are on: COD-AB administrative boundaries as vector tiles, ESA WorldCover land cover as a raster, and the HydroRIVERS network. The attribution line at the bottom is generated by the app from each layer's provenance record.

KEY POINTS
- Engine: MapLibre GL JS 5.7.3 in a Next.js 16 / React 19 front end.
- Navigation: pan and zoom, click any district, or use the list and search. The view state is kept in the URL (unit, longitude, latitude, zoom, layers), so a view can be bookmarked or shared.
- Clicking the country itself is treated as national context. This was a fix made on 31 October; it previously raised an error.

LIMITATIONS TO STATE
- There is no approved basemap yet (requirement GEO-09 is blocked), so the background is neutral.
- Raster colour outside the border is simply the extent of the source tiles. The platform does not analyse neighbouring countries.

TRANSITION
Underneath the map is a complete administrative hierarchy.

## Slide 7: Administrative hierarchy

WHAT TO SAY
The platform holds the full COD-AB Bangladesh v03 administrative release: 8 divisions, 64 districts and 507 upazilas. These maps are drawn for this deck from the same source file, and its SHA-256 matches the checksum the project recorded at import.

KEY POINTS
- Boundaries are versioned and immutable in PostGIS. Every unit keeps its source code (OCHA p-code), parent, bounding box, label point and geometry.
- The import is manifest-driven, checksummed, licence-gated and provenance-recorded. It completed with zero geometry repairs.
- The district drawer shows identity, codes, parent division, ADM3 children, provenance and licence.

LIMITATIONS TO STATE
- The release is approved for internal use only. It is not a government-certified boundary set.
- Union and lower levels are not modelled.
- Where the source has no verified Bangla name, the app says so and does not generate one.

TRANSITION
How do users find a place in all of this?

## Slide 8: Search and selection

WHAT TO SAY
Users can find any administrative unit three ways: click it on the map, choose it from the 64-district list, or search. The search box accepts a name, a historical alias, or a source code. Selecting a result opens the drawer you see here and moves the map to that unit. This screenshot is the real Bandarban drawer, with its parent division, p-code, boundary release, bounding box and its seven upazilas.

KEY POINTS
- Search endpoint: /api/v1/spatial/admin/search. Warm median response was about 9 ms (n = 20) in the Milestone 2E measurements.
- Playwright tests cover search, ADM3 drill-down, the all-districts drawer and focus recovery.
- Keyboard: arrow keys, Home and End move through the district list in the current source.

LIMITATIONS TO STATE
- The search box itself is not in this capture. Its behaviour is described from the source code and test specifications.
- The keyboard listbox fix is in source but not yet in the rebuilt production image.

TRANSITION
Now the first data overlay: land cover.

## Slide 9: Land cover (ESA WorldCover)

WHAT TO SAY
This is ESA WorldCover at 10 metres for 2021, shown in the application. WorldCover is a global land-cover map produced by the European Space Agency from Sentinel-1 and Sentinel-2 imagery. It assigns each 10-metre pixel to a broad class such as tree cover, cropland, built-up, permanent water or mangroves.

KEY POINTS
- Six source tiles intersecting Bangladesh were acquired. Their SHA-256 values all match the project record.
- Map tiles are generated from the unchanged source COGs; the originals are never modified.
- The layer panel shows the official class legend, source, version, licence (CC BY 4.0) and limitations.
- It is labelled as a 2021 reference year, with no time slider.

LIMITATIONS TO STATE
- Class 40 is "cropland" in general. It is not rice, not a crop type, not yield, and not a parcel or ownership map.
- It has not been scientifically validated for Bangladesh in this project.
- It is approved for internal use only until legal review.

TRANSITION
The second overlay is the river network.

## Slide 10: River network (HydroRIVERS)

WHAT TO SAY
This is HydroRIVERS version 1, from WWF and McGill University's HydroSHEDS programme. It is a modelled drainage network derived from elevation data. The platform imported 25,341 river reaches that intersect Bangladesh and serves them as vector tiles, with stream order controlling what shows at each zoom level.

KEY POINTS
- Source reach IDs are preserved. Source, clipped and simplified geometries are stored separately, so display clipping never overwrites network connectivity.
- Attributes like long-term average discharge are labelled as source-derived estimates in the tiles themselves.
- It lets users see how rivers relate to administrative areas and land cover.

LIMITATIONS TO STATE
- It is not surveyed channels, not gauge observations, not live discharge, not a flood forecast and not a routing or hydraulic model.
- The HydroSHEDS v1 licence does not permit public redistribution on this platform until legal review, so the layer is internal only.

TRANSITION
The real value appears when these layers are combined.

## Slide 11: Multi-layer exploration

WHAT TO SAY
Every layer is registered in a layer registry and appears only if it is published for the current audience. Users control each layer from one panel: visibility, opacity, legend, source, version, attribution, availability, temporal coverage and a limitations notice. Overlays are added and removed on a single map instance, so toggling a layer does not reload the map.

KEY POINTS
- Three layers are live internally: boundaries (vector tiles), rivers (vector tiles) and land cover (raster tiles).
- Planned and restricted layers such as soil, climate and crops are listed so users can see why they are unavailable. No fake overlays are drawn.
- Layer visibility is stored in the URL, so a combined view can be shared.

LIMITATIONS TO STATE
- The bottom of the stack is a neutral background, because no basemap with suitable government-use terms has been approved.
- This diagram is a schematic built from the layer documentation and source code, not a screenshot.

TRANSITION
Now let's switch to 3D.

## Slide 12: 3D terrain (Bandarban)

WHAT TO SAY
These are real captures of 3D terrain in the application, using CesiumJS. The ridges and valleys are Bandarban's hill terrain, built from two Copernicus DEM GLO-30 cells. The left capture is from the current source on 31 October. The right is from the production container tested on 30 October.

KEY POINTS
- Terrain release: bandarban-2024-1-v2, 755 tiles, zoom 0 to 12. It is immutable; an earlier v1 failed QA and returns 404.
- Tiles are served only through the API to the internal audience. Public requests get 404.
- Switching from 2D to 3D took about 1.8 seconds warm, and back took about 0.13 seconds.
- The 3D view is desktop-only. Mobile 3D is not claimed.

LIMITATIONS TO STATE
- Only Bandarban has real terrain. Nationwide terrain is not done.
- Colour is elevation shading for display only, from minus 100 to 1,100 metres.
- The Cesium logo is the library's default credit. The project does not use Cesium ion services.

TRANSITION
What do these heights mean, and what don't they mean?

## Slide 13: Understanding terrain and elevation

WHAT TO SAY
The terrain covers Bandarban district plus a small buffer. It is highlighted in gold on the national map. Within that area, users can see relief, ridgelines, valleys and the general shape of the hill country.

KEY POINTS
- Copernicus GLO-30 heights are delivered relative to the EGM2008 geoid. The pipeline converts them to WGS84 ellipsoid heights (h = H + N), which is what Cesium expects. Two independent implementations (PROJ and GeographicLib) agree within 4.8 mm.
- Decode checks: three control samples (992 m, minus 60 m and 30.6 m) match within 0.01 m.
- Vertical scale defaults to 1.0. A 2x option is labelled display-only.

LIMITATIONS TO STATE
- GLO-30 is a digital surface model. It includes vegetation and buildings; it is not bare earth.
- It is not survey-grade, not flood depth, not irrigation or drainage design, and not bathymetry.
- Outside the outlined coverage the surface is 0 m filler, not terrain.
- Scientific validation (GEO-12) has not started. Rendering correctly is not validation.

TRANSITION
Stepping back: how do all these sources fit together?

## Slide 14: Geographic data integration

WHAT TO SAY
This table shows every geospatial source in the running platform, what role it plays, how it is served, its licence gate, and how integrity is checked. The common thread is that each source goes through the same contract: source URL, publisher, licence and verifier, coverage, units, checksum and an ingestion-run audit.

KEY POINTS
- Every source file is checksummed. The checksums were rechecked read-only during the Milestone 2E validation.
- Every dataset is labelled with its data nature: observed, estimated, forecast, scenario or reference. All current layers are reference data.
- Synthetic demo data is flagged at the source, dataset and record level, and the database refuses to mix demo and real units.

LIMITATIONS TO STATE
- Several sources are approved for internal use only. Public use waits on legal review (GOV-01).

TRANSITION
Here is the engineering that makes that possible.

## Slide 15: Engineering infrastructure

WHAT TO SAY
This is the implemented architecture, left to right: source datasets, ingestion and processing, storage, the API, and the web interface. Each component shown as active is running in the local Compose stack. Two are provisioned but not yet used by application code, and they are marked that way.

KEY POINTS
- Ingestion: a Python CLI (bdtwin) with manifest-driven importers. Processing uses Rasterio (GDAL), Shapely, PyProj and pyshp.
- Storage: PostgreSQL 16 with PostGIS 3.5, plus an external data volume that fails closed if its UUID does not match.
- API: FastAPI, versioned under /api/v1, read-only, with one response envelope. It serves vector tiles, raster tiles and Cesium terrain.
- Reliability: API 168 tests passed (1 documented skip); web unit tests 55 passed; production browser tests 24 passed and 8 skipped by design; scientific package 7 passed. Plus strict typing, path-containment checks and resource preflight checks.

LIMITATIONS TO STATE
- The CI workflow is written but has never run: the repository has no commits or remote yet.
- The API connects with a superuser locally. Least-privilege roles are required before any shared deployment.
- Some architecture notes are older than the code. The evidence register lists those discrepancies.

TRANSITION
What can a user actually do with this today?

## Slide 16: What users can do right now

WHAT TO SAY
These are eight workflows a user can carry out in the current build. Each is backed by an automated browser test or a real capture. Six are fully working within the internal deployment. Two (3D terrain and the land-cover and river overlays) work with clear limits.

KEY POINTS
- Shareable views: the URL carries the selected unit, camera and active layers.
- The dataset catalogue shows source, licence and verifier, coverage, checksum and ingestion status for each dataset.
- The system page shows live readiness of the database, migrations, Redis, object storage and the data volume.

LIMITATIONS TO STATE
- All of this runs on localhost for an internal audience. There are no user accounts yet, because authentication is a later phase.

TRANSITION
Let's walk through three concrete use cases.

## Slide 17: Use case 1: regional geographic exploration

WHAT TO SAY
Use case one: regional geographic exploration. A planner, analyst or visiting delegation needs a fast, consistent picture of where places are and how they nest. Today they can open the national map, select a division, drill down to a district and its upazilas, read the official codes, and share the exact view by link.

KEY POINTS
- The drawer lists source identifiers, the boundary release and the child units, so everyone uses the same codes.
- This is useful now for briefings, orientation, and preparing data-collection or survey frames by administrative unit.

LIMITATIONS TO STATE
- No agricultural statistics are attached to any unit yet. The drawer intentionally shows none.
- To answer "how much was produced here" requires verified crop statistics by district and season, which are Phase 3 dependencies.

TRANSITION
The second use case adds land cover and rivers.

## Slide 18: Use case 2: land-cover and river context

WHAT TO SAY
Use case two: land-cover and river context. Someone preparing a field visit, a research proposal or a programme concept wants to understand the broad landscape of an area. They can switch on land cover and rivers, fade layers with the opacity sliders, read the official legend, and see how mapped rivers relate to district boundaries and land-cover patterns.

KEY POINTS
- Useful now for orientation, hypothesis generation and choosing where to look more closely.
- Every layer shows its source, year and limitations, so the context is not mistaken for current measurements.

LIMITATIONS TO STATE
- This is a 2021 reference snapshot and a modelled river network.
- It cannot tell you which crop is grown, flood depth, salinity or irrigation status.
- Those need crop maps, flood-extent observations, soil and salinity surveys and irrigation data. All of those are recorded as blocked or not started in the requirements matrix.

TRANSITION
The third use case uses 3D terrain.

## Slide 19: Use case 3: terrain exploration

WHAT TO SAY
Use case three: terrain exploration in Bandarban. In the hill districts, relief shapes access, settlement and where cultivation is practical. A user can open Bandarban, switch to 3D, orbit and tilt the camera, and see ridges, valleys and drainage patterns, with the terrain notice explaining datum and limits on screen.

KEY POINTS
- Useful now for demonstrations, field-planning orientation, and communicating hill-district geography to non-specialists.
- The pipeline that produced Bandarban is the same one that will produce national terrain. It is already tested end to end.

LIMITATIONS TO STATE
- One district only. Visual and qualitative use only.
- Slope analysis, erosion risk, suitability or drainage design would need a validated elevation model, ideally a bare-earth DTM, plus soil and land-use data.

TRANSITION
So who benefits, now and later?

## Slide 20: Value for government, researchers and planners

WHAT TO SAY
This slide separates what each audience can use immediately from what they could use once later modules are built and validated. The left column is available today on the internal build. The right column is a future institutional use and should be read as such.

KEY POINTS
- Government: a demonstrator of how national geographic information could be organised, sourced and governed in one platform.
- Researchers: a provenance-tracked geographic frame with stable unit codes for joining their own data.
- Planners and partners: orientation, briefing and a reference architecture to evaluate.
- Technical teams: an open, inspectable stack with tests and documentation.

LIMITATIONS TO STATE
- Future uses depend on authoritative data agreements, validated models, legal approval and, for official use, government acceptance.

TRANSITION
How does the platform grow from here into a digital twin?

## Slide 21: From geographic platform to digital twin

WHAT TO SAY
On the left is where the 84 module requirements stand today. M01, the geographic twin, is largely implemented. Most other modules have not started, and several are blocked on data. On the right is the planned progression: crop intelligence first, then economic intelligence and environment and water in parallel, then the policy laboratory, then a pilot.

KEY POINTS
- Each phase ends with tests, a change summary and explicit approval before the next starts.
- Each phase adds to the same foundation: observation tables and a model registry (Phase 3), object storage for rasters (Phase 5), a background worker and simulation tables (Phase 6), authentication and audit before any write API.
- Phase 0, research intake, is not done. A verified source inventory is a prerequisite for Phase 3.

LIMITATIONS TO STATE
- Roadmap durations in the blueprint are illustrative, not commitments.

TRANSITION
The next four slides describe the future functional areas. Everything on them is future capability.

## Slide 22: Crop, land and soil intelligence (future)

WHAT TO SAY
This and the next three slides cover the eleven functional areas beyond geography. Every item is future capability. For each area: what it would do, who would use it, the data and models it needs, an example output, and its status today.

KEY POINTS
- Crop production is the anchor. The blueprint recommends Boro rice and 2 to 4 pilot districts, but that decision is still pending.
- The first model is deliberately modest: seasonal-naive and regression baselines, then a district yield model compared against them, with time-aware backtesting and uncertainty.
- Land and soil add suitability and salinity, which depend on soil survey data that has not been acquired.

LIMITATIONS TO STATE
- No crop series, soil layer or yield model exists today. Example: "studying crop-production scenarios" becomes possible only after Phase 3 exit, which is a backtested district forecast with metrics and a model card.

TRANSITION
Next: climate, water and environment.

## Slide 23: Climate, water and environment (future)

WHAT TO SAY
Climate and environmental analysis, and water, irrigation and hydrology, depend on time series that the platform does not hold yet: rainfall, temperature, flood extents, groundwater and river flows.

KEY POINTS
- Example future analysis: regional drought exposure using standard indices (SPI or SPEI) from long precipitation records.
- Example: comparing irrigation investments, using crop water requirement (ETc = Kc x ET0, FAO-56) and irrigated area by district and season.
- Example: estimating supply under hypothetical climate conditions. Long-range outputs (2032 to 2035) would be labelled as scenarios, never forecasts.
- Calibrated flood (HEC-RAS) and groundwater (MODFLOW) models are long-term options that need local calibration data.

LIMITATIONS TO STATE
- The river network and terrain we have now are context only. They are not a hydrological model.

TRANSITION
Then the economic side: economics, finance, food security, supply chains and markets.

## Slide 24: Economics, markets and food security (future)

WHAT TO SAY
Five functional areas cover the economic side: agricultural economics, government agricultural finance, food security, supply chains and logistics, and markets and trade. They all depend on crop production outputs plus price, cost, budget and trade data.

KEY POINTS
- Design rule: no invented official prices. Calculators are transparent formulas, and user-entered assumptions are clearly labelled.
- Example: evaluating a possible fertiliser policy change starts as a cost and revenue calculation with stated assumptions. Claiming a causal effect needs identified response functions from evaluated policy studies.
- Example: exploring agricultural budget allocations uses an NPV calculator with cited or user-entered flows.
- Example: modelling transport disruptions needs licensed road, warehouse and market data and is a later-phase item.

LIMITATIONS TO STATE
- None of these modules has started. Food balance sources have not even been identified yet.

TRANSITION
Finally, the policy laboratory and decision support.

## Slide 25: Policy simulation and AI decision support (future)

WHAT TO SAY
Policy simulation and AI-assisted decision support sit on top of everything else. The intended workflow: choose a region, crop and period; check data quality; define a scenario; run it; compare it with the baseline, including uncertainty; and export a report with full source and model metadata.

KEY POINTS
- The simulation pipeline is specified step by step: validate, resolve data snapshots, build features, forecast, compute economics and food balance, aggregate, attach uncertainty, and persist.
- Reruns with the same inputs, data, code and seed must give identical results.
- Guardrails: every model needs a model card; forecasts need chronological splits and uncertainty; correlation is never presented as a causal policy effect.
- Comparing alternative government interventions is the end goal, but only once the upstream models are validated.

LIMITATIONS TO STATE
- Today only the model-card contract and units library exist in the scientific package. There are no trained models.

TRANSITION
Here is the roadmap that gets us there.

## Slide 26: Development roadmap

WHAT TO SAY
The roadmap has four bands. Completed: the foundation, stabilisation and Phase 2 milestones 2A to 2E. Active engineering: the production image rebuild, nationwide terrain (Stage 2D-D) and accessibility. Planned: research intake, then Phases 3 to 7. And a band of validation and approvals that no amount of engineering can substitute for.

KEY POINTS
- Nationwide terrain: a PostGIS intersection found 27 one-degree Copernicus cells with Bangladesh land. Two are already acquired. The other 25 are about 2.56 GiB to download.
- Terrain acquisition waits on a processing plan, CDSE credentials and safe machine resources (disk and swap). The Bandarban release stays immutable.
- Public hosting is deliberately the last stage and is not authorised.

LIMITATIONS TO STATE
- Phase 2 is formally "partially implemented, blocked" because the basemap and legal review are blocked and terrain validation has not started.

TRANSITION
Which brings us to accuracy, governance and limitations.

## Slide 27: Scientific accuracy, governance and limitations

WHAT TO SAY
This slide is the integrity statement for the whole deck. Every limitation here is also recorded in the project documentation, and the application shows most of them on screen.

KEY POINTS
- Boundaries: COD-AB v03 under CC BY-IGO 3.0, approved internally, not certified.
- WorldCover: general classes, 2021 reference year, not a crop or ownership map.
- HydroRIVERS: modelled network, redistribution not permitted.
- Copernicus DEM: a surface model covering one district so far.
- Vertical datum: converted from EGM2008 to the WGS84 ellipsoid.
- Terrain visualisation is not hydrological modelling.
- No forecasting exists, so nothing has been validated.
- Legal review GOV-01 is blocked, including the MinIO AGPL question, and government certification has not been requested.

LIMITATIONS TO STATE
- Preparation for certification exists as a checklist. Preparation is not certification.

TRANSITION
To close: what has been built and what comes next.

## Slide 28: Conclusion

WHAT TO SAY
To summarise. What has been built is real: a national geographic platform with verified administrative geography, integrated land-cover and river layers, real 3D terrain for Bandarban, and a tested, provenance-first data and API foundation. What it is not yet is equally clear: no agricultural observations, forecasts or simulations, no legal approval, no certification, and no public deployment.

KEY POINTS: IMMEDIATE NEXT MILESTONES
1. Rebuild the production image so tests run against the latest fixes, and run a live screen-reader check.
2. Continue Stage 2D-D: national terrain acquisition and processing once resources and credentials are in place.
3. Complete Phase 0 research intake and choose the pilot crop and districts.
4. Obtain the legal review (GOV-01) and an approved basemap (GEO-09).
5. Commission independent validation of terrain (GEO-12).

CLOSING
The geographic foundation is the hardest thing to retrofit, and it is in place. The next step is authoritative agricultural data, and partners who hold it.

Thank you. Questions welcome.
