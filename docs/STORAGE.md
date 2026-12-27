# Storage and Docker diagnostics

Measured 18 Oct 2026 on the primary development machine (macOS, Apple Silicon, Docker Desktop).
**Nothing listed here has been deleted.** Cleanup commands are recommendations for the machine
owner to run deliberately; none is executed by any Makefile target or script.

## Why this matters

Phase 1 hit `no space left on device` during an image build. Docker Desktop then hung and needed a
forced restart. Under the same pressure, Turbopack spent ~22 s compacting its cache mid-test,
which caused e2e timeouts. Low disk space produces misleading failures, so check `df -h /` first
when anything behaves strangely.

## Snapshot

Host volume: 228 GiB, **~2.5 GiB free** (Docker Desktop's VM disk image `Docker.raw` is 22 GB of
that and does not shrink automatically).

`docker system df`:

| Type | Total | Size | "Reclaimable" |
| --- | --- | --- | --- |
| Images | 24 | 19.95 GB | 18.71 GB |
| Containers | 19 (5 running) | 259 MB | 70 MB |
| Volumes | 17 | 2.29 GB | 0 B |
| Build cache | 41 entries | 2.63 GB | 2.55 GB |

Docker's "reclaimable" counts every image not used by a *running* container. **Most of it
belongs to unrelated projects on this machine** (open-webui 5.76 GB, codescene 2.58 GB, two MySQL
images, a Grafana/OTel/Prometheus/Loki/Tempo stack, pgvector, searxng, ntfy, composer, jaeger) and
their volumes. Do not run `docker system prune -a` or `docker volume prune`; they would remove
other projects' images and data.

### This project's Docker footprint

| Item | Size | Notes |
| --- | --- | --- |
| `bdtwin-web:latest` | 1.56 GB | Dev image (full `node_modules`). Rebuilt by `make up`. |
| `bdtwin-api:dev` | 1.01 GB | Dev image with dev dependencies |
| `imresamu/postgis:16-3.5` | 891 MB | Required |
| `node:22.23-bookworm-slim` | 349 MB | Base for the web image (required to rebuild) |
| `node:22-bookworm-slim` | 349 MB listed | **Unused**; pulled during Phase 1 troubleshooting. Shares layers with the pinned tag, so real savings are likely small. |
| Chainguard `minio` / `minio-client` | 221 MB / 80 MB | Required (digest-pinned) |
| `redis:7.4-alpine` | 59 MB | Required |
| Volume `bdtwin_pgdata` | ~90 MB | **Development database. Do not delete** without intent (`make reset` does). |
| Volume `bdtwin_miniodata` | ~23 kB | Object storage |
| Build cache | ≤ 2.6 GB | Mostly from this project's builds; safe to prune (rebuilds get slower) |

### Project working-tree artifacts (all gitignored, all regenerable)

| Path | Size | Regenerate with |
| --- | --- | --- |
| `apps/web/node_modules` | 572 MB | `npm ci` |
| `apps/web/.next` (incl. 48 MB standalone build) | 92 MB | `npm run build` / dev server |
| `services/api/.venv` | 199 MB | `uv sync` |
| `models/.venv` | 107 MB | `uv sync` |
| `apps/web/playwright-report`, `test-results` | < 1 MB | Any Playwright run |
| `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache` | negligible | Any run |

### User-level caches (shared with other projects)

| Path | Size | Notes |
| --- | --- | --- |
| `~/.npm` | 5.4 GB | Shared npm cache; `npm cache verify` is safe; deleting forces re-downloads for every project |
| `~/.cache/uv` | 4.0 GB | Shared uv cache; `uv cache prune` keeps entries still in use |
| Cursor sandbox cache | ~1.6 GB | Includes the Playwright Chromium build used by local e2e runs; managed by the editor |

### 25 Oct 2026 audit (Milestone 2D production verification)

Internal free space was 3.83 GiB. Removed: `apps/web/.next` (500 MB), `.mypy_cache` and
`__pycache__` (65 MB), and the stale `bdtwin-web:latest` dev image plus its stopped container
(~0.9 GiB; it returned 500 and is rebuilt by `docker compose build web`). Kept: other projects'
images (~19 GB), the build cache (6.2 GB), and `~/.npm` (4.7 GB); these need the owner's
decision. Swap on the internal disk (10–15 GiB, from desktop apps and the Docker VM on 8 GiB
RAM) is the dominant consumer. It drops only when that memory is released (quit apps or
reboot). The full audit is in `scratch/terrain/evidence/storage-audit-2026-10-25T1820Z.md`.

## Safe cleanup recommendation

In order of safety. Each step states what it costs. Run only what you are comfortable with.

```bash
# 1. Build cache (≈2.5 GB). Cost: next image build is slower. No data loss.
docker builder prune

# 2. The unused node tag pulled during troubleshooting. Cost: none (the pinned tag remains).
docker image rm node:22-bookworm-slim

# 3. Dangling images only (untagged leftovers of rebuilt bdtwin images). Cost: none.
docker image prune            # without -a: dangling only

# 4. Shared package caches, keeping what is still referenced. Cost: some re-downloads.
uv cache prune
npm cache verify

# 5. Reclaim space from Docker Desktop's VM disk after the above:
#    Docker Desktop → Settings → Resources → Disk usage limit, or Troubleshoot → "Clean / Purge data"
#    (the latter is DESTRUCTIVE for every project — not recommended here).
```

**Do not** run without first deciding about the other projects on this machine:
`docker system prune -a`, `docker volume prune`, `make reset` (deletes the bdtwin database),
or removing `~/.npm` / `~/.cache/uv` wholesale.

Steps 1–4 are expected to free roughly 3–4 GB. That is not enough on its own for comfortable work
(see below). The larger gains are in the unrelated images, which only their owner can decide on.

## Disk space required for reliable development

| Activity | Additional space needed |
| --- | --- |
| Steady state (stack running, nothing rebuilding) | ~0.5 GB headroom for logs, Postgres WAL, Turbopack cache |
| `make up` with image rebuilds | up to ~3 GB transient (new layers before old ones become dangling) |
| `npm run build` + Playwright | ~0.3 GB |
| Phase 2 (real boundaries, vector tiles, first rasters) | 2–10 GB depending on raster coverage; rasters go to MinIO, not git |

**Recommendation: keep at least 10 GiB free** on the host volume for Phase 2 work. Below
~5 GiB, image builds can fail and Docker Desktop can hang. The README's Docker prerequisite was
raised accordingly.

## External geospatial volume (hybrid layout)

Large immutable and derived geospatial files live on a removable disk. The git repository,
virtual environments, `node_modules`, Docker Desktop, and the active PostgreSQL / MinIO
volumes stay on the internal SSD.

### Prerequisites

1. The expected volume is mounted. On the current development machine that is `/Volumes/2TB`.
2. Persistent **Volume UUID** `EEE2F25F-3236-361A-B097-6FFF7AF72E97` (partition UUID
   `7FE43FA5-D37A-438F-8D39-07C37B3EAC4D`, device historically `/dev/disk6s2`). Confirm with
   `diskutil info /Volumes/2TB` before writing. Do not trust the volume name alone.
3. Filesystem is Mac OS Extended (Journaled) / HFS+. Do not reformat the disk.
4. The data root is `/Volumes/2TB/Bangladesh-Digital-Twin`. Do not overwrite unrelated files
   already on the volume.

### Environment

```bash
HOST_DATA_ROOT=/Volumes/2TB/Bangladesh-Digital-Twin
DATA_VOLUME_UUID=EEE2F25F-3236-361A-B097-6FFF7AF72E97
```

Compose bind-mounts `HOST_DATA_ROOT` at the container path `/data`. Application code keeps
using `DATA_ROOT=/data`. Raw and manifests are remounted `:ro`.

`.volume-identity.json` at the data root records the Volume UUID. When `DATA_VOLUME_UUID` is
set, startup readiness and terrain / overlay processing call `verify_data_root`. A missing,
empty, or different volume is a hard failure. The stack will **not** create a replacement
`DATA_ROOT` on the internal SSD.

### Dataset locations

| Role | Host path under `HOST_DATA_ROOT` | Container | Access |
| --- | --- | --- | --- |
| Immutable sources | `raw/` (`copernicus-dem-glo30`, `worldcover`, `hydrorivers`, `cod-ab-bgd`) | `/data/raw` | read-only |
| Manifests | `manifests/` | `/data/manifests` | read-only |
| Derived rasters / terrain | `processed/` | `/data/processed` | read-write |
| GDAL / terrain scratch | `scratch/` | `/data/scratch` | read-write |
| Stage 2D-D trial scratch | `scratch/terrain/2d-d-trial/` | `/data/scratch/terrain/2d-d-trial` | read-write |
| Volume identity | `.volume-identity.json` | `/data/.volume-identity.json` | read |
| Migration inventory | `migration-reports/` | (host only) | — |
| National DEM catalogue (metadata) | `raw/copernicus-dem-glo30/catalogue/national_inventory_2024_1.json` | `/data/raw/…` (ro) | read-only |
| Pilot DEM catalogue (preserved) | `raw/copernicus-dem-glo30/catalogue/products.json` | `/data/raw/…` (ro) | read-only |

Directory names match the repository (`worldcover`, not a renamed `esa-worldcover` tree). An
empty `raw/esa-worldcover/` directory exists only as a reserved alias and is not the live
dataset path.

### Storage safety checks

`resolve_data_path` refuses keys that leave this root, including `..` and symlink escapes,
and does not create a directory when the root is missing. `assert_space` still requires a
**2 GiB reserve** (unchanged). `free_bytes` probes the
existing ancestor of the intended path and does not create directories. Terrain processing
checks the processed-output filesystem and the scratch filesystem independently after the
volume identity is verified. Intermediate clip and tile estimates are included in the
needed-bytes figure. Stage 2D-D jobs also set `TMPDIR` / `TEMP` / `TMP`, `GDAL_TMPDIR`,
`CPL_TMPDIR`, and `PROJ_USER_WRITABLE_DIRECTORY` under the external scratch tree; setting
`TMPDIR` alone is not treated as sufficient. Preflight floors (configurable, conservative):
external free ≥5 GiB, internal free ≥5 GiB, swap used ratio ≤0.75, plus volume UUID match.
Those hard floors apply to both `terrain preflight --operation acquire` and
`--operation process`; they are never silently lowered for a small zip download.
Acquire skips peak-RAM/geoid gates; process does not. See
[TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md).
Peak DEM RAM remains UNKNOWN until a measured trial; see
[TERRAIN_TRIAL_RUNBOOK.md](TERRAIN_TRIAL_RUNBOOK.md).

### Drive disconnection

If the USB disk is unplugged, `/Volumes/2TB` disappears. Processing must stop. Do not
recreate `/Volumes/2TB/Bangladesh-Digital-Twin` on the internal disk (macOS can create a
folder at `/Volumes/2TB` that is not the external volume). Do not eject the drive while a
copy, ingest, or terrain job is running.

### Backup and recovery

1. Originals remain on the internal SSD until the owner explicitly approves deletion.
2. After a verified copy, recover internal space only from disposable caches listed above,
   not from `data/raw`.
3. To reconnect: remount the same Volume UUID, confirm `.volume-identity.json`, then start
   Compose.

### USB HDD performance

This volume is a USB hard disk (Solid State: Info not available). Sequential copies of
~1 GiB rasters can take minutes. Terrain tiling and GDAL warps will be slower than on the
internal SSD. Do not treat the disk as an SSD.

### Safe copy

```bash
python3 scripts/migrate_geospatial_to_volume.py
python3 scripts/check_volume_io.py          # scratch-only 32 MiB probe; does not touch datasets
python3 scripts/verify_storage_cutover.py   # HOST_DATA_ROOT must be the 2TB data root, not ./data
```

The migrate script verifies the Volume UUID, creates the layout, rsyncs `raw/`, `processed/`,
and `manifests/`, SHA-256-checks immutable sources, and writes
`migration-reports/phase-a-d-inventory.json`. It never deletes the internal originals.

Compose bind-mounts `HOST_DATA_ROOT` at container `/data`. Host CLI processes read `DATA_ROOT`
and `HOST_DATA_ROOT` from the repository `.env` and call `Settings.resolved_data_root()`.
Inside the API container `DATA_ROOT` remains `/data`.
