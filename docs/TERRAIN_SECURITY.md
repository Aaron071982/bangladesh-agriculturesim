# Terrain security

- Compose publishes API/web/MinIO on `127.0.0.1` only.
- `GET /spatial/terrain/{version}/layer.json` and `*.terrain` use the same audience gate as
  other spatial tiles. Public audience receives `404 not_found` and `Cache-Control: private, no-store`.
- Internal responses are `private, no-store` with `X-Spatial-Audience`.
- `approved_public` is never set by the Copernicus acquire or ingest path.
- Child `{z}/{x}/{y}.terrain` routes use the same publication/audience gate as `layer.json`.
- Derived tilesets live under `data/processed/terrain/releases/`. Source GeoTIFFs are never
  copied into `apps/web/public` or a public bucket.
- `CDSE_USERNAME` / `CDSE_PASSWORD` are optional environment variables. They are not logged
  and must not be committed. Empty values block download. `bdtwin terrain acquire` uses the
  official CDSE product `$value` URL template only (no arbitrary download URLs), writes
  provenance without secrets/tokens, and refuses path traversal outside `DATA_ROOT`.
- Experimental `bdtwin terrain process` refuses `auto_publish` and never targets immutable
  `bandarban-2024-1-v2`.
- Next.js `/api/v1` is a trusted hop that may attach `INTERNAL_ACCESS_TOKEN`. That is not
  end-user authentication. Do not bind the web process off localhost.
- Cesium ion tokens are not used. `Ion.defaultAccessToken` is cleared.
- `storage_key` remains an internal column and is not returned by the API.
- Tile files are resolved only from the database `storage_key` of an active internal
  publication. `resolve_data_path` rejects `..`, absolute paths other than the `/data/`
  container prefix, and symlinks that leave the data root or do not resolve. Integer
  `z`/`x`/`y` (`z ≤ 16`) are joined only after that check and read with `O_NOFOLLOW`.
  A parent-directory swap between the check and the open remains a local TOCTOU limit.
  URL text never becomes a path segment. Traversal attempts, unpublished releases
  (including the QA-failed `v1`) and missing tiles return 404.
- Tiles are served as `application/octet-stream`, never as executable or HTML content.
- `CesiumEngine` exposes `window.__bdtwinCesium` (viewer handle for Playwright evidence) only
  when `NODE_ENV !== "production"`. It is removed on unmount. Production bundles do not
  include it.
- The geoid grid is fetched only from the official PROJ CDN and verified against a pinned
  SHA-256 before use.
