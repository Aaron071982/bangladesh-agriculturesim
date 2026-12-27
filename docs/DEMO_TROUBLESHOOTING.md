# Demo troubleshooting

## External disk not found or wrong UUID

Symptom: `make demo-up` exits with `BLOCKED` or readiness shows `data_volume` failed.

1. Confirm the drive is mounted at `/Volumes/2TB`.
2. Confirm `/Volumes/2TB/Bangladesh-Digital-Twin/.volume-identity.json` exists.
3. Confirm Volume UUID `EEE2F25F-3236-361A-B097-6FFF7AF72E97`
   (`diskutil info /Volumes/2TB`).
4. Confirm `.env` has matching `HOST_DATA_ROOT` and `DATA_VOLUME_UUID`.

The stack fails closed. It will not invent a data root on the internal SSD.

## Port already in use

Compose binds `127.0.0.1:3000` and `127.0.0.1:8000`. If another process holds them,
stop that process or change `WEB_PORT` / `API_PORT` in `.env`. Do not expose `0.0.0.0`.

## Frontend looks old (Phase 1 banner, listbox issue)

The Compose `web-prod` image may predate source fixes. Do **not** rebuild the production
web image while internal free space is under ~10 GiB or swap is elevated
([STORAGE.md](STORAGE.md)).

Preferred fix for local demos: serve current source without a rebuild:

```bash
make demo-web-dev
curl -fsS http://127.0.0.1:3000/ | grep -F 'Phase 2 — Engineering Validated'
```

`demo-web-dev` stops `web-prod` only to free port 3000, keeps the API stack, and refuses
to start when swap / free disk / available RAM fail its conservative gate. Stop with
`make demo-web-dev-down`. API fixes remain live through the API container bind mount.

## Host Next.js will not start (resource gate)

Symptom: `make demo-web-dev` exits `BLOCKED` citing swap ratio or free space.

1. Close heavy apps / reduce Docker Desktop load until swap used ratio is clearly below
   the script threshold (default 0.90) and several hundred MiB RAM are free.
2. Do not lower the gate to force a start.
3. Do not run `docker system prune -a` or delete datasets.
4. `make demo-up` may still present the older `web-prod` image if that container is
   restarted — suitable only when the outdated banner is acceptable for the session.

## Excessive memory while host Next.js is running

If swap climbs hard or the machine becomes unresponsive:

```bash
make demo-web-dev-down
```

That stops only the host frontend. Leave API/data alone. Do not bypass terrain resource
gates or start DEM work to “free” memory.

## Terrain missing in 3D

1. Confirm you are on Bandarban (search `Bandarban`).
2. Confirm
   `http://127.0.0.1:8000/api/v1/spatial/terrain/bandarban-2024-1-v2/layer.json` returns 200.
3. Do not regenerate the release. Contact engineering if the immutable release is damaged.

## Low internal disk or heavy swap

Skip image builds and Playwright full suites. Keep using `make demo-up`. Do not run
`docker system prune -a` or `docker volume prune`.

## Never for a demo

- `make reset` (deletes database and object-storage volumes)
- Nationwide DEM download
- Modifying `bandarban-2024-1-v2`
- Presenting placeholder crop or scenario pages as real results
- Binding the stack to a public interface
