# Deployment Hardening Blueprint (`SEC-10`, `GOV-02`)

> **Status:** Reference deployment checklist for future staging or government deployment.
> The platform currently runs **strictly on localhost (`127.0.0.1`)**. Public hosting remains
> unauthorized until legal review (`GOV-01`), independent security assessment (`SEC-12`), and
> government hosting/residency decisions (`GOV-02`) are completed.

## 1. Transport Security & Edge Headers (`SEC-10`)

- **TLS termination:** Place a TLS 1.3 reverse proxy (Nginx, Envoy, or government WAF) in front of
  `bdtwin-web` and `bdtwin-api`. Never expose PostgreSQL (`5432`), Redis (`6379`), or MinIO
  (`9000/9001`) outside the private service subnet.
- **HSTS:** Automatically emitted by `services/api` when `APP_ENV` is `staging` or `production`
  (`Strict-Transport-Security: max-age=63072000; includeSubDomains`) and by `apps/web` when
  `ENABLE_HSTS=true`.
- **CSP & browser headers:** Enforced in `apps/web/next.config.ts` (`Content-Security-Policy`,
  `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`,
  `Permissions-Policy`) and `services/api/app/middleware.py`.

## 2. Rate Limiting (`SEC-10`)

- Automatically enforced in `staging` and `production` (and opt-in locally via
  `RATE_LIMIT_ENABLED=true`):
  - `RATE_LIMIT_READ_PER_MINUTE` (default `300` req/min per client IP)
  - `RATE_LIMIT_WRITE_PER_MINUTE` (default `30` req/min per client IP for scenario mutations)
- Rejections return HTTP `429` in the standard JSON error envelope (`code: "rate_limited"`) with
  `Retry-After`, `X-RateLimit-Limit`, and `X-RateLimit-Remaining` headers.
- For multi-replica deployments, supplement in-process limits with edge WAF / Redis rate limiting.

## 3. Secrets & Least-Privilege Identity (`SEC-01`, `SEC-06`, `SEC-07`, `SEC-08`)

- **No secrets in git:** Enforced in CI by the `secret-scan` Gitleaks job and `.gitleaks.toml`.
- **Runtime secrets manager:** Inject `POSTGRES_API_PASSWORD`, `POSTGRES_INGEST_PASSWORD`,
  `OBJECT_STORAGE_SECRET_KEY`, and OIDC client credentials from a managed secret store (e.g.,
  HashiCorp Vault or sovereign cloud KMS) rather than `.env` files on disk.
- **Least-privilege DB roles (`SEC-06`):** Keep `bdtwin-api` read traffic on `bdtwin_api_user`
  (`SELECT`-only), scenario writes on `bdtwin_ingest_user` (`INSERT/UPDATE` only; `DELETE` and
  `DDL` revoked; `audit_events` protected by PostgreSQL immutability trigger), and migrations on
  a separate ephemeral job using `bdtwin_owner`.
- **Federated OIDC (`SEC-07`):** Set `SCENARIO_AUTH_REQUIRED=true` and replace static Bearer
  tokens with verified JWTs from the designated government IdP (e.g., BCC / a2i SSO).

## 4. Observability & Alerting (`PLAT-15`)

- Scrape `GET /api/v1/system/metrics/prometheus` internally (never expose publicly without auth).
- Load `infra/observability/alerts.yml` into Prometheus Alertmanager.
- Ship structured JSON access & application logs (`x-request-id` + W3C `traceparent`) to central
  append-only log storage with ≥ 1 year retention for audit compliance.

## 5. Backups & Disaster Recovery (`PLAT-16`)

- Run scheduled checksummed PostgreSQL backups (`scripts/backup_db.sh`) to encrypted off-host
  storage inside Bangladesh (data residency per `GOV-02`).
- Run automated restore verification (`scripts/restore_verify.sh`) at least weekly against an
  isolated scratch database and alert on any checksum or row-count parity failure.
