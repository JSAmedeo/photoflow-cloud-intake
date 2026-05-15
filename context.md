# PhotoFlow Cloud Intake Context

## Handoff Shortcut

Read `CURRENT_STATE.md` first for the concise current commit/runtime/validation
snapshot. This file keeps the longer project context, domain rules, and phase
history.

## Current Status

PhotoFlow Cloud Intake is the local/LAN development backend for the PhotoFlow
Mobile capture workflow. Phases 1-5 are complete and the current backend is
live on the dedicated LAN development machine:

```text
LAN backend machine: 192.168.20.40
Mobile API base URL: http://192.168.20.40:8000/api/v1
Internal admin: http://192.168.20.40:8000/admin
Current Phase 5 commit: ab50a1e Add Phase 5 schema and LAN deployment hygiene
Current schema revision: 20260505_0001 (head)
```

The Android app has successfully tested against that second-machine backend.
The LAN host has pulled the Phase 5 commit, installed requirements, passed the
full pytest suite, fully stopped the old Uvicorn reload workers, and restarted
from:

```text
C:\Projects\photoflow-cloud-intake
```

Current validated LAN checks:

```text
pytest: 92 passed
GET /api/v1/status: 200 OK
GET /status: present in OpenAPI
api_base_url: http://192.168.20.40:8000/api/v1
/admin without auth: 401 Unauthorized
/admin with shared staging key: 200 OK
Alembic migration: PASS, revision 20260505_0001 (head)
backup verification: PASS
restore-plan verification: PASS
LAN mobile queue smoke test: PASS
```

This is now the preferred backend target for continued Android LAN testing.
Public testing and deployment are still future cloud-hosting work.

The repo is intended to stay lightweight for now: FastAPI, SQLite, local disk
uploads, Windows-friendly scripts, and a narrow mobile API contract.

Phase 5 added Alembic schema management, build metadata, LAN deployment
hygiene scripts, and restore-confidence tooling. The project still deliberately
does not include SaaS infrastructure: no Docker, PostgreSQL migration, cloud
object storage, Redis, Celery, customer-facing dashboard, user login/JWT auth,
billing, image processing, or printing feature work.

## Product Direction

PhotoFlow is moving from this older workflow:

```text
Camera -> Android app -> FTP server -> local desktop processing
```

Toward this workflow:

```text
Camera -> PhotoFlow Mobile -> Cloud API -> Cloud storage/database
```

This repository is the first backend service in that transition. It receives
device registrations, barcode/session creation, image uploads, and photo
metadata from PhotoFlow Mobile.

## Venue Scenario

PhotoFlow is intended for attractions and high-volume photo workflows such as:

- zoos
- aquariums
- tourist venues
- animal encounter experiences
- entry photo stations
- roaming photographer workflows

A venue may run many Android capture devices at once:

```text
Device 1: Main Gate Entry
Device 2: Panda Encounter
Device 3: Shark Tunnel
Device 4: Gift Shop Retake Station
```

Different devices may scan the same guest barcode at different points in the
guest journey. That is valid and expected.

## Core Domain Model

The core shape is:

```text
Venue -> Device -> Session -> Photo
```

### Venue

The MVP creates a default local venue:

```text
id = 1
slug = local-test-venue
setup_code = LOCAL-TEST-VENUE
```

Venue scoping matters because the same barcode value may exist at multiple
venues. Barcode summary, photo listing, and manifest endpoints require
`venue_id`.

### Device

A `Device` is a physical Android capture device. Important fields include:

- `id`
- `venue_id`
- `device_uuid`
- `display_name`
- `app_version`
- `device_model`
- `android_version`
- `station_name`
- `registered_at`

Registration is idempotent by `device_uuid`. The app should persist:

```text
device_id
venue_id
venue_slug
device_uuid
```

### Session

A `Session` row represents one device's participation in a barcode session.

Important fields:

- `id`
- `device_id`
- `session_code`
- `session_key_type`
- `display_label`
- `external_session_id`
- `notes`
- `created_at`

Important rules:

- `session_key` is the preferred API request term.
- `session_code` remains accepted as a compatibility alias.
- `session_code` is not globally unique.
- Multiple devices may create separate backend sessions with the same barcode.
- The same device should not create the same session key twice.
- Mobile should use `POST /api/v1/sessions/upsert` for normal operation.

### Photo

A `Photo` is one uploaded image record.

Important fields:

- `id`
- `photo_uid`
- `session_id`
- `device_id`
- `original_filename`
- `capture_code`
- `capture_sequence`
- `custom_label`
- `sort_order`
- `idempotency_key`
- `local_photo_id`
- `upload_source_path`
- `app_version`
- `device_model`
- `android_version`
- `station_name`
- `saved_file_path`
- `content_type`
- `uploaded_at`

`photo_id` is the internal numeric database identifier. `photo_uid` is the
stable public identifier to use for file retrieval and mobile persistence.

## Barcode Grouping

The scanned barcode is the guest/session grouping key.

Example barcode:

```text
XYZ123457
```

Multiple devices may upload photos for the same barcode:

```text
Main Gate phone:
  XYZ123457_01.jpg
  XYZ123457_02.jpg

Panda Encounter phone:
  XYZ123457_01.jpg
  XYZ123457_02.jpg
```

Those are not necessarily duplicates. They may be different photos captured at
different venue locations. The backend keeps separate internal device sessions
but aggregates by barcode for summary, manifest, and guest-facing retrieval.

Sequence collisions from different devices are reported as diagnostics, not
treated as upload errors.

## File Naming And Capture Metadata

PhotoFlow Mobile supports user-configured filenames. The backend must not
require a fixed barcode filename format.

If the app sends explicit metadata, the backend stores it:

```text
capture_code=MainGate-Guest-001
capture_sequence=1
custom_label=Optional display label
sort_order=1
```

If explicit capture metadata is omitted, the backend uses the uploaded filename
stem as `capture_code` and infers `capture_sequence` only when the filename ends
with a trailing number:

```text
XYZ123457_01.jpg -> capture_code=XYZ123457_01, capture_sequence=1
any-user-defined-name.jpg -> capture_code=any-user-defined-name
```

## API Key Guard

Protected API routes support an optional shared staging key.

Config:

```text
PHOTOFLOW_API_KEY=your-staging-secret
```

Header:

```text
X-PhotoFlow-Api-Key: your-staging-secret
```

Behavior:

- If `PHOTOFLOW_API_KEY` is blank, protected routes are open for local-only dev.
- If `PHOTOFLOW_API_KEY` is set, protected routes require the matching header.
- Admin browser access may start with `/admin?api_key=<shared staging key>`,
  which sets a short-lived HTTP-only cookie for LAN-only browsing.
- The admin cookie can also authenticate same-browser image previews through
  the existing protected `photo_uid` file endpoint.
- `GET /api/v1/health` and `GET /health` remain open for connectivity checks.
- `GET /api/v1/status` and `GET /status` require the key when
  `PHOTOFLOW_API_KEY` is set.
- `401` means the mobile app is missing the key or using the wrong key.

Implementation lives in `app/security.py` and is wired in `app/main.py`.
The temporary admin browser flow lives in `app/admin/routes.py`. Do not print
or expose the configured API key in rendered admin pages.

## Current API Workflow

### Health

```http
GET /api/v1/health
```

Expected response:

```json
{
  "status": "ok",
  "service": "PhotoFlow Cloud Intake"
}
```

### Operational Status

```http
GET /api/v1/status
GET /status
```

This is the primary LAN appliance diagnostics endpoint. It is protected by the
API-key guard when `PHOTOFLOW_API_KEY` is configured.

The response includes:

- service status
- environment
- computed `api_base_url`
- safe database URL and database existence
- upload directory path, existence, and writability
- disk total/used/free bytes
- venue/device/session/photo counts
- last device/session/photo activity timestamps
- warnings, including low disk space

Useful check from the LAN machine or another development machine:

```powershell
curl.exe -H "X-PhotoFlow-Api-Key: <shared staging key>" `
  http://192.168.20.40:8000/api/v1/status
```

### Register Device

```http
POST /api/v1/devices/register
POST /api/v1/devices/register-with-setup-code
```

Example:

```json
{
  "venue_slug": "local-test-venue",
  "device_uuid": "main-gate-phone",
  "display_name": "Main Gate Phone",
  "station_name": "Main Gate"
}
```

### Venues

```http
GET /api/v1/venues
POST /api/v1/venues
```

### Devices

```http
GET /api/v1/devices
GET /api/v1/devices/{device_id}/sessions
```

### Sessions

```http
POST /api/v1/sessions
POST /api/v1/sessions/upsert
```

Mobile should use upsert during normal capture flow:

```json
{
  "device_id": 1,
  "session_key": "XYZ123457",
  "session_key_type": "barcode",
  "display_label": "XYZ123457",
  "notes": "Optional station/session notes"
}
```

### Upload Photo

```http
POST /api/v1/photos/upload
```

Multipart form:

```text
session_key=XYZ123457
device_id=1
capture_code=MainGate-Guest-001
capture_sequence=1
custom_label=Optional display label
sort_order=1
idempotency_key=android-device-001:local-photo-001
local_photo_id=local-photo-001
upload_source_path=/device/local/path/photo.jpg
app_version=1.0.0
device_model=Pixel Tablet
android_version=15
station_name=Main Gate
file=@any-user-defined-name.jpg
```

Upload retry behavior:

- New upload returns `201`.
- Retry with the same `idempotency_key` returns `200` and the original photo.
- Retry with the same `local_photo_id` in the same device/session also returns
  `200` and the original photo, even if the idempotency key is absent.
- Retry with the same `capture_code` in the same backend session is also treated
  as an existing upload.

The backend stores files under:

```text
UPLOAD_DIR/{venue_id}/{session_code}/
```

On the dedicated LAN machine, `UPLOAD_DIR` should point outside the repo.

Upload validation added in Phase 2:

```text
MAX_UPLOAD_MB=25
ALLOWED_UPLOAD_CONTENT_TYPES=image/jpeg,image/png,image/webp
```

Validation behavior:

- uploads larger than `MAX_UPLOAD_MB` are rejected
- unsupported content types are rejected
- missing file uploads get a mobile-friendly error shape
- successful Phase 1 upload and retry behavior remains intact

Mobile-friendly upload error categories include:

```text
UPLOAD_TOO_LARGE
UNSUPPORTED_CONTENT_TYPE
MISSING_FILE
UNKNOWN_DEVICE
INVALID_SESSION_KEY
```

The backend now logs important operational events with stable event names such
as `device_registered`, `session_upserted`, `photo_upload_started`,
`photo_upload_completed`, `photo_upload_deduplicated`, `photo_upload_failed`,
`manifest_requested`, `file_retrieved`, and `api_key_auth_failed`.

### Barcode Summary

```http
GET /api/v1/sessions/by-code/{session_key}?venue_id=1
```

Returns aggregate information:

- backend session count
- participating device count
- total photo count
- first/last upload timestamps
- per-device photo counts
- sequence collisions
- sequence gaps

### Barcode Photos

```http
GET /api/v1/sessions/by-code/{session_key}/photos?venue_id=1
```

Returns all photos across all devices for that barcode within the venue.

### Barcode Manifest

```http
GET /api/v1/sessions/by-code/{session_key}/manifest?venue_id=1
```

Returns summary, devices, sequence diagnostics, and photo entries. Each photo
includes a relative `file_url` for retrieval.

### Retrieve File

```http
GET /api/v1/photos/{photo_uid}/file
```

Prefer `photo_uid` over numeric IDs for file retrieval.

## Internal Admin View

Phase 4 added a minimal read-only internal LAN admin interface for Android and
backend testing. It is server-rendered with FastAPI/Jinja2 and static CSS. It is
not a customer-facing SaaS dashboard.

Admin routes:

```text
GET /admin
GET /admin/status
GET /admin/uploads?limit=50
GET /admin/sessions?limit=50
GET /admin/sessions/{session_key}?venue_id=1
GET /admin/devices
GET /admin/devices/{device_id}
GET /admin/photos/{photo_uid}
```

When `PHOTOFLOW_API_KEY` is configured, admin access starts with:

```text
http://192.168.20.40:8000/admin?api_key=<shared staging key>
```

The admin key is stored in a short-lived HTTP-only cookie for browser
navigation. Rendered admin pages must not print or expose the configured API
key. The same cookie lets browser previews load through the existing protected
`/api/v1/photos/{photo_uid}/file` endpoint.

Use the admin pages to inspect status diagnostics, recent uploads, recent
sessions, barcode/session detail, device activity, and photo metadata. The
admin interface is intentionally read-only; do not add edit/delete actions
without an explicit future phase request.

## LAN Development Setup

The second LAN backend machine is now the primary local-network backend:

```text
Server IP: 192.168.20.40
Base URL:  http://192.168.20.40:8000/api/v1
Docs:      http://192.168.20.40:8000/docs
```

Recommended `.env` on that machine:

```text
API_HOST=0.0.0.0
API_PORT=8000
DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db
UPLOAD_DIR=C:/PhotoFlowData/uploads
LAN_IP=192.168.20.40
PHOTOFLOW_API_KEY=<shared staging key>
MIN_FREE_DISK_MB=1024
MAX_UPLOAD_MB=25
ALLOWED_UPLOAD_CONTENT_TYPES=image/jpeg,image/png,image/webp
```

Do not commit `.env`; commit only `.env.example`.

Start on the LAN backend machine:

```powershell
.\start-lan.ps1 -LanIp "192.168.20.40"
```

Run the backend queue/idempotency smoke test from a development machine:

```powershell
.\scripts\smoke-mobile-queue.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>"
```

Back up local LAN backend data:

```powershell
.\scripts\backup-local-dev.ps1
```

Verify the latest local backup:

```powershell
.\scripts\verify-local-backup.ps1
```

Dry-run old upload cleanup:

```powershell
.\scripts\cleanup-local-test-data.ps1 -OlderThanDays 14
```

Destructive cleanup requires the explicit `-Execute` flag. The cleanup script
currently removes old upload files only and intentionally skips database record
cleanup.

## Storage And Persistence

For single-machine dev, defaults are:

```text
DATABASE_URL=sqlite:///./photoflow.db
UPLOAD_DIR=uploads
```

For the second LAN backend machine, use:

```text
DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db
UPLOAD_DIR=C:/PhotoFlowData/uploads
```

This keeps useful LAN test data outside the git working tree and away from repo
cleanup/reset operations.

Phase 2 status diagnostics report upload directory existence/writability and
disk total/used/free bytes. If free disk space is below `MIN_FREE_DISK_MB`, the
status endpoint still returns `200 OK` but includes a warning.

## Schema And Deployment Hygiene

Phase 5 added Alembic for controlled schema evolution while preserving the
current SQLite LAN workflow.

Important files:

```text
alembic.ini
alembic/env.py
alembic/versions/20260505_0001_initial_schema.py
docs/SCHEMA_MIGRATIONS.md
docs/LAN_ENVIRONMENT.md
scripts/migrate-lan.ps1
scripts/deploy-lan.ps1
scripts/verify-restore-plan.ps1
PHASE_5_ACCEPTANCE_CHECKLIST.md
```

Current schema revision:

```text
20260505_0001 (head)
```

Preferred LAN migration sequence:

```powershell
.\scripts\backup-local-dev.ps1
.\scripts\migrate-lan.ps1
.\scripts\verify-local-backup.ps1
.\scripts\verify-restore-plan.ps1
```

The initial migration is intentionally safe for existing SQLite data. It can
create the current schema for an empty database and does not drop or recreate
the live LAN database.

`Base.metadata.create_all()` still runs at startup for local compatibility, but
Alembic migrations are now the preferred path for intentional schema changes.

The status/admin build metadata now includes:

```text
app_version
git_commit
git_branch
startup_time
python_version
environment
```

`start-lan.ps1` now reports LAN/admin/docs URLs, safe database URL, upload
directory, API-key guard status, git commit/branch, migration revision, and
port/stale Uvicorn warnings.

## Verification

Current automated test command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Recent known-good result after Phase 1 contract tests:

```text
92 passed
```

Health and status checks to confirm LAN readiness:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod http://192.168.20.40:8000/api/v1/health
Invoke-RestMethod `
  -Headers @{"X-PhotoFlow-Api-Key"="<shared staging key>"} `
  http://192.168.20.40:8000/api/v1/status
```

From PhotoFlow Mobile:

```text
Base URL: http://192.168.20.40:8000/api/v1
API key: same value as PHOTOFLOW_API_KEY
```

The app has already tested successfully against this second-machine backend.

The Phase 2 LAN smoke test now checks health, status diagnostics, allowed image
upload, unsupported content type rejection, idempotent retry, manifest fetch,
and file download:

```powershell
.\scripts\smoke-mobile-queue.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>"
```

## Current Non-Goals

Do not add these unless explicitly requested:

- full user authentication system
- JWT/login flows
- venue account management
- billing
- Docker
- Redis
- Celery/background workers
- S3/cloud object storage
- customer-facing frontend UI
- cloud deployment config
- image processing
- QR/barcode generation

The current API key is a lightweight LAN/staging guard, not a full production
identity system.

## Phase 3 Complete

Phase 3, Real-World LAN Simulation and Debug Visibility, is complete, pushed,
deployed to the LAN host, and validated against the dedicated backend at
`192.168.20.40`.

Phase 3 commits:

```text
751ba0ee6ebec8437b8f702915d4e4fb7bd3cd7b Add Phase 3 LAN simulation tooling
0c0a9ad Fix concurrent simulation curl arguments
2f307c1 Avoid stale default simulation sessions
```

Validated Phase 3 results:

```text
local pytest: 72 passed
LAN host pytest: 72 passed
PowerShell syntax check: OK
multi-device simulation: PASS
retry/failure simulation: PASS
30-minute long-run validation: PASS
```

Long-run LAN validation completed successfully:

```text
Cycles completed: 30
Uploads attempted: 120
Uploads succeeded: 120
Failures: 0
Final photo count: 217
Final disk free bytes: 31938654208
Result: PASS
```

Phase 3 added:

- protected `/api/v1/debug/*` JSON inspection endpoints
- upload `X-Request-ID` support and request ID lifecycle logging
- multi-device same-barcode simulation script
- retry/failure simulation script
- long-run LAN validation script
- Phase 3 pytest coverage
- Phase 3 acceptance checklist

Important Phase 3 script fixes during LAN validation:

- fixed concurrent simulation curl argument construction
- made the default multi-device simulation session key timestamped to avoid
  stale manifest counts across repeated runs

## Phase 4 Complete

Phase 4, Minimal Internal Admin View, is complete, pushed, deployed to the LAN
host, and validated against the dedicated backend at `192.168.20.40`.

Phase 4 commit:

```text
cc9754f Add Stage 4 internal admin view
```

Validated Phase 4 results:

```text
local pytest: 84 passed
/admin without auth: 401 Unauthorized
/admin with shared staging key: 200 OK
/admin/status: 200 OK
/admin/uploads: 200 OK
/admin/sessions: 200 OK
/admin/devices: 200 OK
rendered admin pages did not expose the configured API key
LAN mobile queue smoke test: PASS
```

Phase 4 added:

- read-only FastAPI/Jinja2 admin pages under `/admin`
- static admin CSS
- status, uploads, sessions, session detail, devices, device detail, and photo
  detail pages
- simple session/device lookup forms
- temporary LAN-only query-parameter admin auth with short-lived HTTP-only
  cookie
- browser preview support through the existing protected `photo_uid` file
  endpoint
- Phase 4 pytest coverage
- Phase 4 acceptance checklist
- README and mobile testing documentation updates

## Phase 5 Complete

Phase 5, Schema Management and Deployment Hygiene, is complete, pushed,
deployed to the LAN host, migrated, and validated against the dedicated backend
at `192.168.20.40`.

Phase 5 commit:

```text
ab50a1e Add Phase 5 schema and LAN deployment hygiene
```

Validated Phase 5 results:

```text
local pytest: 92 passed
LAN host pytest: 92 passed
backup-local-dev.ps1: PASS
migrate-lan.ps1: PASS
final Alembic revision: 20260505_0001 (head)
verify-local-backup.ps1: PASS
verify-restore-plan.ps1: PASS
restore verification counts: venues=1, devices=83, sessions=76, photos=233
LAN mobile queue smoke test: PASS
```

Phase 5 added:

- Alembic migration support
- safe initial SQLite baseline migration
- `scripts/migrate-lan.ps1`
- `scripts/deploy-lan.ps1`
- `scripts/verify-restore-plan.ps1`
- build/version metadata in status JSON and admin pages
- clearer `start-lan.ps1` startup diagnostics
- LAN environment documentation
- schema migration documentation
- Phase 5 pytest coverage
- Phase 5 acceptance checklist

Continue using the locked workflow:

```text
develop locally
-> commit/push
-> pull on 192.168.20.40
-> restart backend
-> test from LAN/mobile
```

Do not assume the backend is running on the main development machine.

Near-term work should focus on real Android behavior and the next product
workflow increment while preserving the Phase 1/2/3/4/5 capture, inspection,
and deployment-hygiene path:

- Continue testing PhotoFlow Mobile against `192.168.20.40`.
- Keep `MOBILE_TESTING.md` aligned with any API contract changes.
- Add tests for any mobile-driven edge cases found during LAN use.
- Use `/api/v1/status` for operational diagnostics before debugging by hand.
- Use `/api/v1/debug/*` for LAN inspection during Android and simulation tests.
- Use `/admin` for readable LAN inspection during Android/backend testing.
- Use Alembic migrations for intentional schema changes.
- Back up the LAN database before migrations or larger test sessions.
- Use restore-plan verification to confirm backups remain usable without
  touching live data.
- Keep the Phase 3 simulation scripts as regression checks before larger
  changes.
- Keep admin pages read-only and LAN/staging-only.
- Keep upload validation simple and explicit.
- Consider cloud hosting, PostgreSQL, and object storage later.

Known housekeeping:

- On the LAN host, an earlier `start-lan.ps1` tweak was saved in `stash@{0}`;
  review before applying because the committed scripts now include startup
  validation and Phase 5 diagnostics.
