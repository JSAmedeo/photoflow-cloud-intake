"""Operational status workflow."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Device, Photo, Venue
from app.models import Session as PhotoSession
from app.schemas import (
    BuildMetadataResponse,
    RuntimeProfileResponse,
    StatusActivityResponse,
    StatusCountsResponse,
    StatusDatabaseResponse,
    StatusResponse,
    StatusStorageResponse,
)
from app.services.build_info import get_build_metadata
from app.services.diagnostics import get_storage_diagnostics, safe_database_url, sqlite_database_path


def build_api_base_url() -> str:
    settings = get_settings()
    host = settings.lan_ip or settings.api_host
    display_host = "127.0.0.1" if host == "0.0.0.0" else host
    return f"http://{display_host}:{settings.api_port}/api/v1"


class StatusService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_status(self) -> StatusResponse:
        settings = get_settings()
        storage = get_storage_diagnostics(settings.upload_dir, settings.min_free_disk_mb)
        database_path = sqlite_database_path(settings.database_url)
        warnings = list(storage.pop("warnings"))
        runtime = RuntimeProfileResponse(
            environment=settings.environment,
            storage_backend=settings.storage_backend,
            database_backend=settings.database_backend,
            auth_mode=settings.auth_mode,
        )

        return StatusResponse(
            status="ok",
            service=settings.app_name,
            environment=settings.environment,
            runtime=runtime,
            api_base_url=build_api_base_url(),
            build=BuildMetadataResponse(**get_build_metadata()),
            database=StatusDatabaseResponse(
                database_url_safe=safe_database_url(settings.database_url),
                database_exists=database_path.exists() if database_path else False,
            ),
            storage=StatusStorageResponse(**storage),
            counts=StatusCountsResponse(
                venues=self.db.scalar(select(func.count(Venue.id))) or 0,
                devices=self.db.scalar(select(func.count(Device.id))) or 0,
                sessions=self.db.scalar(select(func.count(PhotoSession.id))) or 0,
                photos=self.db.scalar(select(func.count(Photo.id))) or 0,
            ),
            activity=StatusActivityResponse(
                last_device_registered_at=self.db.scalar(select(func.max(Device.registered_at))),
                last_session_created_at=self.db.scalar(select(func.max(PhotoSession.created_at))),
                last_photo_uploaded_at=self.db.scalar(select(func.max(Photo.uploaded_at))),
            ),
            warnings=warnings,
        )

