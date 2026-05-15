# CLAUDE.md

Guidance for Claude Code and other coding agents when working in this
repository.

## Handoff Shortcut

Read `CURRENT_STATE.md` first for the concise current commit/runtime/validation
snapshot. This file contains durable project guidance, architecture rules, and
longer context.

## Project Identity

This project is **PhotoFlow Cloud Intake**, the first backend/cloud component
for the PhotoFlow attraction photography platform.

PhotoFlow Mobile is an Android capture app used by photographers at venues such
as zoos, aquariums, tourist attractions, and encounter stations. The mobile app
captures DSLR photos during guest sessions and uploads them to this backend.

This repo is currently a **local/LAN development MVP backend**, not a finished
SaaS platform. Phases 1-5 are complete and live on the dedicated LAN
development machine at:

```text
http://192.168.20.40:8000/api/v1
```

Internal admin is available at:

```text
http://192.168.20.40:8000/admin
```

Current live Phase 5 commit:

```text
ab50a1e Add Phase 5 schema and LAN deployment hygiene
```

Current schema revision:

```text
20260505_0001 (head)
```

The Android app has successfully tested against that second-machine backend.
The LAN host is running from:

```text
C:\Projects\photoflow-cloud-intake
```

Known-good LAN validation after Phase 5:

```text
pytest: 92 passed
GET /api/v1/status: 200 OK
OpenAPI includes /api/v1/status and /status
api_base_url: http://192.168.20.40:8000/api/v1
/admin without auth: 401 Unauthorized
/admin with shared staging key: 200 OK
Alembic migration: PASS, revision 20260505_0001 (head)
backup verification: PASS
restore-plan verification: PASS
LAN mobile queue smoke test: PASS
```

## Architecture Direction

Old workflow:

```text
Camera -> Android app -> FTP server -> local desktop processing
```

Target workflow:

```text
Camera -> PhotoFlow Mobile -> Cloud API -> Cloud storage/database
```

Keep this backend simple, explicit, and easy to migrate later.

## Tech Stack

Use the existing stack:

- Python
- FastAPI
- SQLAlchemy
- SQLite for local and LAN development
- Pydantic
- Pydantic Settings
- Uvicorn
- python-multipart
- PowerShell scripts for Windows development

Do not introduce major platform dependencies unless explicitly requested.

Avoid adding:

- full authentication/login systems
- JWT flows
- billing
- user roles
- Docker
- Redis
- Celery/background workers
- S3/cloud object storage
- customer-facing frontend UI
- cloud deployment config
- image processing
- printing features

The current `PHOTOFLOW_API_KEY` is a lightweight LAN/staging guard, not a full
production identity system.

## Repository Layout

```text
app/
  admin/               Internal read-only LAN admin pages, templates, static CSS
  main.py              FastAPI app, router wiring, API-key dependencies
  config.py            Environment-driven settings
  database.py          SQLAlchemy engine/session setup and tiny SQLite upgrades
  models.py            Venue, Device, Session, Photo ORM models
  schemas.py           Pydantic request/response models
  security.py          Optional shared API-key guard
  routes/
    devices.py         Device registration and device session listing
    sessions.py        Session creation/upsert and barcode aggregation
    photos.py          Photo upload and file retrieval
    status.py          LAN operational diagnostics
    venues.py          Venue list/create endpoints
  services/
    build_info.py      Build/version metadata for status and admin views
    diagnostics.py     Storage/database/status diagnostics helpers
    storage.py         Local disk upload boundary
alembic/               Alembic migration environment and versions
docs/
  LAN_ENVIRONMENT.md
  SCHEMA_MIGRATIONS.md
uploads/               Local uploaded image files for single-machine dev
scripts/
  backup-local-dev.ps1 SQLite/uploads backup helper
  cleanup-local-test-data.ps1 Safe dry-run cleanup helper for old uploads
  deploy-lan.ps1       LAN host pull/install/test/migration helper
  migrate-lan.ps1      Safe Alembic migration helper for the LAN host
  verify-local-backup.ps1 Backup verification helper
  verify-restore-plan.ps1 Non-destructive restore confidence helper
  reset-local-dev.ps1  Local destructive reset helper
  smoke-mobile-queue.ps1 LAN/mobile queue contract smoke test
requirements.txt
requirements-dev.txt
.env.example
start.ps1
start-lan.ps1
README.md
MOBILE_TESTING.md
context.md
PHASE_4_ACCEPTANCE_CHECKLIST.md
PHASE_5_ACCEPTANCE_CHECKLIST.md
```

`.env` is intentionally ignored and must not be committed.

## Domain Model

The core relationship is:

```text
Venue -> Device -> Session -> Photo
```

Important nuance:

- `Venue` scopes barcodes so different venues do not collide.
- `Device` is a physical Android capture device.
- `Session.session_code` is the scanned guest barcode.
- Multiple devices may create sessions with the same `session_code`.
- That is intentional.
- Barcode retrieval aggregates across those internal device sessions.

Example:

```text
Phone 1 at Main Gate scans XYZ123457 and captures XYZ123457_01.jpg
Phone 2 at Panda Encounter scans XYZ123457 and captures XYZ123457_01.jpg
```

Both uploads are valid. They are grouped under barcode `XYZ123457`, but
provenance is preserved by `device_id` and internal `session_id`.

## API Key Behavior

Protected routes use an optional shared staging key:

```text
PHOTOFLOW_API_KEY=your-staging-secret
X-PhotoFlow-Api-Key: your-staging-secret
```

Rules:

- Blank `PHOTOFLOW_API_KEY` means protected routes are open for local-only dev.
- Non-blank `PHOTOFLOW_API_KEY` requires the matching request header.
- Admin browser access may start with `/admin?api_key=<shared staging key>`,
  which sets a short-lived HTTP-only cookie for LAN-only browsing.
- The admin cookie can also authenticate same-browser image previews through
  the existing protected `photo_uid` file endpoint.
- Health checks stay open.
- Status endpoints are protected when the API key is configured.
- `401` means the mobile app's API key is missing or wrong.

Implementation:

- `app/config.py` defines `api_key`.
- `app/security.py` defines `require_api_key`.
- `app/admin/routes.py` defines the temporary admin cookie flow.
- `app/main.py` attaches the dependency to mobile/protected routers and mounts
  the internal admin routes/static files.

Do not accidentally protect health checks; mobile uses them for connectivity.
Do not print or expose the configured API key in rendered admin pages.

## Current API Behavior

### Health

```http
GET /api/v1/health
GET /health
```

Returns basic service status and stays open even when an API key is configured.

### Operational Status

```http
GET /api/v1/status
GET /status
```

Returns LAN appliance diagnostics and is protected by the API-key guard when
`PHOTOFLOW_API_KEY` is configured.

The response includes:

- service status and environment
- `api_base_url`
- safe database URL and database existence
- upload directory path, existence, and writability
- disk total/used/free bytes
- venue/device/session/photo counts
- last device/session/photo activity timestamps
- build metadata: app version, git commit, git branch, startup time, Python
  version
- warning messages, including low disk space

Relevant config:

```text
MIN_FREE_DISK_MB=1024
APP_VERSION=0.5.0-lan
```

### Venues

```http
GET /api/v1/venues
POST /api/v1/venues
```

The app startup creates a default local venue:

```text
id = 1
slug = local-test-venue
setup_code = LOCAL-TEST-VENUE
```

### Register Device

```http
POST /api/v1/devices/register
POST /api/v1/devices/register-with-setup-code
```

Registration is idempotent by `device_uuid`. Mobile should store:

```text
device_id
venue_id
venue_slug
device_uuid
```

Device metadata may include:

```text
display_name
app_version
device_model
android_version
station_name
```

### Sessions

```http
POST /api/v1/sessions
POST /api/v1/sessions/upsert
```

Mobile should use `POST /api/v1/sessions/upsert` during normal capture flow.
It returns the existing device/session if the same device retries the same
barcode.

Use `session_key` in new mobile/API work. `session_code` remains accepted for
compatibility.

### Upload Photo

```http
POST /api/v1/photos/upload
```

Multipart form fields:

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

Rules:

- A backend session must exist for `device_id + session_key`.
- Content type must be one of `ALLOWED_UPLOAD_CONTENT_TYPES`.
- Upload size must be at or below `MAX_UPLOAD_MB`.
- Filenames are user-configurable and do not need a fixed barcode format.
- Explicit capture metadata is preferred when the app knows it.
- If capture metadata is omitted, the backend derives `capture_code` from the
  filename stem and infers trailing numeric sequence when possible.
- New upload returns `201`.
- Retry by same `idempotency_key` returns `200` and original metadata.
- Retry by same `local_photo_id` in the same device/session returns `200`.
- Duplicate `capture_code` in the same backend session is also reused.

Phase 2 upload validation defaults:

```text
MAX_UPLOAD_MB=25
ALLOWED_UPLOAD_CONTENT_TYPES=image/jpeg,image/png,image/webp
```

Mobile-friendly upload error categories:

```text
UPLOAD_TOO_LARGE
UNSUPPORTED_CONTENT_TYPE
MISSING_FILE
UNKNOWN_DEVICE
INVALID_SESSION_KEY
```

The API returns both:

```text
photo_id = internal numeric ID
photo_uid = public stable file lookup ID
```

New clients should prefer `photo_uid`.

### Barcode Aggregation

```http
GET /api/v1/sessions/by-code/{session_key}?venue_id=1
GET /api/v1/sessions/by-code/{session_key}/photos?venue_id=1
GET /api/v1/sessions/by-code/{session_key}/manifest?venue_id=1
```

These aggregate across all devices that used the same barcode in one venue.
Summary/manifest data includes device counts, photo counts, first/last upload
times, sequence collisions, and sequence gaps.

Sequence collisions from different devices are expected diagnostics, not upload
failures.

### Retrieve File

```http
GET /api/v1/photos/{photo_uid}/file
```

Returns local image bytes using `FileResponse`. Numeric photo IDs may still work
as compatibility fallback, but new usage should prefer `photo_uid`.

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

## LAN Development State

The dedicated LAN backend machine is:

```text
IP:       192.168.20.40
API:      http://192.168.20.40:8000/api/v1
Swagger:  http://192.168.20.40:8000/docs
```

Recommended `.env` on that machine:

```text
API_HOST=0.0.0.0
API_PORT=8000
DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db
UPLOAD_DIR=C:/PhotoFlowData/uploads
LAN_IP=192.168.20.40
PHOTOFLOW_API_KEY=<shared staging key>
```

Start server on the LAN backend machine:

```powershell
.\start-lan.ps1 -LanIp "192.168.20.40"
```

PhotoFlow Mobile should use:

```text
Base URL: http://192.168.20.40:8000/api/v1
API key: same value as PHOTOFLOW_API_KEY
```

The app has already tested successfully against this target.

Status check:

```powershell
curl.exe -H "X-PhotoFlow-Api-Key: <shared staging key>" `
  http://192.168.20.40:8000/api/v1/status
```

## Storage

Single-machine defaults:

```text
DATABASE_URL=sqlite:///./photoflow.db
UPLOAD_DIR=uploads
```

Dedicated LAN backend machine:

```text
DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db
UPLOAD_DIR=C:/PhotoFlowData/uploads
```

Keep LAN test data outside the git working tree.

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

Use backups before bigger testing sessions or repo updates:

```powershell
.\scripts\backup-local-dev.ps1
```

Verify latest backup:

```powershell
.\scripts\verify-local-backup.ps1
```

Dry-run cleanup of old upload files:

```powershell
.\scripts\cleanup-local-test-data.ps1 -OlderThanDays 14
```

Destructive cleanup requires `-Execute`. The cleanup script currently skips
database record cleanup and removes old upload files only.

## Verification

Run tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Recent known-good result:

```text
92 passed
```

Run mobile queue smoke test:

```powershell
.\scripts\smoke-mobile-queue.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>"
```

Health checks:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod http://192.168.20.40:8000/api/v1/health
```

Operational status check:

```powershell
Invoke-RestMethod `
  -Headers @{"X-PhotoFlow-Api-Key"="<shared staging key>"} `
  http://192.168.20.40:8000/api/v1/status
```

The smoke script now checks health, status diagnostics, allowed upload,
unsupported content type rejection, idempotent retries, manifest fetch, and file
download.

## Coding Guidelines

- Keep changes small and easy to reason about.
- Prefer existing FastAPI/SQLAlchemy patterns.
- Preserve Swagger/OpenAPI usability.
- Keep response models explicit.
- Keep Windows/LAN development ergonomic.
- Add tests for mobile contract changes.
- Keep operational scripts safe by default; destructive actions need explicit
  flags.
- Keep `README.md`, `MOBILE_TESTING.md`, `context.md`, and this file aligned
  when the mobile-facing contract changes.
- Do not commit `.env`, secrets, databases, uploads, or backups.

## Be Careful With

- Do not make `session_code` globally unique.
- Do not require a fixed filename format.
- Do not remove `device_id` provenance from uploads.
- Do not require `device_id` for barcode-level retrieval.
- Do require `venue_id` for barcode-level retrieval.
- Do not protect health checks with the API key.
- Do not remove API-key protection from status endpoints when
  `PHOTOFLOW_API_KEY` is configured.
- Do not delete local/LAN databases or uploads unless explicitly asked.
- Do not add cloud deployment, object storage, or full auth unless requested.
- Do not weaken upload validation or retry/idempotency behavior.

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

Likely next work:

- Continue PhotoFlow Mobile testing against `192.168.20.40`.
- Tighten backend behavior around real mobile queue edge cases.
- Add tests for any failures found during LAN testing.
- Use `/api/v1/status` and the smoke script for first-pass diagnostics before
  deeper debugging.
- Use `/api/v1/debug/*` for JSON inspection during Android and simulation tests.
- Use `/admin` for readable LAN inspection during Android/backend testing.
- Use Alembic migrations for intentional schema changes.
- Back up the LAN database before migrations or larger test sessions.
- Use restore-plan verification to confirm backups remain usable without
  touching live data.
- Keep the Phase 3 simulation scripts as regression checks before larger
  changes.
- Keep admin pages read-only and LAN/staging-only.
- Keep the API contract stable before public cloud testing.
- Defer PostgreSQL/object storage/cloud hosting until LAN development proves the
  capture/upload contract.

Known housekeeping:

- On the LAN host, an earlier `start-lan.ps1` tweak was saved in `stash@{0}`;
  review before applying because the committed scripts now include startup
  validation and Phase 5 diagnostics.
