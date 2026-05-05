# PhotoFlow Mobile API Contract

Phase 1 contract for PhotoFlow Mobile LAN testing.

```text
Base URL: http://192.168.20.40:8000/api/v1
Docs:     http://192.168.20.40:8000/docs
```

When `PHOTOFLOW_API_KEY` is configured on the backend, every endpoint below except health requires:

```text
X-PhotoFlow-Api-Key: <shared staging key>
```

Preferred mobile-facing terms are `session_key`, `photo_uid`, `venue_id`, and `device_id`. `session_code` and numeric `photo_id` remain compatibility fields, but new mobile code should not prefer them.

## Android Persistence

PhotoFlow Mobile should persist these API settings and registration values:

```text
device_id
venue_id
venue_slug
device_uuid
api_base_url
api_key
```

For each successful upload, persist the returned `photo_uid` as `backend_photo_uid`.

Recommended local queue states:

```text
LOCAL_ONLY
QUEUED
UPLOADING
UPLOADED
RETRY_PENDING
FAILED_NEEDS_ATTENTION
```

Recommended local photo record fields:

```text
local_photo_id
session_key
device_id
local_file_path
original_filename
capture_code
capture_sequence
idempotency_key
upload_status
backend_photo_uid
last_attempt_at
attempt_count
last_error
```

## Error Guidance

Map API/network failures into mobile categories:

```text
401 missing/wrong API key             -> AUTH_ERROR
404 unknown setup code/venue/device   -> CONFIG_ERROR
404 unknown session for upload        -> NON_RETRYABLE_REQUEST_ERROR until session is upserted
409 duplicate plain session create    -> UPLOAD_ALREADY_EXISTS or use /sessions/upsert instead
422 missing required fields           -> NON_RETRYABLE_REQUEST_ERROR
500 unexpected server error           -> RETRYABLE_SERVER_ERROR
network timeout/DNS/Wi-Fi failure     -> RETRYABLE_NETWORK_ERROR
200 upload retry reused photo         -> UPLOAD_ALREADY_EXISTS / mark uploaded with returned photo_uid
```

Do not mark a queued photo uploaded until the server returns `201 Created` or `200 OK` with a `photo_uid`.

## GET /health

Purpose: connectivity check. This endpoint stays open even when API-key protection is configured.

Required fields: none.

Example:

```http
GET /api/v1/health
```

Response `200 OK`:

```json
{
  "status": "ok",
  "service": "PhotoFlow Cloud Intake"
}
```

Expected status codes:

```text
200 reachable
500 backend process is unhealthy
```

## GET /status

Purpose: protected operational diagnostics for LAN testing. Mobile does not
need this for the normal upload queue, but it is useful for support checks.

Response includes safe runtime profile fields:

```json
{
  "status": "ok",
  "runtime": {
    "environment": "lan",
    "storage_backend": "local",
    "database_backend": "sqlite",
    "auth_mode": "api-key"
  }
}
```

Secrets such as `PHOTOFLOW_API_KEY` are never returned.

Expected status codes:

```text
200 diagnostics returned
401 missing/wrong API key when backend is protected
```

## POST /devices/register-with-setup-code

Purpose: register this Android capture device against a venue setup code. Re-registering the same `device_uuid` returns the existing device record.

Required JSON fields:

```text
setup_code
device_uuid
```

Optional JSON fields:

```text
display_name
app_version
device_model
android_version
station_name
```

Example request:

```json
{
  "setup_code": "LOCAL-TEST-VENUE",
  "device_uuid": "android-device-001",
  "display_name": "Main Gate Phone",
  "app_version": "1.0.0",
  "device_model": "Pixel Tablet",
  "android_version": "15",
  "station_name": "Main Gate"
}
```

Response `201 Created`:

```json
{
  "device_id": 1,
  "venue_id": 1,
  "venue_slug": "local-test-venue",
  "device_uuid": "android-device-001",
  "display_name": "Main Gate Phone",
  "app_version": "1.0.0",
  "device_model": "Pixel Tablet",
  "android_version": "15",
  "station_name": "Main Gate",
  "registered_at": "2026-05-03T18:30:00Z"
}
```

Expected status codes:

```text
201 device created or existing device returned
401 missing/wrong API key
404 setup code not found
422 setup_code or device_uuid missing/invalid
500 unexpected server error
```

Android persistence: save `device_id`, `venue_id`, `venue_slug`, and `device_uuid`.

Retry behavior: safe to retry with the same `device_uuid`; the response points to the existing device and does not duplicate it.

## POST /sessions/upsert

Purpose: create or reuse the backend session for one device and one barcode/custom session key. Use this after every scan before upload.

Required JSON fields:

```text
device_id
session_key
```

Optional JSON fields:

```text
session_key_type
display_label
notes
```

Compatibility aliases:

```text
session_code
external_session_id
```

Example request:

```json
{
  "device_id": 1,
  "session_key": "XYZ123457",
  "session_key_type": "barcode",
  "display_label": "XYZ123457",
  "notes": "Optional station note"
}
```

Response `200 OK`:

```json
{
  "session_id": 1,
  "device_id": 1,
  "venue_id": 1,
  "venue_slug": "local-test-venue",
  "session_code": "XYZ123457",
  "session_key": "XYZ123457",
  "session_key_type": "barcode",
  "display_label": "XYZ123457",
  "notes": "Optional station note",
  "created_at": "2026-05-03T18:31:00Z"
}
```

Expected status codes:

```text
200 session created or existing session returned
401 missing/wrong API key
404 device_id not found
422 required fields missing/invalid
500 unexpected server error
```

Retry behavior: safe to retry. Same `device_id` + same `session_key` returns the existing backend session. Different devices may create separate backend sessions for the same barcode; manifests aggregate them by `session_key` within `venue_id`.

## POST /photos/upload

Purpose: upload one captured image to an existing device/session and make queue retries idempotent.

Content type: `multipart/form-data`.

Phase 1 mobile should always send:

```text
session_key
device_id
idempotency_key
local_photo_id
app_version
device_model
android_version
station_name
file
```

Strongly recommended fields:

```text
capture_code
capture_sequence
sort_order
upload_source_path
```

Optional fields:

```text
custom_label
```

Compatibility alias:

```text
session_code
```

Example multipart form:

```text
session_key=XYZ123457
device_id=1
idempotency_key=android-device-001:local-photo-001
local_photo_id=local-photo-001
app_version=1.0.0
device_model=Pixel Tablet
android_version=15
station_name=Main Gate
capture_code=MainGate-Guest-001
capture_sequence=1
sort_order=1
upload_source_path=/storage/emulated/0/DCIM/PhotoFlow/IMG_001.jpg
custom_label=Guest 001
file=@guest-selected-name.jpg
```

Response `201 Created` for a new upload:

```json
{
  "photo_id": 1,
  "photo_uid": "1ae35afec7bb451e885e63fa54175f81",
  "session_id": 1,
  "session_code": "XYZ123457",
  "venue_id": 1,
  "venue_slug": "local-test-venue",
  "device_id": 1,
  "original_filename": "guest-selected-name.jpg",
  "capture_code": "MainGate-Guest-001",
  "capture_sequence": 1,
  "custom_label": "Guest 001",
  "sort_order": 1,
  "idempotency_key": "android-device-001:local-photo-001",
  "local_photo_id": "local-photo-001",
  "upload_source_path": "/storage/emulated/0/DCIM/PhotoFlow/IMG_001.jpg",
  "app_version": "1.0.0",
  "device_model": "Pixel Tablet",
  "android_version": "15",
  "station_name": "Main Gate",
  "saved_file_path": "uploads/1/XYZ123457/...",
  "content_type": "image/jpeg",
  "uploaded_at": "2026-05-03T18:32:00Z"
}
```

Expected status codes:

```text
201 new photo stored
200 retry matched existing photo and returned the original record
400 invalid upload, such as non-image content type or invalid sequence
401 missing/wrong API key
404 device_id not found
404 session_key not found for this device
422 missing session_key/session_code, device_id, or file
500 unexpected server error
```

Retry/idempotency behavior:

```text
same idempotency_key in same device/session -> 200 existing photo
same local_photo_id in same device/session  -> 200 existing photo
same capture_code in same backend session   -> 200 existing photo
new upload                                  -> 201 new photo
```

Filename behavior: custom filenames are accepted. The backend does not require a barcode filename format. If explicit metadata is missing, the filename stem becomes `capture_code`; if the stem ends in `_NNN`, that trailing number is inferred as `capture_sequence`.

Sequence behavior: different devices can upload the same `capture_sequence` for the same barcode. That is not an upload error. Sequence collisions and gaps are diagnostics in the manifest.

## GET /sessions/by-code/{session_key}/manifest?venue_id={venue_id}

Purpose: retrieve the mobile barcode manifest for one `session_key` within one venue.

Required path/query fields:

```text
session_key
venue_id
```

Example:

```http
GET /api/v1/sessions/by-code/XYZ123457/manifest?venue_id=1
```

Response `200 OK`:

```json
{
  "venue_id": 1,
  "session_code": "XYZ123457",
  "session_key": "XYZ123457",
  "backend_session_count": 2,
  "device_count": 2,
  "photo_count": 2,
  "first_upload_at": "2026-05-03T18:32:00Z",
  "last_upload_at": "2026-05-03T18:33:00Z",
  "devices": [
    {
      "device_id": 1,
      "venue_id": 1,
      "venue_slug": "local-test-venue",
      "device_uuid": "android-device-001",
      "display_name": "Main Gate Phone",
      "session_id": 1,
      "session_key_type": "barcode",
      "display_label": "XYZ123457",
      "photo_count": 1,
      "first_upload_at": "2026-05-03T18:32:00Z",
      "last_upload_at": "2026-05-03T18:32:00Z"
    }
  ],
  "sequence_collisions": [
    {
      "capture_sequence": 1,
      "photo_count": 2,
      "device_ids": [1, 2]
    }
  ],
  "sequence_gaps": [],
  "photos": [
    {
      "photo_id": 1,
      "photo_uid": "1ae35afec7bb451e885e63fa54175f81",
      "session_id": 1,
      "session_code": "XYZ123457",
      "venue_id": 1,
      "venue_slug": "local-test-venue",
      "device_id": 1,
      "original_filename": "guest-selected-name.jpg",
      "capture_code": "MainGate-Guest-001",
      "capture_sequence": 1,
      "custom_label": "Guest 001",
      "sort_order": 1,
      "idempotency_key": "android-device-001:local-photo-001",
      "local_photo_id": "local-photo-001",
      "upload_source_path": "/storage/emulated/0/DCIM/PhotoFlow/IMG_001.jpg",
      "app_version": "1.0.0",
      "device_model": "Pixel Tablet",
      "android_version": "15",
      "station_name": "Main Gate",
      "content_type": "image/jpeg",
      "uploaded_at": "2026-05-03T18:32:00Z",
      "file_url": "/api/v1/photos/1ae35afec7bb451e885e63fa54175f81/file",
      "has_sequence_collision": true,
      "sequence_collision_device_ids": [1, 2]
    }
  ]
}
```

Expected status codes:

```text
200 manifest returned
401 missing/wrong API key
404 no session found for this session_key within this venue_id
422 venue_id missing/invalid
500 unexpected server error
```

Venue behavior: the same barcode at different venues does not mix. Always send `venue_id`.

## GET /photos/{photo_uid}/file

Purpose: retrieve an uploaded photo file by public `photo_uid`.

Required path fields:

```text
photo_uid
```

Example:

```http
GET /api/v1/photos/1ae35afec7bb451e885e63fa54175f81/file
```

Response `200 OK`: image bytes with the stored content type and original filename.

Expected status codes:

```text
200 file returned
401 missing/wrong API key
404 photo_uid not found
404 metadata exists but file is missing on disk
500 unexpected server error
```

Mobile guidance: use `photo_uid` from upload/manifest responses. Numeric `photo_id` may still work as a compatibility path, but should not be used by new mobile code.
