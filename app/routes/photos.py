"""Photo upload endpoints."""

import logging
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Photo
from app.repositories.photo_repository import PhotoRepository
from app.schemas import PhotoResponse
from app.services.photo_upload_service import mobile_upload_error, parse_capture_metadata
from app.services.photo_upload_service import PhotoUploadService
from app.services.storage_service import get_storage_service

router = APIRouter(prefix="/photos", tags=["photos"])
logger = logging.getLogger(__name__)


@router.post("/upload", response_model=PhotoResponse, status_code=status.HTTP_201_CREATED)
async def upload_photo(
    device_id: Annotated[int, Form(...)],
    file: Annotated[UploadFile, File(...)],
    response: Response,
    session_code: Annotated[str | None, Form()] = None,
    session_key: Annotated[str | None, Form()] = None,
    capture_code: Annotated[str | None, Form()] = None,
    capture_sequence: Annotated[int | None, Form()] = None,
    custom_label: Annotated[str | None, Form()] = None,
    sort_order: Annotated[int | None, Form()] = None,
    idempotency_key: Annotated[str | None, Form()] = None,
    local_photo_id: Annotated[str | None, Form()] = None,
    upload_source_path: Annotated[str | None, Form()] = None,
    app_version: Annotated[str | None, Form()] = None,
    device_model: Annotated[str | None, Form()] = None,
    android_version: Annotated[str | None, Form()] = None,
    station_name: Annotated[str | None, Form()] = None,
    x_request_id: Annotated[str | None, Header(alias="X-Request-ID")] = None,
    db: Session = Depends(get_db),
) -> Photo:
    request_id = x_request_id or uuid4().hex
    response.headers["X-Request-ID"] = request_id
    storage_service = get_storage_service(get_settings().upload_dir)
    photo, status_code = await PhotoUploadService(db, storage_service).upload_photo(
        device_id=device_id,
        file=file,
        session_code=session_code,
        session_key=session_key,
        capture_code=capture_code,
        capture_sequence=capture_sequence,
        custom_label=custom_label,
        sort_order=sort_order,
        idempotency_key=idempotency_key,
        local_photo_id=local_photo_id,
        upload_source_path=upload_source_path,
        app_version=app_version,
        device_model=device_model,
        android_version=android_version,
        station_name=station_name,
        request_id=request_id,
    )
    response.status_code = status_code
    return photo


def get_photo_by_uid_or_id(photo_uid: str, db: Session) -> Photo | None:
    return PhotoRepository(db).get_by_uid_or_id(photo_uid)


@router.get("/{photo_uid}/file")
def get_photo_file(
    photo_uid: str,
    db: Session = Depends(get_db),
) -> FileResponse:
    photo = get_photo_by_uid_or_id(photo_uid, db)
    if not photo:
        logger.warning("Photo file requested for missing photo_uid_or_id=%s", photo_uid)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Photo {photo_uid} was not found.")

    storage_service = get_storage_service(get_settings().upload_dir)
    if not storage_service.file_exists(photo.saved_file_path):
        logger.warning(
            "Photo file missing on disk photo_id=%s photo_uid=%s saved_file_path=%s",
            photo.id,
            photo.photo_uid,
            photo.saved_file_path,
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo file was not found on disk.")

    file_path = storage_service.get_file_path(photo.saved_file_path)
    logger.info(
        "file_retrieved status_code=%s photo_id=%s photo_uid=%s device_id=%s session_id=%s path=%s",
        status.HTTP_200_OK,
        photo.id,
        photo.photo_uid,
        photo.device_id,
        photo.session_id,
        file_path,
    )
    return FileResponse(
        path=file_path,
        media_type=photo.content_type or "application/octet-stream",
        filename=photo.original_filename,
    )

