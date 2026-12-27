# Spatial ingestion (overlays)

Operator-only CLI. No public write API.

```bash
# Inside the API container, or on the host with DATABASE_URL / DATA_ROOT / MinIO env set.
# Compose bind-mounts HOST_DATA_ROOT at /data. See docs/STORAGE.md for the external volume.
bdtwin acquire worldcover|hydrorivers --clip-boundary-version cod-ab-bgd-v03 --data-root /data
bdtwin ingest  worldcover|hydrorivers --skip-acquire --actor "<accountable person>" \
    --clip-boundary-version cod-ab-bgd-v03 --data-root /data
```

`--skip-acquire` reuses verified files under `data/raw`. Duplicate downloads are avoided when
size or SHA-256 matches. Large transfers abort if free space cannot cover the request plus a
2 GiB reserve. Unrelated Docker images and user files are never deleted.

## Storage layout (this repository)

```
data/raw/worldcover/v200/2021/map/*.tif
data/raw/worldcover/v200/2021/evidence/
data/raw/hydrorivers/v1/asia/HydroRIVERS_v10_as_shp.zip
data/raw/hydrorivers/v1/asia/evidence/
data/processed/worldcover/v200/2021/*.tif|*.mosaic.json
data/processed/hydrorivers/v1/reach-ids.json
```

Object storage (MinIO) receives **private** copies of sources and derived files. Restricted
archives are not world-readable. Compose still binds MinIO to `127.0.0.1`.

Asset `storage_key` values are paths relative to `DATA_ROOT` (`/data` in Compose) so the API
container can open the same files the host wrote.

## Publication gates

WorldCover: CC BY 4.0 evidence is stored; milestones through `approved_internal` may be granted
by ingest. `approved_public` is **not** automatic.

HydroRIVERS: HydroSHEDS v1 evidence is stored; internal display only. Public vector tiles remain
blocked until redistribution review.

`government_certified` is never set by these pipelines.
