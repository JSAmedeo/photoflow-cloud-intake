# PhotoFlow Cloud Intake Context

## Current Status

PhotoFlow Cloud Intake is the local/LAN development backend for the PhotoFlow
Mobile capture workflow. As of the latest handoff, the backend has been cloned
and run successfully on the second LAN development machine:

```text
LAN backend machine: 192.168.20.40
Mobile API base URL: http://192.168.20.40:8000/api/v1
```

The Android app has successfully tested against that second-machine backend.
This is now the preferred backend target for the bulk of remaining local network
development. Public testing and deployment are still future cloud-hosting work.

The repo is intended to stay lightweight for now: FastAPI, SQLite, local disk
uploads, Windows-friendly scripts, and a narrow mobile API contract.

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
- `GET /api/v1/health` and `GET /health` remain open for connectivity checks.
- `401` means the mobile app is missing the key or using the wrong key.

Implementation lives in `app/security.py` and is wired in `app/main.py`.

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

## Verification

Current automated test command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Recent known-good result after Phase 1 contract tests:

```text
55 passed
```

Health checks to confirm LAN readiness:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod http://192.168.20.40:8000/api/v1/health
```

From PhotoFlow Mobile:

```text
Base URL: http://192.168.20.40:8000/api/v1
API key: same value as PHOTOFLOW_API_KEY
```

The app has already tested successfully against this second-machine backend.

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
- frontend UI
- cloud deployment config
- image processing
- QR/barcode generation

The current API key is a lightweight LAN/staging guard, not a full production
identity system.

## Reasonable Next Steps

Likely next development work should focus on the mobile/backend contract and LAN
stability:

- Continue testing PhotoFlow Mobile against `192.168.20.40`.
- Keep `MOBILE_TESTING.md` aligned with any API contract changes.
- Add tests for any mobile-driven edge cases found during LAN use.
- Improve operational/debug endpoints only if they directly help development.
- Consider Alembic only once schema churn becomes painful.
- Consider cloud hosting, PostgreSQL, and object storage later.
