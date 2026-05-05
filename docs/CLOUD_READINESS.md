# PhotoFlow Cloud Readiness

Phase 6 prepares the LAN backend for future cloud migration without changing
the current runtime. The working deployment remains SQLite plus local disk on
the dedicated LAN machine at `192.168.20.40`.

## Current LAN architecture

PhotoFlow Mobile talks to FastAPI at `http://192.168.20.40:8000/api/v1`.
Routes delegate core work to services, services use repositories for database
access, and storage/auth are behind small boundaries. The current concrete
runtime is:

```text
FastAPI -> services -> repositories/storage/auth -> SQLite/local disk/API key
```

## What remains local

- SQLite remains the database.
- Uploads remain on local disk under `UPLOAD_DIR/{venue_id}/{session_key}/`.
- The admin view remains an internal LAN testing tool.
- API-key auth remains the only guard.
- Alembic remains the schema migration path.

## What can move to cloud later

- SQLite can be replaced by PostgreSQL behind the repository layer.
- Local disk storage can be replaced by object storage behind `StorageService`.
- The API-key guard can be replaced by stronger auth behind `ApiKeyAuthService`.
- Environment profiles can grow into staging/production deployment settings.

## Storage abstraction

`app/services/storage_service.py` defines `StorageService` and the current
`LocalDiskStorageService`. Routes and manifest generation should ask the
storage service to save files, resolve file paths, check existence, and build
file URLs.

Future target: `ObjectStorageService`. It should preserve the mobile-facing
`file_url` contract while storing bytes in object storage.

## Repository layer

Repositories live under `app/repositories/` and keep common SQLAlchemy access
out of route handlers. They are intentionally small wrappers, not a heavy
domain framework.

Core repositories:

- `VenueRepository`
- `DeviceRepository`
- `SessionRepository`
- `PhotoRepository`

## Service layer

Services live under `app/services/` and coordinate workflows that cross
database, storage, auth, logging, and business rules.

Core services:

- `DeviceService`
- `SessionService`
- `PhotoUploadService`
- `ManifestService`
- `StatusService`
- `ApiKeyAuthService`

`PhotoUploadService` owns upload validation, device/session lookup,
idempotency, local file save, photo metadata creation, and lifecycle logging.

## Future PostgreSQL migration notes

Expected concerns before switching:

- Add a PostgreSQL connection string setting without breaking SQLite LAN use.
- Use a managed database for cloud environments.
- Test Alembic migrations against PostgreSQL before production use.
- Plan SQLite-to-PostgreSQL data migration for venues, devices, sessions, and
  photos.
- Review indexes for barcode manifest queries, idempotency lookups, and
  photo UID retrieval.
- Recheck concurrency behavior under simultaneous mobile uploads.
- Define backup, restore, and point-in-time recovery expectations.

Do not enable `DATABASE_BACKEND=postgres` until the runtime implementation and
migration plan exist.

## Future object storage notes

Current local disk behavior:

```text
UPLOAD_DIR/{venue_id}/{session_key}/{uuid}_{original_filename}
```

Suggested future object key shape:

```text
venues/{venue_id}/sessions/{session_key}/photos/{photo_uid}/{original_filename}
```

Future object storage should consider:

- Signed download URLs, while preserving `/api/v1/photos/{photo_uid}/file` as
  the stable mobile/admin retrieval path.
- Retention and lifecycle rules for venue/session data.
- `file_url` compatibility in manifests.
- Thumbnail generation as a later feature, not part of Phase 6.
- Admin preview compatibility through the existing protected file endpoint.

Do not enable `STORAGE_BACKEND=s3` or any object storage backend until the
implementation exists.

## Future auth notes

`AUTH_MODE=api-key` remains the only supported mode. Future auth can add user,
device, or venue identity behind the auth service, but Phase 6 does not add
JWT, login, users, or roles.

Do not enable `AUTH_MODE=jwt` until a full auth design is implemented.

## Future deployment notes

The locked workflow remains:

```text
develop locally
-> commit/push
-> pull on 192.168.20.40
-> run migrations if needed
-> restart backend
-> test from LAN/mobile
```

Cloud deployment should come later, after PostgreSQL, object storage, auth,
backup/restore, and environment-specific operational checks are designed and
tested.

