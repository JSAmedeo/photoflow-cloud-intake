# PhotoFlow Cloud Intake

Local-development MVP backend for the PhotoFlow cloud intake workflow:

Camera -> PhotoFlow Mobile -> Cloud API -> Cloud storage/database

This project intentionally starts small. It provides device registration, barcode-backed session creation, photo upload, SQLite metadata storage, and OpenAPI docs. It now has Phase 6 service/repository/storage/auth boundaries for future cloud migration, but it does not switch to cloud hosting, PostgreSQL, object storage, billing, Docker, Redis, S3, or a customer-facing frontend.

## Stack

- Python
- FastAPI
- SQLAlchemy
- SQLite for local development
- Pydantic
- Uvicorn
- python-multipart

## Project Structure

```text
app/
  main.py              FastAPI app and startup table creation
  config.py            Environment-driven settings
  database.py          SQLAlchemy engine/session setup
  models.py            Device, Session, and Photo ORM models
  schemas.py           Pydantic request/response models
  routes/              API routers by feature area
  repositories/        Simple database access boundaries
  services/            Workflow, storage, auth, status, and build services
  services/storage_service.py  Local upload storage boundary
uploads/               Local uploaded image files
scripts/               Local development utilities
requirements.txt
.env
.env.example
start.ps1
```

## Setup and Run

From PowerShell:

```powershell
.\start.ps1
```

The script creates `.venv` if needed, activates it, installs dependencies, and starts Uvicorn in reload mode.

Manual setup:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

For real Android device testing on the local network:

```powershell
.\start-lan.ps1
```

The script binds Uvicorn to `0.0.0.0`, reads `API_PORT` and optional `LAN_IP`
from `.env`, and prints the phone-ready API URL. If the machine has multiple
network adapters, you can pass the server IP explicitly:

```powershell
.\start-lan.ps1 -LanIp "192.168.1.50"
```

See [MOBILE_TESTING.md](MOBILE_TESTING.md) for the full real-device checklist.
The locked Phase 1 mobile endpoint contract is documented in
[MOBILE_API_CONTRACT.md](MOBILE_API_CONTRACT.md), with release readiness tracked
in [PHASE_1_ACCEPTANCE_CHECKLIST.md](PHASE_1_ACCEPTANCE_CHECKLIST.md).

Optional editor tooling:

```powershell
pip install -r requirements-dev.txt
```

The API runs at:

```text
http://127.0.0.1:8000
```

Swagger/OpenAPI docs are available at:

```text
http://127.0.0.1:8000/docs
```

Internal LAN admin pages are available at:

```text
http://127.0.0.1:8000/admin
```

On the dedicated LAN backend, open:

```text
http://192.168.20.40:8000/admin?api_key=<shared staging key>
```

When `PHOTOFLOW_API_KEY` is configured, the first admin request may pass
`api_key` as a temporary LAN-only query parameter. The server stores it in a
short-lived HTTP-only cookie so the rest of the admin pages can be browsed
without repeating the key in the URL. The rendered pages do not print the
configured API key. The cookie also lets same-browser image previews load
through the existing protected `photo_uid` file endpoint.

Recommended mobile/API paths are versioned under:

```text
http://127.0.0.1:8000/api/v1
```

Unversioned routes remain available during the MVP transition.

Reset local test data:

```powershell
.\scripts\reset-local-dev.ps1
```

For non-interactive local cleanup:

```powershell
.\scripts\reset-local-dev.ps1 -Force
```

Back up local SQLite metadata and uploads:

```powershell
.\scripts\backup-local-dev.ps1
```

Verify that a backup appears restorable without touching live data:

```powershell
.\scripts\verify-restore-plan.ps1
```

Schema migrations are managed with Alembic. See
[docs/SCHEMA_MIGRATIONS.md](docs/SCHEMA_MIGRATIONS.md). On the LAN host, back
up first, then run:

```powershell
.\scripts\migrate-lan.ps1
```

For LAN update hygiene on `192.168.20.40`, use:

```powershell
.\scripts\deploy-lan.ps1 -Branch main -RunTests -RunMigrations
```

The deploy script pulls the latest code, installs requirements, optionally runs
migrations/tests, and prints the manual restart command.

Inspect a local session manifest from PowerShell:

```powershell
.\scripts\inspect-session.ps1 -SessionKey MOBILEV1TEST001
```

Phase 3 LAN simulation helpers target the dedicated LAN backend by default:

```powershell
.\scripts\simulate-multi-device-uploads.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>" `
  -DeviceCount 3 `
  -PhotosPerDevice 10 `
  -SessionKey "PHASE3-SIM-001" `
  -Concurrent

.\scripts\simulate-upload-retries.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>" `
  -SessionKey "PHASE3-RETRY-001"

.\scripts\long-run-lan-validation.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>" `
  -DurationMinutes 30 `
  -IntervalSeconds 60
```

Protected debug endpoints for LAN inspection:

```text
GET /api/v1/debug/recent-uploads?limit=25
GET /api/v1/debug/recent-sessions?limit=25
GET /api/v1/debug/session/{session_key}?venue_id=1
GET /api/v1/debug/device/{device_id}
```

Read-only internal admin views for LAN inspection:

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

Use the admin pages to inspect recent uploads, barcode/session manifests,
device activity, status diagnostics, and photo metadata during Android testing.
The admin interface is intentionally read-only and exposes no edit or delete
actions.

## Configuration

Copy `.env.example` to `.env` for local settings. Defaults are mirrored in
`app/config.py`:

```text
APP_NAME=PhotoFlow Cloud Intake
ENVIRONMENT=local-dev
STORAGE_BACKEND=local
DATABASE_BACKEND=sqlite
AUTH_MODE=api-key
API_HOST=127.0.0.1
API_PORT=8000
DEFAULT_VENUE_ID=1
DATABASE_URL=sqlite:///./photoflow.db
UPLOAD_DIR=uploads
PHOTOFLOW_API_KEY=
```

The code centralizes database, upload, auth, and workflow boundaries so the MVP
can later move from SQLite/local disk/API key to PostgreSQL/object storage and
stronger auth with minimal route changes. Unsupported future values such as
`STORAGE_BACKEND=s3`, `DATABASE_BACKEND=postgres`, and `AUTH_MODE=jwt` fail
clearly at startup for now.

For the Phase 6 migration notes, see
[docs/CLOUD_READINESS.md](docs/CLOUD_READINESS.md).

For a dedicated LAN development backend, keep durable data outside the git
working tree:

```text
DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db
UPLOAD_DIR=C:/PhotoFlowData/uploads
LAN_IP=192.168.20.40
ENVIRONMENT=lan
STORAGE_BACKEND=local
DATABASE_BACKEND=sqlite
AUTH_MODE=api-key
PHOTOFLOW_API_KEY=your-staging-secret
```

Create the `C:\PhotoFlowData` folder on the server machine before the first
run. This keeps repo updates and local resets separate from useful LAN test
uploads.

`PHOTOFLOW_API_KEY` is optional for local development. When set, protected API
routes require this request header:

```text
X-PhotoFlow-Api-Key: your-staging-secret
```

`GET /api/v1/health` remains open for connectivity checks.

## Test the Endpoints

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

When `PHOTOFLOW_API_KEY` is configured, include the staging key on protected
requests:

```powershell
$headers = @{ "X-PhotoFlow-Api-Key" = "your-staging-secret" }
Invoke-RestMethod http://127.0.0.1:8000/api/v1/venues -Headers $headers
```

Register a device:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/devices/register `
  -ContentType "application/json" `
  -Body '{"venue_slug":"local-test-venue","device_uuid":"android-device-001","display_name":"PhotoFlow Mobile Test Device","app_version":"1.0.0","device_model":"Pixel Tablet","android_version":"15","station_name":"Main Gate"}'
```

For future QR/setup-code onboarding, the local default venue also supports:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/devices/register-with-setup-code `
  -ContentType "application/json" `
  -Body '{"setup_code":"LOCAL-TEST-VENUE","device_uuid":"android-device-001","display_name":"PhotoFlow Mobile Test Device"}'
```

List venues:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/venues
```

List registered devices:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/devices
```

Create a session after PhotoFlow Mobile scans a barcode. Each device may create
its own backend session for the same guest barcode:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/sessions `
  -ContentType "application/json" `
  -Body '{"device_id":1,"session_key":"XYZ123456","session_key_type":"barcode","display_label":"XYZ123456","notes":"Local MVP test"}'
```

`session_code` is still accepted for compatibility, but new clients should use
`session_key` terminology internally.

For normal mobile operation, use the idempotent session upsert endpoint instead:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/sessions/upsert `
  -ContentType "application/json" `
  -Body '{"device_id":1,"session_key":"XYZ123456","session_key_type":"barcode","display_label":"XYZ123456"}'
```

`POST /sessions/upsert` returns the existing device/session when it already
exists, which makes mobile retry flows simpler.

List sessions for one device:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/devices/1/sessions
```

PhotoFlow Mobile may upload user-defined filenames. If the filename ends in a
barcode-style sequence, the API will infer capture metadata:

```text
XYZ123456_01.jpg
XYZ123456_02.jpg
XYZ123456_03.jpg
```

Upload a photo:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/photos/upload `
  -F "session_key=XYZ123456" `
  -F "device_id=1" `
  -F "idempotency_key=android-device-001:local-photo-001" `
  -F "file=@C:\path\to\any-user-defined-name.jpg"
```

`session_code` is also accepted on uploads for compatibility.

Optional form fields can be sent when the app knows the canonical capture
metadata:

```text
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
```

If those fields are omitted, the API stores the uploaded filename and uses the
filename stem as `capture_code`. If the filename ends with `_01`, `_02`, etc.,
the API also infers `capture_sequence`. `sort_order` controls manifest ordering
when present. The API does not require `capture_code` to begin with the session
key, so venues can keep user-configured filename rules.

If a retry sends the same `idempotency_key`, the same `local_photo_id`, or the
same `capture_code` for the same backend session, the API returns the existing
photo metadata with `200` instead of storing a second copy. New uploads still
return `201`.

Successful uploads return both the internal numeric `photo_id` and a public
`photo_uid`. Use `photo_uid` when retrieving a single file:

```json
{
  "photo_id": 3,
  "photo_uid": "1ae35afec7bb451e885e63fa54175f81",
  "session_code": "XYZ123456",
  "capture_code": "any-user-defined-name"
}
```

Get a barcode session summary:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/sessions/by-code/XYZ123456?venue_id=1"
```

The summary includes total photos, participating devices, first/last upload
timestamps, and any sequence numbers that appear from more than one upload.

List photos for a session by barcode. This combines photos uploaded by all
devices that used the same barcode:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/sessions/by-code/XYZ123456/photos?venue_id=1"
```

Get a barcode session manifest with summary, devices, photos, and file URLs:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/sessions/by-code/XYZ123456/manifest?venue_id=1"
```

Manifest photo entries also include `has_sequence_collision` and
`sequence_collision_device_ids` so clients can identify allowed duplicate
sequence numbers across devices.

Manifest responses also include `sequence_gaps`. A gap means the backend saw a
range such as `1, 2, 4, 5` and reports `3` as missing. This is a diagnostic for
the mobile app/upload queue; the backend does not invent or renumber photos.

You can also list photos by the backend numeric session ID:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/sessions/1/photos
```

Retrieve one uploaded photo file:

```powershell
curl.exe -L http://127.0.0.1:8000/api/v1/photos/1ae35afec7bb451e885e63fa54175f81/file --output downloaded-photo.jpg
```

Uploaded files are saved under:

```text
uploads/{venue_id}/{session_code}/
```

The photo metadata stored for each upload includes:

- original filename
- public photo UID
- capture code, such as `XYZ123456_01`
- capture sequence, such as `1`
- custom label
- sort order
- upload timestamp
- backend session ID
- barcode session code
- venue ID
- device ID
- saved file path
- idempotency key
- local photo ID
- upload source path
- app version
- device model
- Android version
- station name
