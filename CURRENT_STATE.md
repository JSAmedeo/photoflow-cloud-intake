# Current State

Last updated: 2026-05-05

## Read This First

This file is the short handoff for new chats. Use `context.md` and `CLAUDE.md`
for deeper background and durable project rules.

## Runtime

```text
LAN backend machine: 192.168.20.40
LAN API:             http://192.168.20.40:8000/api/v1
LAN admin:           http://192.168.20.40:8000/admin
LAN docs:            http://192.168.20.40:8000/docs
Schema revision:     20260505_0001 (head)
```

The backend runs on the dedicated LAN machine, not the main development
machine. Preserve this workflow:

```text
develop locally
-> commit/push
-> pull on 192.168.20.40
-> run migrations if needed
-> restart backend
-> test from LAN/mobile
```

## Git State

```text
LAN pulled commit:   fe76c08 Add Phase 6 cloud readiness seams
Local extra commit:  a2ad808 Let LAN startup prefer .env profile values
```

`a2ad808` is a helpful LAN startup script fix. It makes `start-lan.ps1` prefer
`.env` values over stale process environment variables and prints the Phase 6
runtime profile at startup. Pull it to the LAN host when convenient.

## Latest Validation

```text
Local pytest:        100 passed
LAN pytest:          100 passed
LAN smoke test:      PASS
```

LAN smoke test passed against:

```text
http://192.168.20.40:8000/api/v1
```

It validated health/status, API-key guard, setup-code registration, session
upsert, new upload, unsupported content-type rejection, idempotent retry,
local-photo retry, manifest count, and photo_uid file retrieval.

## Current Phase

Phase 6, Cloud Readiness Refactor, is implemented and partially LAN-validated.

Completed in Phase 6:

- Storage service boundary with `LocalDiskStorageService`
- Repository layer for venue, device, session, and photo access
- Service layer for device, session, photo upload, manifest, status, and auth
- Runtime profile config: `ENVIRONMENT`, `STORAGE_BACKEND`,
  `DATABASE_BACKEND`, `AUTH_MODE`
- Status/admin runtime profile reporting
- Unsupported future backend values fail clearly
- `docs/CLOUD_READINESS.md`
- Phase 6 regression tests

Remaining Phase 6 LAN checks:

```text
multi-device simulation
retry/failure simulation
manual admin/status profile confirmation
photo preview/admin page spot check
```

## LAN Environment

Recommended `.env` on `192.168.20.40`:

```text
API_HOST=0.0.0.0
API_PORT=8000
DEFAULT_VENUE_ID=1
DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db
UPLOAD_DIR=C:/PhotoFlowData/uploads
LAN_IP=192.168.20.40
PHOTOFLOW_API_KEY=<shared staging key>
ENVIRONMENT=lan
STORAGE_BACKEND=local
DATABASE_BACKEND=sqlite
AUTH_MODE=api-key
MAX_UPLOAD_MB=25
ALLOWED_UPLOAD_CONTENT_TYPES=image/jpeg,image/png,image/webp
MIN_FREE_DISK_MB=1024
```

Setup-code registration uses the venue `setup_code`, not the slug. The default
setup code is:

```text
LOCAL-TEST-VENUE
```

## Useful Commands

Run LAN smoke test:

```powershell
.\scripts\smoke-mobile-queue.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>"
```

Run LAN pytest:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Run simulations from the dev machine for a better LAN/mobile-style check:

```powershell
.\scripts\simulate-multi-device-uploads.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>" `
  -SetupCode "LOCAL-TEST-VENUE" `
  -DeviceCount 3 `
  -PhotosPerDevice 10 `
  -SessionKey "PHASE6-SIM" `
  -Concurrent
```

```powershell
.\scripts\simulate-upload-retries.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>" `
  -SetupCode "LOCAL-TEST-VENUE" `
  -SessionKey "PHASE6-RETRY"
```

## Current Non-Goals

Do not add cloud hosting, PostgreSQL runtime switching, object storage runtime
switching, JWT/login, Docker, Redis, Celery, billing, customer SaaS UI, image
processing, or printing features unless explicitly requested.

