"""Database setup and session dependency."""

from collections.abc import Generator
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()

connect_args = {}
if settings.database_url.startswith("sqlite"):
    # SQLite needs this flag for FastAPI's threaded request handling.
    connect_args = {"check_same_thread": False}

engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_db_and_tables() -> None:
    # Import models before table creation so SQLAlchemy registers metadata.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    apply_sqlite_schema_updates()


def apply_sqlite_schema_updates() -> None:
    """Apply tiny local SQLite upgrades for this pre-migration MVP.

    This keeps existing local databases usable while the project is still too
    small for Alembic. Once PostgreSQL/cloud deployment enters the picture, this
    should be replaced by real versioned migrations.
    """
    if not settings.database_url.startswith("sqlite"):
        return

    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT OR IGNORE INTO venues (id, name, slug, created_at) "
                "VALUES (1, 'Local Test Venue', 'local-test-venue', CURRENT_TIMESTAMP)"
            )
        )

        venue_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(venues)"))
        }
        if "setup_code" not in venue_columns:
            connection.execute(text("ALTER TABLE venues ADD COLUMN setup_code VARCHAR(128)"))
        connection.execute(
            text(
                "UPDATE venues SET setup_code = 'LOCAL-TEST-VENUE' "
                "WHERE id = 1 AND setup_code IS NULL"
            )
        )

        device_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(devices)"))
        }
        if "venue_id" not in device_columns:
            connection.execute(
                text("ALTER TABLE devices ADD COLUMN venue_id INTEGER DEFAULT 1")
            )
            connection.execute(text("UPDATE devices SET venue_id = 1 WHERE venue_id IS NULL"))
        for column_name, column_type in {
            "app_version": "VARCHAR(64)",
            "device_model": "VARCHAR(128)",
            "android_version": "VARCHAR(64)",
            "station_name": "VARCHAR(128)",
        }.items():
            if column_name not in device_columns:
                connection.execute(
                    text(f"ALTER TABLE devices ADD COLUMN {column_name} {column_type}")
                )

        session_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(sessions)"))
        }
        if "session_code" not in session_columns:
            connection.execute(text("ALTER TABLE sessions ADD COLUMN session_code VARCHAR(128)"))
            connection.execute(text("UPDATE sessions SET session_code = external_session_id"))
        if "session_key_type" not in session_columns:
            connection.execute(
                text("ALTER TABLE sessions ADD COLUMN session_key_type VARCHAR(32) DEFAULT 'barcode'")
            )
            connection.execute(
                text(
                    "UPDATE sessions SET session_key_type = 'barcode' "
                    "WHERE session_key_type IS NULL"
                )
            )
        if "display_label" not in session_columns:
            connection.execute(text("ALTER TABLE sessions ADD COLUMN display_label VARCHAR(255)"))
            connection.execute(
                text("UPDATE sessions SET display_label = session_code WHERE display_label IS NULL")
            )

        photo_columns = {
            row[1] for row in connection.execute(text("PRAGMA table_info(photos)"))
        }
        if "photo_uid" not in photo_columns:
            connection.execute(text("ALTER TABLE photos ADD COLUMN photo_uid VARCHAR(64)"))
            photo_ids = connection.execute(text("SELECT id FROM photos")).scalars().all()
            for photo_id in photo_ids:
                connection.execute(
                    text("UPDATE photos SET photo_uid = :photo_uid WHERE id = :photo_id"),
                    {"photo_uid": uuid4().hex, "photo_id": photo_id},
                )
        if "capture_code" not in photo_columns:
            connection.execute(text("ALTER TABLE photos ADD COLUMN capture_code VARCHAR(128)"))
        if "capture_sequence" not in photo_columns:
            connection.execute(text("ALTER TABLE photos ADD COLUMN capture_sequence INTEGER"))
        if "custom_label" not in photo_columns:
            connection.execute(text("ALTER TABLE photos ADD COLUMN custom_label VARCHAR(255)"))
        if "sort_order" not in photo_columns:
            connection.execute(text("ALTER TABLE photos ADD COLUMN sort_order INTEGER"))
        for column_name, column_type in {
            "idempotency_key": "VARCHAR(128)",
            "local_photo_id": "VARCHAR(128)",
            "upload_source_path": "VARCHAR(1024)",
            "app_version": "VARCHAR(64)",
            "device_model": "VARCHAR(128)",
            "android_version": "VARCHAR(64)",
            "station_name": "VARCHAR(128)",
        }.items():
            if column_name not in photo_columns:
                connection.execute(
                    text(f"ALTER TABLE photos ADD COLUMN {column_name} {column_type}")
                )
