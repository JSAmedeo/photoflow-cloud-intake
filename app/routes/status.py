"""Operational status endpoint for LAN development."""

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Device, Photo, Venue
from app.models import Session as PhotoSession
from app.schemas import (
    BuildMetadataResponse,
    StatusActivityResponse,
    StatusCountsResponse,
    StatusDatabaseResponse,
    StatusResponse,
    StatusStorageResponse,
)
from app.security import require_api_key
from app.services.build_info import get_build_metadata
from app.services.diagnostics import (
    get_storage_diagnostics,
    safe_database_url,
    sqlite_database_path,
)

router = APIRouter(tags=["status"])
logger = logging.getLogger(__name__)


def build_api_base_url() -> str:
    settings = get_settings()
    host = settings.lan_ip or settings.api_host
    display_host = "127.0.0.1" if host == "0.0.0.0" else host
    return f"http://{display_host}:{settings.api_port}/api/v1"


@router.get("/status", response_model=StatusResponse, dependencies=[Depends(require_api_key)])
def get_status(db: Session = Depends(get_db)) -> StatusResponse:
    settings = get_settings()
    storage = get_storage_diagnostics(settings.upload_dir, settings.min_free_disk_mb)
    database_path = sqlite_database_path(settings.database_url)
    warnings = list(storage.pop("warnings"))

    response = StatusResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.environment,
        api_base_url=build_api_base_url(),
        build=BuildMetadataResponse(**get_build_metadata()),
        database=StatusDatabaseResponse(
            database_url_safe=safe_database_url(settings.database_url),
            database_exists=database_path.exists() if database_path else False,
        ),
        storage=StatusStorageResponse(**storage),
        counts=StatusCountsResponse(
            venues=db.scalar(select(func.count(Venue.id))) or 0,
            devices=db.scalar(select(func.count(Device.id))) or 0,
            sessions=db.scalar(select(func.count(PhotoSession.id))) or 0,
            photos=db.scalar(select(func.count(Photo.id))) or 0,
        ),
        activity=StatusActivityResponse(
            last_device_registered_at=db.scalar(select(func.max(Device.registered_at))),
            last_session_created_at=db.scalar(select(func.max(PhotoSession.created_at))),
            last_photo_uploaded_at=db.scalar(select(func.max(Photo.uploaded_at))),
        ),
        warnings=warnings,
    )
    logger.info(
        "status_requested status_code=200 venues=%s devices=%s sessions=%s photos=%s warnings=%s",
        response.counts.venues,
        response.counts.devices,
        response.counts.sessions,
        response.counts.photos,
        len(response.warnings),
    )
    return response
