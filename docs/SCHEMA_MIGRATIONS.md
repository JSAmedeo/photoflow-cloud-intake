# Schema Migrations

PhotoFlow Cloud Intake uses Alembic for controlled schema changes starting in
Phase 5. SQLite remains the local and LAN database for now. Phase 6 adds a
`DATABASE_BACKEND=sqlite` profile value, but it does not add PostgreSQL runtime
support.

## Current Setup

Alembic files live in:

```text
alembic.ini
alembic/
  env.py
  versions/
```

`alembic/env.py` reads the same `DATABASE_URL` as the FastAPI app through
`app.config.get_settings()`, including values from `.env`.

Leave `DATABASE_BACKEND=sqlite` for local and LAN use. `DATABASE_BACKEND=postgres`
fails clearly until a future PostgreSQL migration is intentionally implemented
and tested.

The initial migration is intentionally safe for the existing LAN SQLite
database. It creates missing tables for empty databases but does not drop or
recreate existing tables.

## Apply Migrations Locally

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic heads
```

## Apply Migrations On The LAN Host

Run this on `192.168.20.40` from the repo directory:

```powershell
.\scripts\backup-local-dev.ps1
.\scripts\migrate-lan.ps1
```

The migration script shows the safe database URL/path, checks that the SQLite
file exists, shows the current revision, applies migrations, and shows the
final revision.

## Create A New Migration

After changing SQLAlchemy models:

```powershell
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"
```

Review the generated file before running it. Make sure it preserves existing
LAN data and handles SQLite limitations.

Then apply and test locally:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest -q
```

## Check Current Revision

```powershell
.\.venv\Scripts\python.exe -m alembic current
```

## What Not To Do

- Do not delete or recreate `C:\PhotoFlowData\photoflow.db`.
- Do not run destructive downgrades on the LAN database.
- Do not edit a migration after it has been applied to the LAN host unless you
  are intentionally repairing a not-yet-shared local-only revision.
- Do not commit `.env`, databases, uploads, backups, or secrets.
- Do not use migrations as a reason to move to PostgreSQL or cloud hosting in
  this phase.

Future PostgreSQL work should include migration testing, SQLite-to-PostgreSQL
data movement, index review, concurrency validation, and backup/restore
planning before changing the LAN runtime.

`Base.metadata.create_all()` still runs at startup for local compatibility, but
Alembic migrations are now the preferred path for intentional schema changes.
