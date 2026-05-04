# Phase 1 Acceptance Checklist

Use this checklist to decide whether the LAN/mobile contract is stable enough for PhotoFlow Mobile testing.

## Mobile Contract

- [ ] Android can reach `GET /api/v1/health`.
- [ ] Android can register a device with `POST /api/v1/devices/register-with-setup-code`.
- [ ] Android persists returned `device_id`, `venue_id`, `venue_slug`, and `device_uuid`.
- [ ] Android persists configured `api_base_url` and `api_key`.
- [ ] Android can upsert barcode sessions with `POST /api/v1/sessions/upsert`.
- [ ] Android uses `session_key` in new code; `session_code` is compatibility-only.
- [ ] Android can upload captured photos with `POST /api/v1/photos/upload`.
- [ ] Android sends `session_key`, `device_id`, `idempotency_key`, `local_photo_id`, `app_version`, `device_model`, `android_version`, `station_name`, and `file`.
- [ ] Android saves returned `photo_uid` as `backend_photo_uid`.
- [ ] Files are retrievable by `GET /api/v1/photos/{photo_uid}/file`.

## Retry And Queue

- [ ] Android local queue states are documented: `LOCAL_ONLY`, `QUEUED`, `UPLOADING`, `UPLOADED`, `RETRY_PENDING`, `FAILED_NEEDS_ATTENTION`.
- [ ] Android local photo record fields are documented in `MOBILE_API_CONTRACT.md`.
- [ ] Retrying with the same `idempotency_key` returns `200 OK` and the original `photo_uid`.
- [ ] Retrying with the same `local_photo_id` returns `200 OK` and the original `photo_uid`.
- [ ] Retrying with the same `capture_code` in the same backend session returns `200 OK`.
- [ ] Retries do not create duplicate photo records.
- [ ] Android distinguishes auth/config/request/server/network errors using the documented guidance.

## Barcode Manifest

- [ ] Multiple devices can upload to the same barcode/session key.
- [ ] Barcode manifest returns all photos across participating devices within the requested `venue_id`.
- [ ] Same barcode at different venues stays separate.
- [ ] Manifest includes summary counts, participating devices, sequence diagnostics, and photo entries.
- [ ] Each manifest photo entry includes a relative `file_url`.
- [ ] Sequence collisions appear as diagnostics, not upload failures.
- [ ] Sequence gaps appear as diagnostics, not upload failures.

## LAN Backend

- [ ] API-key-protected routes work when `PHOTOFLOW_API_KEY` is configured.
- [ ] `GET /api/v1/health` remains open when `PHOTOFLOW_API_KEY` is configured.
- [ ] LAN backend works at `http://192.168.20.40:8000/api/v1`.
- [ ] Swagger docs are reachable at `http://192.168.20.40:8000/docs`.
- [ ] Windows firewall allows the backend on the private LAN.

## Validation

- [ ] Full pytest suite passes:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

- [ ] Smoke test script passes:

```powershell
.\scripts\smoke-mobile-queue.ps1 `
  -BaseUrl "http://192.168.20.40:8000/api/v1" `
  -ApiKey "<shared staging key>"
```

- [ ] Mobile testing notes are documented in `MOBILE_TESTING.md`.
- [ ] API contract is documented in `MOBILE_API_CONTRACT.md`.
