# PhotoFlow Mobile API Improvement Prompt

You are improving the Android app for PhotoFlow Mobile so it works cleanly with
PhotoFlow Cloud Intake and can later grow into the broader PhotoFlow SaaS
platform.

## Product Context

PhotoFlow Mobile captures DSLR photos during guest photography sessions at
venues such as zoos, aquariums, and attractions.

The current cloud workflow is:

```text
Camera -> PhotoFlow Mobile -> PhotoFlow Cloud Intake API -> storage/database
```

The backend is a local-development MVP. It supports device registration,
venue-scoped sessions, photo uploads, manifest retrieval, and file download.
Do not add app-side billing, user roles, SaaS admin UI, or auth yet. Keep the
mobile work focused on reliable cloud intake.

## Preserve Existing File Naming

Do not remove or weaken the existing File Naming settings.

Users must still be able to configure renamed photo filenames by selecting
fields and separator:

- Barcode
- Sequence Number
- Custom text
- User-selected separator
- User-selected extension behavior

The API does not require uploaded filenames or capture codes to follow one
fixed barcode pattern. Preserve the venue-configured filename exactly as the
app produces it.

## API Base URL

Add a configurable Cloud Intake API base URL setting.

For local LAN testing, the current development API is:

```text
http://192.168.1.144:8000/api/v1
```

The app should support debug cleartext HTTP for local testing only. Production
builds should be ready to use HTTPS.

Add an optional Cloud Intake API key setting. When non-blank, send it on Cloud
Intake requests:

```http
X-PhotoFlow-Api-Key: <configured-api-key>
```

The backend leaves health checks open, but sending the header there is also
acceptable. A `401` response means the app API key does not match the backend
staging key.

## Required Mobile Data Model

Persist these values locally:

- `venueSlug`, default for local testing: `local-test-venue`
- `venueId`, returned by registration
- `deviceUuid`, stable UUID generated once per app install/device
- `deviceId`, returned by backend registration
- `sessionKey`, the logical session key such as a scanned barcode or custom key
- `sessionKeyType`, such as `barcode`, `custom`, or `manual`
- `photoUid`, returned after each successful upload
- upload state per photo: `pending`, `uploading`, `uploaded`, `failed`
- retry count and last error for failed uploads
- `idempotencyKey` per local photo upload attempt, stable across retries

Use `sessionKey` in app code. The backend still accepts `session_code` for
compatibility, but new app code should prefer `session_key`.

## API Sequence

### 1. Register Device

Call this once on startup if no `deviceId` is stored, and also expose a manual
"test connection/register device" action in settings.

```http
POST /api/v1/devices/register
```

Body:

```json
{
  "venue_slug": "local-test-venue",
  "device_uuid": "<stable-device-uuid>",
  "display_name": "PhotoFlow Device",
  "app_version": "<app-version>",
  "device_model": "<android-device-model>",
  "android_version": "<android-version>",
  "station_name": "<optional station name>"
}
```

The backend also supports setup-code registration for future QR onboarding:

```http
POST /api/v1/devices/register-with-setup-code
```

Local setup code:

```text
LOCAL-TEST-VENUE
```

Store from response:

- `device_id`
- `venue_id`
- `venue_slug`
- `device_uuid`

### 2. Upsert Session

When a user starts a new capture session and scans or enters a session key, call:

```http
POST /api/v1/sessions/upsert
```

Body:

```json
{
  "device_id": 3,
  "session_key": "XYZ123456",
  "session_key_type": "barcode",
  "display_label": "XYZ123456"
}
```

Use upsert instead of plain create during normal mobile operation. This makes
retry safe: if the app already created the session and then retries, the API
returns the existing backend session instead of a conflict.

Store from response:

- `session_id`
- `session_key`
- `session_code`
- `venue_id`
- `device_id`

### 3. Upload Photo

After capture and local rename, enqueue the photo for upload.

```http
POST /api/v1/photos/upload
```

Multipart fields:

```text
session_key=<current session key>
device_id=<registered device id>
capture_code=<app-generated capture identifier or filename stem>
capture_sequence=<sequence number when available>
custom_label=<optional app display label>
sort_order=<preferred manifest ordering when available>
idempotency_key=<stable per-photo retry key>
local_photo_id=<app database photo id if available>
upload_source_path=<local source path if safe/useful>
app_version=<app-version>
device_model=<android-device-model>
android_version=<android-version>
station_name=<optional station name>
file=@<renamed photo file>
```

Rules:

- `session_key`, `device_id`, and `file` are required.
- `capture_code` is optional but recommended.
- `capture_sequence` is optional.
- `custom_label` is optional.
- `sort_order` is optional.
- `idempotency_key` is optional but strongly recommended.
- `capture_code` does not need to start with the barcode/session key.
- Preserve the app’s user-configured filename when uploading.
- Send the same `idempotency_key` whenever retrying the same local photo.
- Send the same `local_photo_id` whenever retrying the same local photo. The
  backend treats it as a secondary retry key within the same device/session.

Store from successful response:

- `photo_uid`
- `photo_id`
- `session_id`
- `session_code`
- `capture_code`
- `capture_sequence`
- `uploaded_at`
- `idempotency_key`
- `local_photo_id`

Mark the local photo upload state as `uploaded`.

### 4. Fetch Manifest

To verify the cloud session or show cloud-side contents:

```http
GET /api/v1/sessions/by-code/{sessionKey}/manifest?venue_id={venueId}
```

The manifest combines photos from all devices at the same venue that used the
same session key. This is intentional: one guest barcode may be photographed by
multiple venue phones.

Read `sequence_gaps` from the manifest. If it contains missing sequence values,
surface that as a diagnostic/upload-queue issue rather than renumbering photos.
For example, if the backend received `1, 2, 4, 5`, it will report missing `3`.

## Retry and Offline Behavior

Implement a local upload queue:

- New captured photos enter `pending`.
- A worker marks one photo `uploading`, attempts upload, then marks `uploaded`
  or `failed`.
- Failed uploads keep the local file path, retry count, and last error.
- Retry with backoff when network returns or user taps retry.
- Treat `POST /sessions/upsert` as safe to call before every upload batch.
- If an upload retry returns `200`, treat the returned photo metadata as the
  successful cloud record for that local photo.
- A retry with the same `local_photo_id` should also be treated as successful
  when the backend returns `200`, even if the app did not send an
  `idempotency_key`.
- `409` is still possible for duplicate plain session creation, but normal
  mobile code should use `/sessions/upsert`.
- Never delete the local photo just because upload failed.

## Expected Error Handling

Handle these statuses:

- `200` from `/health`, `/sessions/upsert`, manifest, file retrieval, or
  idempotent upload retry
- `201` from `/devices/register`, `/sessions`, `/photos/upload`
- `400` for non-image upload or invalid sequence
- `404` for missing device/session/venue
- `409` for duplicate plain session create
- `422` for missing required fields

## Definition of Done

- App can register a device against `local-test-venue`.
- App can test connection to `http://192.168.1.144:8000/api/v1/health`.
- App sends `X-PhotoFlow-Api-Key` when the Cloud API key setting is non-blank.
- App can start a session using `POST /sessions/upsert`.
- App preserves user-configured file naming.
- App uploads photos using `session_key`.
- App sends a stable `idempotency_key` per local photo retry.
- App stores returned `photo_uid`.
- App can fetch and display or log the session manifest.
- App has a basic retry queue for failed uploads.
