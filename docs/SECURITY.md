# Security review and future access-control architecture

Status: **30 Oct 2026 path-containment follow-up**, on the Milestone 2C review below.
Scope remains the local development platform (read-only API, no user accounts, COD-AB /
WorldCover / HydroRIVERS / Bandarban terrain approved for **internal display only**). This is
an engineering self-review, not the independent security assessment required before a pilot,
and it does not clear GOV-01.

## Dataset path containment (30 Oct 2026)

`resolve_data_path` used to join a stored key onto the data root and, for an absolute key,
return the path unchanged when that file already existed. A stored `storage_key` or mosaic
source containing `..`, or an absolute path outside the root, could therefore be opened.
URL terrain versions were already a separate check: they are a database lookup, not a
filesystem join.

The resolver now accepts only a relative key, or a container key whose first directory is
`/data/` (the Compose bind mount). Those `/data/` keys are rewritten onto the configured
root and then checked like any other relative key. It rejects an empty key, NUL, backslash
and drive-letter forms, `..`, any other absolute path, a missing data root, a broken
symlink, and a symlink whose target resolves outside the root. Containment uses
`Path.relative_to` on the canonical path, so `/approved/data-other` is not treated as inside
`/approved/data`.

Symlinks that stay inside the root and point at an existing file or directory are followed.
Ordinary missing files are returned and not created, so a tile route can still answer 404.
`read_contained_bytes` opens the final file with `O_NOFOLLOW` and checks the inode. Replacing
a parent directory between that check and a later open, including a Rasterio open of a COG,
is a remaining local time-of-check/time-of-use risk. Closing that fully would mean opening
every parent with a directory file descriptor. That was not implemented. Dataset keys are
written by the operator CLI, not by a public request. MinIO object keys are not passed
through this filesystem resolver.

External-volume identity is unchanged: a missing or different UUID still fails closed and
does not create a replacement tree on the internal disk. The two live keys,
`processed/terrain/releases/bandarban-2024-1-v2` and the WorldCover mosaic JSON, resolve
inside `/data`. The release was not modified (755 tiles, 8,452 bytes, `layer.json` SHA-256
unchanged).

## Current posture

| Area | Finding | Status |
| --- | --- | --- |
| Secrets in source control | `.env` is gitignored; `.env.example` contains only `change-me` placeholders; `make env` generates random local passwords. No credentials appear in code, tests, Dockerfiles or CI. | OK |
| CI credentials | The workflow reads **no repository secrets**. Database credentials are throwaway literals for ephemeral service containers. `permissions: contents: read`. Third-party actions are pinned to commit SHAs. Safe for pull requests from forks. | OK |
| Network exposure | Every Compose port binds to `127.0.0.1`. Nothing is reachable from the LAN. | OK (local) |
| Spatial audience | `SPATIAL_AUDIENCE` is process-wide. Compose defaults to `internal`. Public deployments get `404` for unpublished geometry. When `INTERNAL_ACCESS_TOKEN` is set, protected routes require a server-verified Bearer token. Error and internal responses are `private, no-store`. | **Blocker on any shared network unless the token is set *and* the Next.js hop is not exposed** — see open findings |
| API write surface | The API is `GET`-only (ADR-013); other methods return `405`. Data enters only via the operator CLI (`bdtwin import-boundaries`, `seed-demo`, `acquire`, `ingest`), which requires shell access. There is no publicly reachable administrative function. | OK |
| Input validation | All query/path parameters are typed and constrained by Pydantic/FastAPI (enums, regex patterns for codes and slugs, numeric ranges, `limit ≤ 500`). Semantically invalid combinations return `400`. Boundary manifests are validated with `extra="forbid"`. All SQL goes through SQLAlchemy with bound parameters; no string-built SQL. | OK |
| Error disclosure | Unhandled exceptions return a generic `internal_error`; details are only logged. **Changed in 1.5:** readiness check details (exception text, PostGIS version, migration revision) are returned only when `APP_ENV` is `development` or `test`; elsewhere failures say `unavailable`. | Fixed |
| API documentation exposure | **Changed in 1.5:** `/api/docs` and `/api/v1/openapi.json` are disabled when `APP_ENV=production`. The contract stays available in the repository (`apps/web/src/lib/api/generated/openapi.json`). | Fixed |
| CORS | Origins come from `CORS_ORIGINS` (exact match, no wildcard); only `GET` is allowed. Allowed request headers: `accept`, `accept-language`, `authorization`, `content-type`, `x-request-id`. No credentials mode. Tested in `test_cors_allows_only_configured_origins_and_get`. | OK |
| Request IDs | Client-supplied `X-Request-ID` is accepted only if it matches `[A-Za-z0-9-_.]{1,64}`, preventing log injection. | OK |
| Sensitive logging | Access logs contain method, path (no query string), status and duration. No headers, bodies, client IPs or connection strings are logged. `Authorization` is never written. Dependency-check failures log exception text, which can include host names and ports but not passwords. | OK |
| Web security headers | `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `X-Powered-By` removed. | Partial — see open findings |
| Containers | API image runs as non-root `app`; web runs as `node`; MinIO images are digest-pinned (ADR-007). | OK |
| **Database permissions** | Least-privilege roles (`SEC-06`) implemented via migration `b4e7c9a12f01` and `bdtwin ensure-db-roles`: API connects as non-superuser read-only `bdtwin_api_user` (`bdtwin_api`), operator CLI writes use DML-only `bdtwin_ingest_user` (`bdtwin_ingest`), and migrations run as owner. | **Fixed (Milestone A)** |
| **RBAC & append-only audit** | Persona roles (`public_viewer`, `policy_analyst`, `data_steward`, `system_admin`) enforced on scenario mutations & audit routes (`SEC-08`); `audit_events` protected by PostgreSQL `BEFORE UPDATE OR DELETE` immutability trigger (`AUD-01`). | **Implemented (Milestone E)** |
| **Secret scanning & edge hardening** | Gitleaks CI job (`secret-scan`) + `.gitleaks.toml` (`SEC-01`), sliding-window rate limiter (`429` error envelope + `Retry-After`), W3C `traceparent`, `Permissions-Policy`, CSP, and production HSTS (`SEC-10`); see [infra/DEPLOYMENT_HARDENING.md](../infra/DEPLOYMENT_HARDENING.md). | **Implemented (Milestone F)** |

## Dependency audit (26 Dec 2026)

Run with `make audit` (reports only; changes nothing). CI runs the same checks in the `audit` job.

| Scope | Tool | Result |
| --- | --- | --- |
| API (`services/api/uv.lock`, incl. dev) | `pip-audit --strict` on hashed export | 0 patched vulnerabilities (`opentelemetry-api` → 1.46.2, `pillow` → 13.0.0). One unpatched upstream advisory ignored explicitly: `CVE-2026-137940` (`PIL.ImageMath` integer divide overflow on untrusted mode-`I` TIFFs; `ImageMath` is never imported or called—Pillow is only used to encode verified RGBA numpy arrays to PNG). Re-evaluate when Pillow publishes a fix. |
| Scientific package (`models/uv.lock`) | `pip-audit --strict` | No known vulnerabilities |
| Web production dependencies | `npm audit --omit=dev` | 0 vulnerabilities (`maplibre-gl` → 5.24.2, `next` → 16.5.3, `dompurify`/`semver` patched) |
| Web dev tooling | `npm audit` | Informational dev-tooling advisories (e.g. `braces` under `eslint-config-next`); not bundled in production runtime |

The `braces` advisory lists all versions as affected with no patched release. `npm audit fix
--force` would downgrade `eslint-config-next` to 14.x, which is incompatible with Next 16.
**Accepted risk:** the package runs only in the linter on repository-controlled glob patterns, never
in the built application or on user input. CI blocks on production-dependency findings and reports
dev-tooling findings as warnings. Re-evaluate when an upstream fix is published.

## Open findings (ordered)

1. **Least-privilege database roles (`SEC-06`) — Implemented in Milestone A:**
   - `bdtwin_owner` — schema owner group; used by `migrate` (`alembic upgrade head && bdtwin geo sync-layers && bdtwin ensure-db-roles`).
   - `bdtwin_ingest` — `SELECT, INSERT, UPDATE` and sequence usage on existing and future tables (`ALTER DEFAULT PRIVILEGES`); used by `bdtwin_ingest_user` (`INGEST_DATABASE_URL`) for operator CLI writes. No `DELETE`, `TRUNCATE`, or DDL.
   - `bdtwin_api` — `SELECT` only on existing and future tables (`ALTER DEFAULT PRIVILEGES`); used by `bdtwin_api_user` (`DATABASE_URL`) for the read-only FastAPI process. Hidden writes inside GET paths (`sync_layers`) were removed and verified by `services/api/tests/test_db_roles.py`.
   - Future Phase 6 write endpoints (scenarios, runs) will receive narrowly scoped grants on their own tables only.
2. **Authenticated internal requester (blocker before shared-network exposure).** COD-AB geometry
   is served to an `internal` process. `127.0.0.1` remains the only trusted network boundary
   unless `INTERNAL_ACCESS_TOKEN` is set. Even then, the Next.js `/api/v1/*` proxy is a trusted
   hop: if it injects the server-only token, anyone who can reach the web process inherits
   internal geometry. Do not bind API or web to a LAN or public interface. Federated identity
   (SEC-07) is still required for a shared deployment.
3. **Content-Security-Policy and HSTS.** A conservative CSP (including `worker-src 'self' blob:`
   for MapLibre) is set on HTML responses. It still allows `'unsafe-inline'` / `'unsafe-eval'`
   for Next.js. HSTS belongs on the TLS-terminating proxy. Nonce-based CSP remains future work.
4. **TLS, secrets management, backups.** No deployment target exists yet. Requirements: TLS
   termination at a reverse proxy, secrets from a managed store (not `.env`), encrypted backups
   with tested restores, data-residency confirmation with government counterparts.
5. **Rate limiting.** Add at the reverse proxy before public exposure; tiles and GeoJSON are the
   most expensive (bounded today by zoom, simplify and level/parent filters).
6. **Dependency updates.** Enable Dependabot or Renovate when the repository has a remote.
   Pinned action SHAs need the same automation.
7. **MinIO licence.** MinIO is AGPLv3 (ADR-007); legal review before any government deployment.

## Trust boundary (Milestone 2B hardening)

```
Browser  --same-origin /api/v1-->  Next.js (127.0.0.1)
                                      |  forwards Authorization, or attaches
                                      |  server-only INTERNAL_ACCESS_TOKEN
                                      v
                                   FastAPI
                                      |  SPATIAL_AUDIENCE + optional Bearer
                                      v
                                   PostGIS
```

- **Enforcement is only in FastAPI.** Audience is a process setting. When
  `INTERNAL_ACCESS_TOKEN` is non-empty on an internal process, geography, tiles, search and
  catalog routes require `Authorization: Bearer <token>`. Comparison is constant-time
  (`hmac.compare_digest` on SHA-256 digests). Failures are generic `401 unauthorized` with
  `WWW-Authenticate: Bearer` and `Cache-Control: private, no-store`. Bodies never include
  geometry or coordinates.
- **Health** (`/health/live`, `/health/ready`) stays unauthenticated.
- **Frontend variables never authorize.** `NEXT_PUBLIC_*` is not read. `apiGet` (RSC/server)
  and the proxy may attach `INTERNAL_ACCESS_TOKEN` from the Node server environment only.
- **Tiles use the same gate as JSON.** `/spatial/tiles/...` depends on the same `Audience`
  dependency as `/admin-units` and `/admin-units/{code}/geometry`.
- **Public catalog** hides `restricted` / `confidential` / rejected-licence / planned datasets
  (`404`, not `403`). Public responses redact `download_method`, licence verifier identity,
  quality notes and ingestion messages. Checksums of openly published datasets stay visible.
  `license_evidence_uri` is still never served.
- **Unset token** (Compose default): localhost bind is the only control. Tests and single-developer
  use keep working. This is **not** shared-network ready.

### Local-development options (not a production IdP)

| Option | What it is | Status |
| --- | --- | --- |
| **A. Optional Bearer token** | Operator sets `INTERNAL_ACCESS_TOKEN` in `.env` (`openssl rand -hex 32`). API verifies it server-side. Web server may attach it on the hop. | **Implemented.** Safe for localhost. Not sufficient if the web process is reachable on a shared network. |
| **B. Federated OIDC** | Government IdP, PKCE session cookie, JWT validation at the API, roles from group claims. | **Not implemented.** Required before any shared or government deployment (SEC-07). |
| Process audience only | `SPATIAL_AUDIENCE=internal` + `127.0.0.1`. | Default when the token is empty. Local-only. |

Do not commit a token. Do not put one in `.env.example`. Do not enable shared-network binds.

## Future authentication and authorization architecture (OIDC — not implemented)

COD-AB is approved for internal display only. The real user population, identity provider and
legal requirements are not yet known. Option A above is a local-development control so that
internal geometry is not reachable without a server-side secret. It is not federated identity.
The design below records the intended production shape so Phase 2+ code does not paint itself
into a corner.

### Identity

- **Federated OIDC** against a government identity provider (to be confirmed with the ministry;
  candidates depend on the hosting agency). Self-hosted Keycloak is the fallback for pilots. The
  platform never stores passwords.
- The Next.js server performs the authorization-code flow with PKCE and holds the session in an
  `HttpOnly; Secure; SameSite=Lax` cookie. The browser never sees access tokens.
- The Next.js server forwards a short-lived access token to the API; FastAPI validates the JWT
  signature, issuer, audience and expiry against the IdP's JWKS. Service-to-service calls (worker,
  CLI) use client-credentials tokens.

### Authorization: roles from the blueprint personas

| Role | Blueprint persona | Can | Cannot |
| --- | --- | --- | --- |
| `viewer` | Public / pitch audience | Read published, non-restricted datasets and demo content | See restricted datasets, run scenarios |
| `analyst` | Agricultural analyst; environmental scientist | Read all permitted datasets, model validation metrics; run scenarios; export reports | Approve imports, change roles |
| `planner` | Ministry planner | Analyst rights plus government-finance scenarios and budget comparisons | Approve imports |
| `data_steward` | Data steward | Approve/reject imports, verify licences, edit provenance, publish datasets | Manage users or deployments |
| `admin` | System administrator | Manage role assignments, retention, deployments; read audit logs | Edit scientific data or provenance (separation of duties) |

- Enforced in the API by a FastAPI dependency (`require_role(...)`) on each route, with
  dataset-level checks for `license_status = restricted` datasets. The frontend hides
  unavailable actions but is **never** the enforcement point.
- Role assignments come from IdP group claims, mapped in configuration, so access reviews happen in
  the government's directory.
- Administrative functions (imports, licence verification, role mapping) stay off the public
  API surface: CLI or a separate internal-only admin service bound to a private network.

### Audit

- The blueprint's `audit_events(id, actor, action, timestamp, details)` table, append-only
  (`INSERT`-only grant; no `UPDATE`/`DELETE` for any application role), written in the same
  transaction as the action it records.
- Audited actions: dataset import/approval/licence verification, publication changes, scenario
  creation and simulation runs (with seed, dataset hashes, code commit, model version), report
  exports, role-mapping changes, failed authorization attempts.
- Ingestion runs already record checksums, code version and parameters (`ingestion_runs`); the
  CLI will additionally record the operator identity once identities exist.

### Privacy

The blueprint forbids collecting identifiable farmer data without legal basis. The current schema
holds only aggregate, administrative-unit-level data. Any future household or farmer-level data
requires a documented legal basis, data-protection impact assessment, minimisation and access
controls before schema work begins.
