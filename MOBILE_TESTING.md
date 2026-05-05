# PhotoFlow Mobile LAN Testing

Use this checklist to test PhotoFlow Cloud Intake from a real Android device running PhotoFlow Mobile.

For the locked Phase 1 endpoint contract, see [MOBILE_API_CONTRACT.md](MOBILE_API_CONTRACT.md).
For release readiness, use [PHASE_1_ACCEPTANCE_CHECKLIST.md](PHASE_1_ACCEPTANCE_CHECKLIST.md).

## LAN API Address

Development backend LAN IP:

```text
Use the IP printed by .\start-lan.ps1
```

API base URL for the Android device:

```text
http://SERVER_LAN_IP:8000/api/v1
```

For local development, `PHOTOFLOW_API_KEY` may be blank on the backend and the
app API key setting may also be blank. For LAN staging, set
`PHOTOFLOW_API_KEY` on the backend and enter the same value in PhotoFlow Mobile
Settings -> Cloud API. Protected requests then use:

```text
X-PhotoFlow-Api-Key: your-staging-secret
```

`GET /api/v1/health` remains open so the app can still test basic connectivity.

Swagger from another machine on the same Wi-Fi:

```text
http://SERVER_LAN_IP:8000/docs
```

## Start The API For Phone Testing

From PowerShell:

```powershell
.\start-lan.ps1
```

If the server has multiple network adapters, pass the intended LAN address:

```powershell
.\start-lan.ps1 -LanIp "192.168.1.50"
```

This starts Uvicorn with:

```text
--host 0.0.0.0 --port 8000
```

If the phone cannot connect, check Windows Firewall and allow Python/Uvicorn on private networks.

For a dedicated LAN backend machine, prefer durable paths outside the repo in
`.env`:

```text
DATABASE_URL=sqlite:///C:/PhotoFlowData/photoflow.db
UPLOAD_DIR=C:/PhotoFlowData/uploads
LAN_IP=192.168.1.50
PHOTOFLOW_API_KEY=your-staging-secret
```

Back up the current SQLite database and uploaded files before large testing
sessions or repo updates:

```powershell
.\scripts\backup-local-dev.ps1
```

## Mobile Contract

PhotoFlow Mobile should use this API sequence:

```text
1. Register device
2. Create barcode session
3. Upload photos
4. Fetch barcode manifest
5. Retrieve individual files if needed
```

### 1. Register Device

```http
POST /api/v1/devices/register
```

Body:

```json
{
  "venue_slug": "local-test-venue",
  "device_uuid": "android-device-001",
  "display_name": "Main Gate Phone",
  "app_version": "1.0.0",
  "device_model": "Pixel Tablet",
  "android_version": "15",
  "station_name": "Main Gate"
}
```

Future setup-code onboarding is available at:

```http
POST /api/v1/devices/register-with-setup-code
```

Local setup code:

```text
LOCAL-TEST-VENUE
```

The app should persist:

```text
device_id
venue_id
venue_slug
device_uuid
```

### 2. Upsert Session

When the photographer scans a barcode, create a device session:

```http
POST /api/v1/sessions/upsert
```

Body:

```json
{
  "device_id": 1,
  "session_key": "XYZ123457",
  "session_key_type": "barcode",
  "display_label": "XYZ123457",
  "notes": "Optional station/session notes"
}
```

`session_code` remains accepted for compatibility, but mobile app code should
use `sessionKey` terminology internally. Use upsert for normal mobile operation
so retries return the existing session instead of a duplicate-session conflict.

Different devices may create sessions with the same `session_code`. The same device should not create the same barcode session twice.

### 3. Upload Photo

PhotoFlow Mobile may upload user-defined filenames. If the app has canonical
capture metadata, it can send it explicitly:

```text
XYZ123457_01.jpg
XYZ123457_02.jpg
XYZ123457_03.jpg
```

Upload:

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

`session_code` is also accepted for compatibility. `capture_code`,
`capture_sequence`, `custom_label`, and `sort_order` are optional. If omitted,
the backend uses the uploaded filename stem as `capture_code` and infers the
sequence only when the filename ends in a trailing number such as `_01`.

`capture_code` does not need to begin with the session key. The app can preserve
venue-configured filename rules that combine barcode, sequence number, custom
fields, and separators in any order.

Retries should send the same `idempotency_key` and `local_photo_id`. A repeated
upload returns the existing photo metadata with `200`; a new upload returns
`201`. If the Android queue loses or omits the idempotency key, the backend also
uses `local_photo_id` as a same-device/session retry key.

The API response includes:

```text
photo_id
photo_uid
session_id
session_code
venue_id
device_id
capture_code
capture_sequence
custom_label
sort_order
saved_file_path
idempotency_key
local_photo_id
```

The mobile app should persist `photo_uid` for successful uploads.

### 4. Fetch Manifest

```http
GET /api/v1/sessions/by-code/XYZ123457/manifest?venue_id=1
```

The manifest returns:

```text
summary counts
participating devices
sequence gaps
sequence collisions
photo metadata
file_url for each photo
```

`sequence_gaps` is a diagnostic. If the manifest reports missing sequence `3`,
the backend is saying it received nearby sequence numbers but did not receive a
photo marked as sequence `3`.

### 5. Retrieve A File

```http
GET /api/v1/photos/{photo_uid}/file
```

Example:

```text
GET /api/v1/photos/1ae35afec7bb451e885e63fa54175f81/file
```

## First Real-Device Smoke Test

1. Connect the Android device and development PC to the same Wi-Fi.
2. Run `.\start-lan.ps1`.
3. On the Android device, verify `http://SERVER_LAN_IP:8000/api/v1/health`.
4. Register the Android device.
5. Scan or enter barcode `MOBILETEST001`.
6. Create a session for `MOBILETEST001`.
7. Capture or select a test image.
8. Upload it. A filename like `MOBILETEST001_01.jpg` is useful but no longer required.
9. Confirm upload returns `201`.
10. Confirm the response includes `photo_uid`.
11. Fetch `GET /api/v1/sessions/by-code/MOBILETEST001/manifest?venue_id=1`.
12. Open the returned `file_url`.

## Step 1: Upload Queue Smoke Test

Before testing from Android, you can verify the backend queue/idempotency
contract from PowerShell:

```powershell
.\scripts\smoke-mobile-queue.ps1
```

If the backend has `PHOTOFLOW_API_KEY` configured, pass the same key:

```powershell
.\scripts\smoke-mobile-queue.ps1 -ApiKey "your-staging-secret"
```

LAN staging example:

```powershell
.\scripts\smoke-mobile-queue.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "your-staging-secret"
```

Run it while the API is already running. It verifies:

1. `GET /health` returns `200`.
2. Device registration returns `201`.
3. Session upsert returns the active backend session.
4. First upload returns `201`.
5. Retry with the same `idempotency_key` returns `200` and the same `photo_uid`.
6. Retry with the same `local_photo_id` and no `idempotency_key` returns `200` and the same `photo_uid`.
7. Manifest photo count remains `1`.

Then repeat the same behavior from PhotoFlow Mobile:

1. Capture or select one photo.
2. Queue it as `pending`.
3. Upload it and mark it `uploaded` only after a `201` response.
4. Force retry the same local queue item with the same `idempotency_key`.
5. Confirm the API returns `200` with the same `photo_uid`.
6. Force retry the same local queue item with the same `local_photo_id`.
7. Confirm the API returns `200` with the same `photo_uid`.
8. Fetch the manifest and confirm that photo appears once.

## Step 2: Mobile API Contract Lock

Treat this as the contract PhotoFlow Mobile should use before we move to LAN
staging:

1. API base URL ends with `/api/v1`.
2. API key setting sends `X-PhotoFlow-Api-Key` when configured.
3. Device registration uses `venue_slug`, `device_uuid`, app/device metadata,
   and optional `station_name`.
4. Mobile stores `device_id`, `venue_id`, `venue_slug`, and `device_uuid`.
5. Session creation uses `POST /sessions/upsert`.
6. Mobile code uses `sessionKey`/`session_key` terminology for new work.
7. Uploads send `session_key`, `device_id`, original renamed file,
   `idempotency_key`, and `local_photo_id`.
8. Uploads preserve venue-configured filenames and do not depend on one fixed
   barcode filename pattern.
9. Mobile stores `photo_uid` from successful upload responses.
10. `201` means new upload stored; `200` means retry reused an existing upload.
11. `401` means the staging API key is missing or incorrect.
12. Manifest is fetched by `sessionKey` plus `venueId`.

## Step 3: Phase 3 LAN Simulation

Phase 3 assumes the backend runs on the dedicated LAN machine:

```text
http://192.168.20.40:8000/api/v1
```

Develop on a separate machine, commit and push changes, pull on the LAN host,
restart the backend, then run these simulations from any machine that can reach
the LAN API.

Multi-device same-barcode simulation:

```powershell
.\scripts\simulate-multi-device-uploads.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>" `
  -SetupCode "LOCAL-TEST-VENUE" `
  -DeviceCount 3 `
  -PhotosPerDevice 10 `
  -SessionKey "PHASE3-SIM-001" `
  -Concurrent
```

Retry and failure simulation:

```powershell
.\scripts\simulate-upload-retries.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>" `
  -SetupCode "LOCAL-TEST-VENUE" `
  -SessionKey "PHASE3-RETRY-001"
```

Long-run LAN validation:

```powershell
.\scripts\long-run-lan-validation.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>" `
  -SetupCode "LOCAL-TEST-VENUE" `
  -DurationMinutes 30 `
  -IntervalSeconds 60 `
  -DeviceCount 2 `
  -PhotosPerCycle 2
```

Debug endpoints are JSON-only and protected by the API-key guard:

```powershell
$headers = @{ "X-PhotoFlow-Api-Key" = "<shared staging key>" }
Invoke-RestMethod "http://192.168.20.40:8000/api/v1/debug/recent-uploads?limit=25" -Headers $headers
Invoke-RestMethod "http://192.168.20.40:8000/api/v1/debug/recent-sessions?limit=25" -Headers $headers
Invoke-RestMethod "http://192.168.20.40:8000/api/v1/debug/session/PHASE3-SIM-001?venue_id=1" -Headers $headers
Invoke-RestMethod "http://192.168.20.40:8000/api/v1/debug/device/1" -Headers $headers
```

## Step 4: Internal Admin View

Stage 4 adds a read-only LAN admin view for practical Android/backend testing.
It is not a customer-facing dashboard and does not include edit/delete actions.

When the LAN backend has `PHOTOFLOW_API_KEY` configured, start at:

```text
http://192.168.20.40:8000/admin?api_key=<shared staging key>
```

After that first request, the browser receives a short-lived HTTP-only cookie
and the rest of the admin pages work without repeating the key in the URL:

```text
http://192.168.20.40:8000/admin/status
http://192.168.20.40:8000/admin/uploads
http://192.168.20.40:8000/admin/sessions
http://192.168.20.40:8000/admin/devices
```

The same cookie allows image previews and direct file links to load through the
existing protected `photo_uid` file endpoint in that browser session.

Useful checks during mobile testing:

1. Open `/admin/status` before deeper debugging to confirm database, uploads,
   disk free space, counts, and warnings.
2. Open `/admin/uploads` after Android uploads to confirm recent photos and
   returned `photo_uid` values.
3. Open `/admin/sessions/{session_key}?venue_id=1` to validate same-barcode
   multi-device manifests, sequence collisions, and gaps.
4. Open `/admin/devices/{device_id}` to inspect one device's recent sessions
   and uploads.
5. Open `/admin/photos/{photo_uid}` to inspect one photo's metadata and direct
   file link.

## Useful Failure Cases

Expected API errors:

```text
404 session not found for device
404 device not found
422 missing session_key/session_code
400 non-image content type
409 duplicate plain session create
```

## Mobile Retry Notes

For the first real-device test, manual retry is fine.

Soon after, PhotoFlow Mobile should queue failed uploads locally and retry when the network is available. A successful upload should be marked by storing the returned `photo_uid`.

Queue/idempotency cases to verify from Android:

1. Upload a new queued photo and confirm `201`.
2. Retry the same queued photo with the same `idempotency_key` and confirm `200` with the same `photo_uid`.
3. Retry the same queued photo with the same `local_photo_id` and no `idempotency_key` and confirm `200` with the same `photo_uid`.
4. Fetch the manifest and confirm the retried local photo appears once.
