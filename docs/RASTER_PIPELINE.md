# Raster pipeline (ESA WorldCover)

Categorical land-cover only. Nearest-neighbour resampling is mandatory. Class integers are the
official v200 codes and are never recoded (40 remains Cropland, not rice).

## Stages

1. Discover tiles from the official product-grid GeoJSON (`ll_tile`).
2. Select tiles whose 3° cells intersect the COD-AB clip polygon.
3. Download Map COGs; skip when a verified local copy already exists.
4. SHA-256; inspect COG structure, CRS (EPSG:4326), dtype, nodata, sample class codes.
5. Register source + dataset + licence evidence. Do not grant `approved_public`.
6. Attempt a sparse Deflate Bangladesh COG (nearest-neighbour windows of 2048 px, skip empty
   windows, skip non-intersecting windows). Refuse bilinear/cubic.
7. If the 2 GiB reserve cannot cover a full-resolution mosaic, write a **source-mosaic
   descriptor** instead. Tiles then read the immutable COGs directly.
8. Histogram / class-code QA. Unexpected codes abort the run.
9. Internal publication of layer `land-cover`.

CLI:

```bash
bdtwin acquire worldcover --clip-boundary-version cod-ab-bgd-v03 --data-root /data
bdtwin ingest worldcover --skip-acquire --clip-boundary-version cod-ab-bgd-v03 --actor "<steward>"
```

## Tile service

`GET /api/v1/spatial/raster/{layer}/{version}/{z}/{x}/{y}.png` (z 0–16)

- On-demand PNG from rasterio + Pillow (ADR-024). No TiTiler. No pre-cut XYZ archive.
- Official class colours; nodata is fully transparent.
- Missing windows: **200** transparent PNG, not 404.
- Audience: only an `approved_*` publication visible to `SPATIAL_AUDIENCE`. Public gets 404.
- Cache: internal `private, no-store`. MinIO credentials never leave the server.
- Browser never downloads the full raster.

Memory: each request reads a 256×256 nearest-neighbour window from one or more source COGs.
COG overviews, when present, are used by GDAL for coarse zooms. There is no process-wide raster
cache; latency is dominated by object decode of the overlapping 3° tiles.

## Classification (v200)

10 Tree cover · 20 Shrubland · 30 Grassland · 40 Cropland · 50 Built-up · 60 Bare/sparse ·
70 Snow/ice · 80 Permanent water · 90 Herbaceous wetland · 95 Mangroves · 100 Moss/lichen.
