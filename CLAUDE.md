# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Project Identity

This project is **PhotoFlow Cloud Intake**, the first backend/cloud component for a larger attraction photography platform called **PhotoFlow**.

PhotoFlow Mobile is an Android application used by photographers at attractions such as zoos, aquariums, tourist venues, and encounter stations. The mobile app captures DSLR photos during guest photography sessions and uploads them to this backend.

This repository is intentionally a **local-development MVP backend foundation**, not a full SaaS platform.

## Current Architecture Goal

The old workflow was:

```text
Camera -> Android app -> FTP server -> local desktop processing
```

The new direction is:

```text
Camera -> PhotoFlow Mobile -> Cloud API -> Cloud storage/database
```

This backend is the first step in that pivot. Keep it simple, clear, and easy to migrate later.

## Tech Stack

Use the existing stack:

- Python
- FastAPI
- SQLAlchemy
- SQLite for local development
- Pydantic
- Uvicorn
- python-multipart for file uploads

Do not introduce major platform dependencies unless explicitly requested.

Avoid adding:

- authentication
- JWT
- billing
- user roles
- Docker
- Redis
- Celery
- background workers
- S3/cloud object storage
- frontend UI
- cloud deployment config

## Repository Layout

```text
app/
  main.py              FastAPI app, router wiring, startup setup
  config.py            Environment-driven settings
  database.py          SQLAlchemy engine/session setup and tiny SQLite upgrades
  models.py            Device, Session, Photo ORM models
  schemas.py           Pydantic request/response models
  routes/
    devices.py         Device registration
    sessions.py        Session creation and photo lookup
    photos.py          Photo upload
  services/
    storage.py         Local disk upload helper
  utils/               Reserved for future helpers
uploads/               Local uploaded image files
requirements.txt       Runtime dependencies
requirements-dev.txt   Editor/dev tooling
start.ps1              Windows local run script
README.md              Setup and endpoint examples
context.md             Product/domain background
```

## Domain Model

The core model is:

```text
Device -> Session -> Photo
```

But `Session` needs domain nuance:

- `Device` is a physical Android capture device.
- `Session.session_code` is the scanned guest barcode, such as `XYZ123457`.
- Multiple devices may use the same `session_code`.
- This is intentional.

Example:

```text
Phone 1 at Main Gate scans XYZ123457 and captures XYZ123457_01.jpg
Phone 2 at Panda Encounter scans XYZ123457 and captures XYZ123457_01.jpg
```

Both uploads should be accepted and grouped under barcode `XYZ123457`.

The backend still stores separate internal `Session` rows per device so provenance is preserved:

```text
session_code XYZ123457
  -> backend session 10, device 1, Main Gate photos
  -> backend session 11, device 2, Panda Encounter photos
```

Barcode-based retrieval aggregates photos across all backend sessions with that same `session_code`.

## Current API Behavior

### Health

```http
GET /api/v1/health
```

Returns basic service status.

### Register Device

```http
POST /api/v1/devices/register
POST /api/v1/devices/register-with-setup-code
```

Example:

```json
{
  "venue_id": 1,
  "device_uuid": "main-gate-phone",
  "display_name": "Main Gate Phone"
}
```

Registration is idempotent by `device_uuid`; existing devices are returned.

### List/Create Venues

```http
GET /api/v1/venues
POST /api/v1/venues
```

The app startup creates a default local venue:

```text
id = 1
slug = local-test-venue
```

### List Devices

```http
GET /api/v1/devices
```

Returns registered devices ordered by internal device ID. This is mainly useful
for local debugging and Swagger-driven testing.

### List Device Sessions

```http
GET /api/v1/devices/{device_id}/sessions
```

Returns backend sessions created by one physical device, including photo counts
and first/last upload timestamps for each device session.

### Create Session

```http
POST /api/v1/sessions
POST /api/v1/sessions/upsert
```

Example:

```json
{
  "device_id": 1,
  "session_key": "XYZ123457",
  "session_key_type": "barcode",
  "display_label": "XYZ123457",
  "notes": "Main gate capture"
}
```

Rules:

- `device_id` must exist.
- `session_key` is the preferred request field.
- `session_code` remains accepted as a compatibility alias.
- Mobile clients should use `POST /api/v1/sessions/upsert` during normal operation so
  retrying an already-created session returns the existing backend session.
- The same device should not create the same session key twice.
- Different devices may create sessions with the same session key.

### Upload Photo

```http
POST /api/v1/photos/upload
```

Multipart form fields:

```text
session_key=XYZ123457
device_id=1
capture_code=XYZ123457_01
capture_sequence=1
custom_label=Optional display label
sort_order=1
idempotency_key=android-device-001:local-photo-001
file=@XYZ123457_01.jpg
```

Rules:

- A backend session must exist for that `device_id + session_key`.
- Uploaded file content type must be `image/*` when provided.
- Filenames are user-configurable and do not need to follow a fixed barcode format.
- Optional capture, ordering, idempotency, and device audit fields may be sent when the mobile app knows canonical metadata.
- Repeating an upload with the same `idempotency_key`, or the same `capture_code` in the same backend session, returns the existing photo metadata with `200`.

```text
{session_code}_{sequence}.jpg
```

Examples:

```text
XYZ123457_01.jpg
XYZ123457_02.jpg
XYZ123457_03.jpg
```

When possible, the API infers:

```text
capture_code = XYZ123457_01
capture_sequence = 1
```

The API response exposes explicit identifiers:

```text
photo_id = internal numeric database ID
photo_uid = public stable file lookup identifier
```

If explicit capture metadata is omitted, the API stores the uploaded filename
and uses the filename stem as `capture_code`. If the filename ends in `_01`,
`_02`, etc., it also infers `capture_sequence`. `sort_order` is used for
manifest ordering when present. Duplicate `capture_code` uploads
are rejected only within the same backend session. This prevents accidental
re-upload from the same phone while allowing the same sequence number from
another device.

Uploaded files are saved locally under:

```text
uploads/{session_code}/
```

### List Photos By Barcode

```http
GET /sessions/by-code/{session_code}/photos
```

Example:

```http
GET /sessions/by-code/XYZ123457/photos?venue_id=1
```

Returns all photos across all devices/backend sessions that share the barcode
within one venue.

### Get Barcode Session Summary

```http
GET /sessions/by-code/{session_code}
```

Example:

```http
GET /sessions/by-code/XYZ123457?venue_id=1
```

Returns aggregate session information for the barcode, including backend session
count, device count, photo count, per-device upload counts, first/last upload
timestamps, and sequence collisions.

### Get Barcode Session Manifest

```http
GET /sessions/by-code/{session_code}/manifest?venue_id={venue_id}
```

Returns the summary fields plus a `photos` array. Each manifest photo includes
`photo_id`, `photo_uid`, capture metadata, device/session identifiers, upload
timestamp, and a relative `file_url` such as `/photos/{photo_uid}/file`.
Manifest photos also include `has_sequence_collision` and
`sequence_collision_device_ids` for allowed duplicate sequence numbers across
devices.

### List Photos By Internal Session ID

```http
GET /api/v1/sessions/{session_id}/photos
```

This is still available for debugging/internal use and returns photos for one backend session row.

Manifest responses include `sequence_gaps` so the app/backend can diagnose
missing capture sequence numbers without renumbering or rejecting uploads.

### Retrieve Photo File

```http
GET /api/v1/photos/{photo_uid}/file
```

Returns the uploaded local file using `FileResponse`. Use `photo_uid` from the
upload or photo listing response. Numeric photo IDs are currently accepted as a
compatibility fallback, but new API usage should prefer `photo_uid`. It returns
`404` if the photo metadata row does not exist or if the file is missing from
disk.

## Important Design Decisions

### Barcode Is The Guest Grouping Key

For user-facing and mobile-facing workflows, `session_code` is the meaningful identifier. It represents the scanned barcode attached to a guest/group/session.

### Device ID Is Still Important

Do not remove device association. It is valuable for:

- provenance
- debugging failed uploads
- identifying bad devices or stations
- future authentication
- operational reporting
- distinguishing same-sequence photos from different phones

### Internal Session ID Is Not Mobile-Friendly

The numeric `session_id` is useful for database relationships, but the Android app should primarily work with:

```text
device_id + session_code + filename
```

### Local Storage Is Temporary

The `app/services/storage.py` boundary exists so local disk storage can later be replaced with object storage. Do not spread file-writing logic throughout routes.

### SQLite Schema Updates Are Temporary

`app/database.py` contains small SQLite compatibility updates because this is an MVP. Do not expand this into a complex migration system. When the project moves closer to production/PostgreSQL, replace it with Alembic.

## Coding Guidelines

- Keep changes small and easy to reason about.
- Prefer existing FastAPI/SQLAlchemy patterns already in the project.
- Keep route logic readable.
- Add helpers only when they remove real duplication.
- Preserve Swagger/OpenAPI usability.
- Keep response models explicit.
- Keep local-development ergonomics strong on Windows.
- Avoid unrelated refactors.

## Verification

Use the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m compileall app
.\.venv\Scripts\python.exe -m isort app --check-only
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -c "from app.main import app; print(app.title)"
```

Run the app:

```powershell
.\start.ps1
```

Run the app for real Android device testing on the LAN:

```powershell
.\start-lan.ps1
```

Current LAN test URL:

```text
http://192.168.1.144:8000
```

Swagger docs:

```text
http://127.0.0.1:8000/docs
```

## Be Careful With

- Do not make `session_code` globally unique. Multiple devices may share it.
- Do not require `device_id` for barcode photo retrieval.
- Do require `venue_id` for barcode photo retrieval and summaries.
- Do require `device_id` for upload so the backend can attach provenance.
- Do not require a fixed filename format; user-defined filenames are valid.
- Do not delete local database or uploads unless explicitly asked.
- Do not add auth/cloud/deployment features unless explicitly requested.
- Keep `MOBILE_TESTING.md` updated when changing the mobile-facing contract.
