# Demo architecture overview

Detailed design: [ARCHITECTURE.md](ARCHITECTURE.md),
[GEOSPATIAL_ARCHITECTURE.md](GEOSPATIAL_ARCHITECTURE.md),
[TERRAIN_ARCHITECTURE.md](TERRAIN_ARCHITECTURE.md).

```mermaid
flowchart LR
  Browser["Browser 127.0.0.1:3000"] --> Web["Next.js web"]
  Web --> API["FastAPI 127.0.0.1:8000"]
  API --> DB["PostgreSQL + PostGIS"]
  API --> Data["External HDD /data\nUUID-checked"]
  API --> MinIO["MinIO private objects"]
  API --> Redis["Redis readiness"]
```

- **Web** draws MapLibre (2D) and CesiumJS (3D). It never invents elevation.
  Prefer `make demo-web-dev` so the browser loads current `apps/web` source (Phase 2
  banner) without rebuilding `web-prod`.
- **API** enforces audience (`SPATIAL_AUDIENCE=internal` on Compose), publication gates,
  and path containment under the data root.
- **Data root** is `/Volumes/2TB/Bangladesh-Digital-Twin`, fail-closed on UUID mismatch.
- **Terrain** tiles are read from `processed/terrain/releases/bandarban-2024-1-v2` only
  through the API. They are not static public files.
- **Planned modules** (crops, economics, environment, policy) are separate phases. They are
  not part of tonight’s running demo.

Roadmap: [ROADMAP.md](ROADMAP.md). Priorities: [DEVELOPMENT_PRIORITIES.md](DEVELOPMENT_PRIORITIES.md).
