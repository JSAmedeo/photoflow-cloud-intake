# PhotoFlow Mobile LAN Testing

Use this checklist to test PhotoFlow Cloud Intake from a real Android device running PhotoFlow Mobile.

## LAN API Address

Development machine LAN IP:

```text
192.168.1.144
```

API base URL for the Android device:

```text
http://192.168.1.144:8000/api/v1
```

Swagger from another machine on the same Wi-Fi:

```text
http://192.168.1.144:8000/docs
```

## Start The API For Phone Testing

From PowerShell:

```powershell
.\start-lan.ps1
```

This starts Uvicorn with:

```text
--host 0.0.0.0 --port 8000
```

If the phone cannot connect, check Windows Firewall and allow Python/Uvicorn on private networks.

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

Retries should send the same `idempotency_key`. A repeated upload returns the
existing photo metadata with `200`; a new upload returns `201`.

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
3. On the Android device, verify `http://192.168.1.144:8000/api/v1/health`.
4. Register the Android device.
5. Scan or enter barcode `MOBILETEST001`.
6. Create a session for `MOBILETEST001`.
7. Capture or select a test image.
8. Upload it. A filename like `MOBILETEST001_01.jpg` is useful but no longer required.
9. Confirm upload returns `201`.
10. Confirm the response includes `photo_uid`.
11. Fetch `GET /api/v1/sessions/by-code/MOBILETEST001/manifest?venue_id=1`.
12. Open the returned `file_url`.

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
