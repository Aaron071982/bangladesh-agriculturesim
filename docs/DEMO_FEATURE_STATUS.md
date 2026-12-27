# Demo feature-status matrix

31 October 2026. Localhost only (`make demo-web-dev`). Totals in the authoritative
requirements matrix remain **144** requirements, **45** implemented, **42** tested,
**0** scientifically validated.

## Local demo acceptance (31 Oct 2026 — national 2D stabilization)

**Verdict: PARTIALLY READY** (elevated from prior blank-canvas / BGD ErrorNotice
regression). Essential geographic 2D + Bandarban 3D features passed browser visual
checks after the fixes below. Stage 2D-D DEM work remains **BLOCKED** (swap /
credentials). Nationwide terrain and scientific validation are **not** claimed.

### Root causes fixed

| Issue | Cause | Fix |
| --- | --- | --- |
| `BGD` ErrorNotice | Admin vector tiles emit synthetic `code=BGD` / `level=country`. Map clicks called `/admin-units/BGD`, which is not an ADM unit in COD-AB. | Treat `BGD` / `level=country` as national context; clear selection; no admin lookup. |
| Blank / unreliable MapLibre canvas | Missing `resize()` / `ResizeObserver` (unlike Cesium); admin fill opacity could bury overlays when layer order raced. Prior automation also misread WebGL `toDataURL` (no `preserveDrawingBuffer`) as “blank”. | Resize on load + container/window resize; sync layer stack; slightly reduce country/division fill opacity. |
| AdminSearch hydration overlay | Combobox ARIA + `type=search` browser chrome could skew SSR/client markup. | Stable ids; `type=text`; defer combobox ARIA until after mount. |

### Browser evidence (compositor screenshots, not HTTP-only)

- National 2D: Bangladesh outline, admin lines, WorldCover raster, HydroRIVERS blue network, attributions visible.
- Country click / `unit=BGD`: no ErrorNotice.
- Bandarban 3D: Cesium DEM ridges/valleys still render (`bandarban-2024-1-v2`).

### Automated tests

`vitest`: geo-context, map-state (`unit=BGD`), national-map (no BGD lookup; invalid unit error), admin-picker axe/keyboard — **passed**.

| Feature | Status | Notes |
| --- | --- | --- |
| Local launch with HDD UUID check | Working | `make demo-up` / `scripts/demo_up.sh` |
| API readiness | Working | PostGIS, migrations, Redis, MinIO, data volume |
| Frontend on 127.0.0.1:3000 | Working | Prefer `make demo-web-dev` (“Phase 2 — Engineering Validated”) |
| National MapLibre map | Working | Visual compositor evidence 31 Oct; country context OK |
| Country context `BGD` | Working | Not an admin unit; national view without ErrorNotice |
| 8 divisions / 64 districts / 507 upazilas | Working | COD-AB `cod-ab-bgd-v03` |
| District selection + drawer | Working | List + search + keyboard |
| Administrative search | Working | `/api/v1/spatial/admin/search` |
| Land-cover overlay (WorldCover) | Working (internal) | Visible raster + attribution; not a crop map |
| River overlay (HydroRIVERS) | Working (internal) | Visible network + attribution |
| Layer attribution / provenance | Working | |
| 2D ↔ 3D switch | Working | |
| Bandarban terrain `bandarban-2024-1-v2` | Working (internal) | Immutable; Cesium visual reconfirmed |
| Public terrain denial | Working | Process `SPATIAL_AUDIENCE=public` → 404 |
| Approved government basemap | Unavailable | GEO-09 blocked; neutral background |
| Nationwide terrain | Unavailable | Stage 2D-D preflight BLOCKED |
| Crop / economic / climate / policy modules | Unavailable | Planned / not available labelling |
| Scientific validation of elevation | Unavailable | GEO-12 NOT_STARTED |
| Legal approval / government certification / public host | Unavailable | Blocked / not authorized |

### Remaining limitations

- Host swap often remains high; prefer calm machine before DEM trial.
- CDSE credentials still unset.
- Next.js dev issues badge may still appear intermittently after HMR; hard reload if needed.
- No approved basemap; WorldCover clip styling inside COD-AB may look flatter than exterior tiles.

## Status words

Implemented ≠ tested ≠ scientifically validated ≠ legally approved ≠ government-certified ≠
publicly deployed. See [DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md).
