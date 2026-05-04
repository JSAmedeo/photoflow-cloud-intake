# CLAUDE.md

Guidance for Claude Code and other coding agents when working in this
repository.

## Project Identity

This project is **PhotoFlow Cloud Intake**, the first backend/cloud component
for the PhotoFlow attraction photography platform.

PhotoFlow Mobile is an Android capture app used by photographers at venues such
as zoos, aquariums, tourist attractions, and encounter stations. The mobile app
captures DSLR photos during guest sessions and uploads them to this backend.

This repo is currently a **local/LAN development MVP backend**, not a finished
SaaS platform. The current development backend is running on a second LAN
machine at:

```text
http://192.168.20.40:8000/api/v1
```

The Android app has successfully tested against that second-machine backend.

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
- frontend UI
- cloud deployment config

The current `PHOTOFLOW_API_KEY` is a lightweight LAN/staging guard, not a full
production identity system.

## Repository Layout

```text
app/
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
    venues.py          Venue list/create endpoints
  services/
    storage.py         Local disk upload boundary
uploads/               Local uploaded image files for single-machine dev
scripts/
  backup-local-dev.ps1 SQLite/uploads backup helper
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
- Health checks stay open.
- `401` means the mobile app's API key is missing or wrong.

Implementation:

- `app/config.py` defines `api_key`.
- `app/security.py` defines `require_api_key`.
- `app/main.py` attaches the dependency to mobile/protected routers.

Do not accidentally protect health checks; mobile uses them for connectivity.

## Current API Behavior

### Health

```http
GET /api/v1/health
GET /health
```

Returns basic service status and stays open even when an API key is configured.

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
- `image/*` content type is required when content type is provided.
- Filenames are user-configurable and do not need a fixed barcode format.
- Explicit capture metadata is preferred when the app knows it.
- If capture metadata is omitted, the backend derives `capture_code` from the
  filename stem and infers trailing numeric sequence when possible.
- New upload returns `201`.
- Retry by same `idempotency_key` returns `200` and original metadata.
- Retry by same `local_photo_id` in the same device/session returns `200`.
- Duplicate `capture_code` in the same backend session is also reused.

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

Use backups before bigger testing sessions or repo updates:

```powershell
.\scripts\backup-local-dev.ps1
```

## Verification

Run tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Recent known-good result:

```text
55 passed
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

## Coding Guidelines

- Keep changes small and easy to reason about.
- Prefer existing FastAPI/SQLAlchemy patterns.
- Preserve Swagger/OpenAPI usability.
- Keep response models explicit.
- Keep Windows/LAN development ergonomic.
- Add tests for mobile contract changes.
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
- Do not delete local/LAN databases or uploads unless explicitly asked.
- Do not add cloud deployment, object storage, or full auth unless requested.

## Near-Term Development Direction

Likely next work:

- Continue PhotoFlow Mobile testing against `192.168.20.40`.
- Tighten backend behavior around real mobile queue edge cases.
- Add tests for any failures found during LAN testing.
- Keep the API contract stable before public cloud testing.
- Defer PostgreSQL/object storage/cloud hosting until LAN development proves the
  capture/upload contract.
