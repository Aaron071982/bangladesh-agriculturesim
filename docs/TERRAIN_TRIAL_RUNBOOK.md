# Operator runbook — Stage 2D-D one-cell trial (N20_E092)

Controlled one-cell workflow. **Do not download or process while gates fail.**
Immutable release: **`bandarban-2024-1-v2`**. Never target it.

External volume UUID: `EEE2F25F-3236-361A-B097-6FFF7AF72E97`  
Data root: `/Volumes/2TB/Bangladesh-Digital-Twin`  
Repo: `/Volumes/2TB/bangladesh-agriculture`  
Trial cell: **`N20_E092`** · product `a5862ed5-2d5b-4b6a-bb80-b0520473c012` · edition `2024_1`

## Step 1D / 1E / 1F status

| Item | Status |
| --- | --- |
| `bdtwin terrain acquire --cell` | **Implemented** (mocked tests only) |
| `bdtwin terrain verify --cell` | **Implemented** |
| `bdtwin terrain process --cell` | **Implemented** (experimental; no auto-publish) |
| Step 1E safety audit | **Done** — Content-Range resume validation hardened |
| Step 1F resource recovery | **Prepared** — operator must restart macOS manually; agent does not reboot |
| Real DEM download / process | **Not performed** |
| Live readiness before restart | **NO-GO** acquire (swap + credentials); **NO-GO** process (swap; peak RAM UNKNOWN) |

## Step 1F — operator-controlled resource recovery

Persistent Docker volumes (`bdtwin_pgdata`, `bdtwin_miniodata`) and the external HDD
datasets survive a normal restart. **Do not** run `make reset` or prune volumes.

### Safe project shutdown (before reboot)

```bash
cd /Volumes/2TB/bangladesh-agriculture
make demo-web-dev-down    # host Next.js only
make down                 # api + db + redis + minio; KEEPS volumes
```

Do not use `make reset` (`docker compose down -v`). Quit Docker Desktop from the menu
after `make down` if you want a fully cold start. Then restart macOS yourself.

### Credentials (local `.env` only; never commit; never paste into chat)

```
CDSE_USERNAME=your-cdse-username
CDSE_PASSWORD=your-cdse-password
```

Confirm with `bdtwin terrain credentials` (booleans only).

### After reboot — restore and check

1. Confirm `/Volumes/2TB` is mounted (UUID `EEE2F25F-3236-361A-B097-6FFF7AF72E97`).
2. Start Docker Desktop; wait until it is ready.
3. Restore the stack (no forced rebuild required):

```bash
cd /Volumes/2TB/bangladesh-agriculture
make demo-up
# optional host UI:
make demo-web-dev
```

4. Acquisition readiness (no download):

```bash
./scripts/post_restart_acquisition_check.sh
```

Or manually:

```bash
cd /Volumes/2TB/bangladesh-agriculture
set -a && source .env && set +a
export DATABASE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@127.0.0.1:${POSTGRES_PORT}/${POSTGRES_DB}"
cd services/api
PYTHONPATH=. .venv/bin/python -m app.cli terrain credentials
PYTHONPATH=. .venv/bin/python -m app.cli terrain preflight --cell N20_E092 --operation acquire
```

**Acquire PASS criteria:** status not `BLOCKED`; volume UUID OK; free ≥5 GiB internal and
external; swap used ratio ≤0.75; credentials configured.

**Processing remains separately blocked** while peak DEM RAM is UNKNOWN. Do not pass
`--limited-trial-approved` unless the operator explicitly records that decision later.

## Environment (every host CLI session)

```bash
cd /Volumes/2TB/bangladesh-agriculture
set -a && source .env && set +a
export DATABASE_URL="postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@127.0.0.1:${POSTGRES_PORT}/${POSTGRES_DB}"
cd services/api
```

Prefer the **host** venv so swap/RAM are readable. Never paste credentials into chat.

## 1. External HDD

```bash
diskutil info /Volumes/2TB | egrep 'Volume UUID|Mount Point|Volume Free Space|Volume Name'
python3 -c "import json; print(json.load(open('/Volumes/2TB/Bangladesh-Digital-Twin/.volume-identity.json'))['volume_uuid'])"
```

Expect UUID `EEE2F25F-3236-361A-B097-6FFF7AF72E97`. Stop if the mount or UUID is wrong.

## 2. Configure credentials (local only)

In checkout `.env` (never commit):

```
CDSE_USERNAME=your-cdse-username
CDSE_PASSWORD=your-cdse-password
```

```bash
PYTHONPATH=. .venv/bin/python -m app.cli terrain credentials
```

Expect `ready_for_authenticated_download: true`. Values are never printed.

## 3. Resource preflight (distinguish operations)

**Acquisition readiness** (zip download; skips peak-RAM and geoid gates; still enforces
volume UUID, ≥5 GiB free floors, swap ≤0.75, and credentials):

```bash
PYTHONPATH=. .venv/bin/python -m app.cli terrain preflight --cell N20_E092 --operation acquire
```

**Processing readiness** (DEM decode/tiling; requires geoid; peak RAM UNKNOWN still needs
`--limited-trial-approved`; same hard swap/disk/volume floors — never lowered):

```bash
PYTHONPATH=. .venv/bin/python -m app.cli terrain preflight --cell N20_E092 --operation process
# after operator review when peak RAM is still UNKNOWN:
PYTHONPATH=. .venv/bin/python -m app.cli terrain preflight --cell N20_E092 --operation process --limited-trial-approved
```

Exit code `2` means `BLOCKED`. Do not acquire if acquire-preflight is `BLOCKED`.
Do not process if process-preflight is `BLOCKED`. An acquire `PASS` is **not** a process `PASS`.

## 4. Catalogue / prepared config

```bash
PYTHONPATH=. .venv/bin/python -m app.cli terrain show-config --cell N20_E092
```

Inventory path (do not casually overwrite):

`raw/copernicus-dem-glo30/catalogue/national_inventory_2024_1.json`

## 5. Acquire exactly one cell

Requires acquire-preflight non-`BLOCKED` and configured credentials.

```bash
PYTHONPATH=. .venv/bin/python -m app.cli terrain acquire --cell N20_E092 \
  --expected-product-id a5862ed5-2d5b-4b6a-bb80-b0520473c012
```

Behavior:

- Resolves the cell only through the national catalogue (product id / edition / size / digests).
- Downloads **only** that product via the official CDSE `$value` URL template (no arbitrary URLs).
- Writes `…/tiles/N20_E092.zip.part` on the external volume, verifies MD5/BLAKE3, then
  atomically finalizes to `N20_E092.zip`.
- Reuses an existing **verified** archive; refuses to overwrite a non-verified file.
- Records provenance under `raw/copernicus-dem-glo30/evidence/acquisitions/` (no secrets).

**Do not** use `bdtwin acquire copernicus` for this cell (Bandarban pilot clip only).

Expected archive:

`/Volumes/2TB/Bangladesh-Digital-Twin/raw/copernicus-dem-glo30/tiles/N20_E092.zip`

## 6. Verify the downloaded archive

```bash
PYTHONPATH=. .venv/bin/python -m app.cli terrain verify --cell N20_E092
```

Checks existence, size, MD5, BLAKE3 (when catalogue provides it), zip CRC, and expected DEM
member. Writes a JSON report under
`scratch/terrain/2d-d-trial/N20_E092/verification/`. Exit code `1` on `FAIL`.
Never marks a file verified from its filename alone.

## 7. One-cell processing trial

Requires a verified archive and process-preflight non-`BLOCKED`.

Gates only (no DEM processing):

```bash
PYTHONPATH=. .venv/bin/python -m app.cli terrain process --cell N20_E092 \
  --limited-trial-approved --gates-only
```

Full experimental process (only after gates pass; **not** run in Step 1D):

```bash
PYTHONPATH=. .venv/bin/python -m app.cli terrain process --cell N20_E092 \
  --limited-trial-approved
```

- Uses `trial-N20_E092-2024-1-vN` under `processed/terrain/releases/`.
- Scratch forced to `scratch/terrain/2d-d-trial/N20_E092` with external temp env.
- `auto_publish=false`; publication is refused.
- Never writes `bandarban-2024-1-v2`.

## 8. Failure recovery

| Situation | Action |
| --- | --- |
| `.zip.part` left after interrupt | Re-run `terrain acquire`; resumes if CDSE returns HTTP 206, otherwise restarts cleanly (does not append on ignored Range) |
| Checksum mismatch | Partial discarded; archive not finalized |
| Existing non-verified `.zip` | Acquire refuses overwrite — move aside manually if a clean download is required |
| Process failure | Staging stays under scratch (`…-abandoned-<epoch>`); nothing published |
| Preflight `BLOCKED` | Stop; do not lower floors |

## 9. Logs and provenance

- CLI prints JSON to stdout; failures to stderr.
- Acquisition provenance: `raw/copernicus-dem-glo30/evidence/acquisitions/N20_E092_2024_1.json`
- Verification report: `scratch/terrain/2d-d-trial/N20_E092/verification/N20_E092.verify.json`
- Processing manifest (after a real run): `processed/terrain/releases/trial-N20_E092-2024-1-vN/processing.json`

## Exact next operator action (after Step 1D)

1. Calm swap to ≤0.75; prefer ≥10 GiB internal free.
2. Set `CDSE_*` in `.env`; run `terrain credentials`.
3. Run `terrain preflight --cell N20_E092 --operation acquire` until non-`BLOCKED`.
4. Run `terrain acquire --cell N20_E092 --expected-product-id a5862ed5-2d5b-4b6a-bb80-b0520473c012`.
5. Run `terrain verify --cell N20_E092`.
6. Run process preflight with `--limited-trial-approved`, then `terrain process` only if authorized.

## Related docs

- [NATIONAL_TERRAIN_RESEARCH.md](NATIONAL_TERRAIN_RESEARCH.md)
- [TERRAIN_ARCHITECTURE.md](TERRAIN_ARCHITECTURE.md)
- [TERRAIN_PROCESSING.md](TERRAIN_PROCESSING.md)
- [STORAGE.md](STORAGE.md)
- [CHANGELOG.md](CHANGELOG.md)
