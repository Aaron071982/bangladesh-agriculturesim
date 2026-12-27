# River network (HydroRIVERS v1)

HydroRIVERS is a **modelled** 15 arc-second drainage network. It is not surveyed channels, not
gauge observations, and not a hydraulic model.

## Geometry roles (kept separate)

| Column | Meaning |
| --- | --- |
| `geom_source_3857` | Unclipped intersecting geometry. Identity / connectivity. |
| `geom_display_3857` | Intersection with the COD-AB processing boundary. Map clip only. |
| `geom_3857` | Simplified display copy (`simplify` 150 m). Vector tiles. |

Do not overwrite source connectivity with clipped geometry. Do not claim the clip is routing-ready.

Accepted types: LineString and MultiLineString. Non-line and invalid geometries are **skipped and
counted**, not silently repaired. Multipart parts are retained.

## Ingestion

1. Download `HydroRIVERS_v10_as_shp.zip` from the official HydroSHEDS file store.
2. Inspect ZIP members; verify `.shp` / `.dbf`; read `.prj` (WGS 84).
3. Read the delivered schema; require `HYRIV_ID` (do not invent identifiers).
4. Keep reaches that **intersect** the COD-AB union of divisions.
5. Import attributes as JSON (`ORD_CLAS`, `ORD_STRA`, `DIS_AV_CMS`, …). Discharge and order are
   labelled source-derived estimates.
6. GiST indexes on all three geometries; unique `(feature_set_id, source_feature_id)`.
7. Extracted shapefile directory is deleted after import; the original ZIP stays immutable.
8. Publish layer `rivers` to **internal** only. `governance.publish(..., PUBLIC)` is refused.

Zoom: HydroRIVERS `ORD_CLAS` 1 is the main stem; Strahler `ORD_STRA` increases with size. Tiles
filter `min_zoom <= z`.

## Tiles

`GET /api/v1/spatial/tiles/rivers/{version}/{z}/{x}/{y}` — MVT layer name `rivers`.
Properties include `source_feature_id`, `hyriv_id`, `ord_clas`, `dis_av_cms`, and
`discharge_is_source_estimate=true`. The Asia archive is never offered as a download.
