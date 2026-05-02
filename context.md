# PhotoFlow Cloud Intake Context

## Overview

**PhotoFlow Cloud Intake** is the first backend service for the PhotoFlow photography platform. It receives device registrations, barcode-backed photo sessions, photo uploads, and photo metadata from **PhotoFlow Mobile**, an Android capture app already in development.

The project exists because PhotoFlow is moving away from an FTP/local desktop workflow toward a cloud-first architecture.

Previous workflow:

```text
Camera -> Android app -> FTP server -> local desktop processing
```

Target workflow:

```text
Camera -> PhotoFlow Mobile -> Cloud API -> Cloud storage/database
```

This repository is deliberately scoped as a clean local-development MVP backend. It should establish the correct domain shape without becoming a full SaaS product yet.

## Venue Scenario

PhotoFlow is intended for attractions such as:

- zoos
- aquariums
- tourist venues
- animal encounter experiences
- entry photo stations
- roaming photographer workflows

A venue may run many Android capture devices at the same time.

Example:

```text
Device 1: Main Gate Entry
Device 2: Panda Encounter
Device 3: Shark Tunnel
Device 4: Gift Shop Retake Station
```

Each device may scan the same guest barcode at different points in the guest journey.

## Barcode Session Concept

The scanned barcode is the guest/session grouping key.

Example barcode:

```text
XYZ123457
```

When PhotoFlow Mobile starts a new local session, the photographer scans this barcode. Photo filenames are user-configurable in the app, so the backend must not require one fixed naming format.

Common filename examples:

```text
XYZ123457_01.jpg
XYZ123457_02.jpg
XYZ123457_03.jpg
```

The backend should treat the barcode as the common grouping identifier across devices.

## Multi-Device Same-Barcode Behavior

It is valid for multiple devices to upload photos for the same barcode.

Example:

```text
Main Gate phone:
  XYZ123457_01.jpg
  XYZ123457_02.jpg

Panda Encounter phone:
  XYZ123457_01.jpg
  XYZ123457_02.jpg
```

Those are not necessarily duplicates. They may be different photos captured at different venue locations.

The backend should combine them when retrieving photos by barcode:

```http
GET /sessions/by-code/XYZ123457/photos
```

The response includes `device_id` and internal `session_id` so same-numbered photos from different devices remain distinguishable.

## Current Data Model

### Device

A physical Android capture device.

Important fields:

- `id`
- `device_uuid`
- `display_name`
- `registered_at`

### Session

A backend row representing one device's participation in a barcode session.

Important fields:

- `id`
- `device_id`
- `session_code`
- `external_session_id`
- `notes`
- `created_at`

Important nuance:

- `session_code` is not globally unique.
- The same `session_code` may appear in multiple backend sessions for different devices.
- The same device should not create the same `session_code` twice.

### Photo

A single uploaded image record.

Important fields:

- `id`
- `session_id`
- `session_code` exposed via response property
- `device_id`
- `original_filename`
- `capture_code`
- `capture_sequence`
- `saved_file_path`
- `content_type`
- `uploaded_at`

`capture_code` is either sent explicitly by the mobile app or derived from the filename stem:

```text
XYZ123457_01.jpg -> XYZ123457_01
```

`capture_sequence` is either sent explicitly by the mobile app or inferred from a trailing number when available:

```text
XYZ123457_01.jpg -> 1
```

## Current API Workflow

### 1. Health Check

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

### 2. Register Device

```http
POST /api/v1/devices/register
POST /api/v1/devices/register-with-setup-code
```

Example body:

```json
{
  "venue_slug": "local-test-venue",
  "device_uuid": "main-gate-phone",
  "display_name": "Main Gate Phone",
  "station_name": "Main Gate"
}
```

Example response:

```json
{
  "device_id": 1,
  "venue_id": 1,
  "venue_slug": "local-test-venue",
  "device_uuid": "main-gate-phone",
  "display_name": "Main Gate Phone",
  "registered_at": "2026-04-30T02:44:35.717618"
}
```

### 3. List/Create Venues

```http
GET /api/v1/venues
POST /api/v1/venues
```

The backend creates a default local venue for MVP testing:

```text
id = 1
slug = local-test-venue
```

Venue scoping prevents two venues with the same barcode from being combined.

### 4. List Devices For Debugging

```http
GET /api/v1/devices
```

This returns the registered devices known to the local backend.

### 5. Create A Device Session For A Barcode

```http
POST /api/v1/sessions
POST /api/v1/sessions/upsert
```

Example body:

```json
{
  "device_id": 1,
  "session_key": "XYZ123457",
  "session_key_type": "barcode",
  "display_label": "XYZ123457",
  "notes": "Main gate capture"
}
```

Mobile clients should prefer `POST /api/v1/sessions/upsert` for normal capture flow.
It returns the existing device/session when the same session key has already
been created, which makes retry handling simpler.

Another device can also create a session for the same barcode:

```json
{
  "device_id": 2,
  "session_code": "XYZ123457",
  "notes": "Panda encounter capture"
}
```

### 6. List Sessions For One Device

```http
GET /api/v1/devices/1/sessions
```

This returns backend sessions created by one physical device, including photo
counts and first/last upload timestamps.

### 7. Upload Photos

```http
POST /api/v1/photos/upload
```

Multipart form:

```text
session_key=XYZ123457
device_id=1
capture_code=XYZ123457_01
capture_sequence=1
custom_label=Optional display label
sort_order=1
idempotency_key=main-gate-phone:local-photo-001
file=XYZ123457_01.jpg
```

The backend finds the matching backend session by:

```text
device_id + session_key
```

If a retry sends the same `idempotency_key`, or the same `capture_code` for the
same backend session, the backend returns the existing photo metadata with
`200` rather than storing a duplicate.

Then it stores metadata and writes the file to:

```text
uploads/1/XYZ123457/
```

The upload response includes both:

```text
photo_id = internal numeric database ID
photo_uid = public stable file lookup identifier
```

### 8. Retrieve Photos By Barcode

```http
GET /api/v1/sessions/by-code/XYZ123457/photos?venue_id=1
```

This aggregates all photos uploaded by all devices for barcode `XYZ123457`
within venue `1`.

### 9. Retrieve Barcode Session Summary

```http
GET /api/v1/sessions/by-code/XYZ123457?venue_id=1
```

This returns summary information for the barcode group:

- backend session count
- device count
- total photo count
- first upload timestamp
- last upload timestamp
- per-device photo counts
- sequence collisions, such as two devices both uploading `XYZ123457_01.jpg`

### 10. Retrieve Barcode Session Manifest

```http
GET /api/v1/sessions/by-code/XYZ123457/manifest?venue_id=1
```

This returns the summary information plus a photo list where each photo includes
its public `photo_uid` and a relative `file_url`. Each photo also includes
per-photo sequence collision metadata so clients can highlight duplicate
sequence numbers from different devices without treating them as upload errors.
The manifest also reports `sequence_gaps`, such as missing `3` when the backend
received sequence numbers `1, 2, 4, 5`.

### 11. Retrieve Photos By Internal Backend Session

```http
GET /api/v1/sessions/{session_id}/photos
```

This returns only one backend session row's photos. It is useful for debugging but is less important to the mobile app workflow.

### 12. Retrieve One Photo File

```http
GET /api/v1/photos/{photo_uid}/file
```

This returns the uploaded image bytes from local disk for one photo record. It
is the first local MVP primitive for download/gallery behavior. Prefer
`photo_uid` for file retrieval; numeric IDs are only a compatibility fallback.

## Current Non-Goals

Do not add these yet:

- authentication
- user accounts
- venue accounts
- roles/permissions
- billing
- cloud deployment
- Docker
- Redis
- Celery
- background jobs
- S3 integration
- frontend UI
- image processing
- QR/barcode generation

## Near-Term Improvements To Consider

These are reasonable next steps, but not yet implemented unless requested:

- venue model
- device station/location metadata
- upload batch endpoint
- file download or signed URL endpoint
- sequence collision reporting
- endpoint to list devices and recent activity
- simple admin/debug endpoint for local development
- Alembic migrations once schema churn increases
- PostgreSQL migration path
- object storage abstraction beyond local disk

## Development Notes

Run locally with:

```powershell
.\start.ps1
```

Run for real Android device testing on the LAN:

```powershell
.\start-lan.ps1
```

Current LAN API base URL:

```text
http://192.168.1.144:8000
```

Swagger:

```text
http://127.0.0.1:8000/docs
```

Verify Python code:

```powershell
.\.venv\Scripts\python.exe -m compileall app
.\.venv\Scripts\python.exe -m isort app --check-only
.\.venv\Scripts\python.exe -m pytest
```

The local SQLite database is:

```text
photoflow.db
```

Local uploads are stored in:

```text
uploads/
```
