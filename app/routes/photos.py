"""Photo upload endpoints."""

import logging
import re
from pathlib import Path
from typing import Annotated

from fastapi import (APIRouter, Depends, File, Form, HTTPException, Response,
                     UploadFile, status)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Device, Photo
from app.models import Session as PhotoSession
from app.schemas import PhotoResponse
from app.services.storage import get_storage_service

router = APIRouter(prefix="/photos", tags=["photos"])
CAPTURE_FILENAME_PATTERN = re.compile(r"^(?P<session_code>.+)_(?P<sequence>\d+)$")
logger = logging.getLogger(__name__)


def parse_capture_metadata(filename: str) -> tuple[str | None, int | None]:
    stem = Path(filename).stem
    match = CAPTURE_FILENAME_PATTERN.match(stem)
    if not match:
        return None, None

    return stem, int(match.group("sequence"))


def find_existing_photo_for_retry(
    db: Session,
    session_id: int,
    device_id: int,
    idempotency_key: str | None,
    local_photo_id: str | None,
) -> Photo | None:
    if idempotency_key:
        existing_by_idempotency_key = db.scalar(
            select(Photo).where(
                Photo.session_id == session_id,
                Photo.device_id == device_id,
                Photo.idempotency_key == idempotency_key,
            )
        )
        if existing_by_idempotency_key:
            logger.info(
                "Upload retry reused photo_id=%s idempotency_key=%s",
                existing_by_idempotency_key.id,
                idempotency_key,
            )
            return existing_by_idempotency_key

    if local_photo_id:
        existing_by_local_photo_id = db.scalar(
            select(Photo).where(
                Photo.session_id == session_id,
                Photo.device_id == device_id,
                Photo.local_photo_id == local_photo_id,
            )
        )
        if existing_by_local_photo_id:
            logger.info(
                "Upload retry reused photo_id=%s local_photo_id=%s",
                existing_by_local_photo_id.id,
                local_photo_id,
            )
            return existing_by_local_photo_id

    return None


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
    db: Session = Depends(get_db),
) -> Photo:
    resolved_session_code = session_key or session_code
    if not resolved_session_code:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either session_key or session_code is required.",
        )

    device = db.get(Device, device_id)
    if not device:
        logger.warning(
            "Upload rejected: device not found device_id=%s session_code=%s filename=%s",
            device_id,
            resolved_session_code,
            file.filename,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} was not found.",
        )

    session = db.scalar(
        select(PhotoSession).where(
            PhotoSession.device_id == device_id,
            PhotoSession.session_code == resolved_session_code,
        )
    )
    if not session:
        logger.warning(
            "Upload rejected: session not found device_id=%s session_code=%s filename=%s",
            device_id,
            resolved_session_code,
            file.filename,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {resolved_session_code} was not found for device {device_id}.",
        )

    if file.content_type and not file.content_type.startswith("image/"):
        logger.warning(
            "Upload rejected: invalid content_type=%s device_id=%s session_code=%s filename=%s",
            file.content_type,
            device_id,
            resolved_session_code,
            file.filename,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only image uploads are accepted.",
        )

    original_filename = file.filename or "upload.bin"
    inferred_capture_code, inferred_capture_sequence = parse_capture_metadata(original_filename)
    resolved_capture_code = capture_code or inferred_capture_code or Path(original_filename).stem
    resolved_capture_sequence = capture_sequence or inferred_capture_sequence
    resolved_sort_order = sort_order or resolved_capture_sequence

    existing_retry_photo = find_existing_photo_for_retry(
        db,
        session.id,
        device_id,
        idempotency_key,
        local_photo_id,
    )
    if existing_retry_photo:
        response.status_code = status.HTTP_200_OK
        return existing_retry_photo

    if resolved_capture_sequence is not None and resolved_capture_sequence < 1:
        logger.warning(
            "Upload rejected: invalid sequence device_id=%s session_code=%s sequence=%s",
            device_id,
            resolved_session_code,
            resolved_capture_sequence,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Capture sequence must be greater than zero.",
        )

    duplicate = db.scalar(
        select(Photo).where(
            Photo.session_id == session.id,
            Photo.capture_code == resolved_capture_code,
        )
    )
    if duplicate:
        logger.info(
            "Upload retry reused duplicate photo_id=%s session_id=%s capture_code=%s",
            duplicate.id,
            session.id,
            resolved_capture_code,
        )
        response.status_code = status.HTTP_200_OK
        return duplicate

    settings = get_settings()
    storage_service = get_storage_service(settings.upload_dir)
    saved_path = await storage_service.save_upload(
        file,
        device.venue_id,
        resolved_session_code,
    )

    photo = Photo(
        session_id=session.id,
        device_id=device_id,
        original_filename=original_filename,
        capture_code=resolved_capture_code,
        capture_sequence=resolved_capture_sequence,
        custom_label=custom_label,
        sort_order=resolved_sort_order,
        idempotency_key=idempotency_key,
        local_photo_id=local_photo_id,
        upload_source_path=upload_source_path,
        app_version=app_version,
        device_model=device_model,
        android_version=android_version,
        station_name=station_name,
        saved_file_path=str(saved_path),
        content_type=file.content_type,
    )
    db.add(photo)
    db.commit()
    db.refresh(photo)
    logger.info(
        "Uploaded photo_id=%s photo_uid=%s venue_id=%s device_id=%s session_code=%s capture_code=%s saved_file_path=%s",
        photo.id,
        photo.photo_uid,
        device.venue_id,
        device_id,
        resolved_session_code,
        photo.capture_code,
        photo.saved_file_path,
    )
    return photo


def get_photo_by_uid_or_id(photo_uid: str, db: Session) -> Photo | None:
    lookup_value = str(photo_uid)
    photo = db.scalar(select(Photo).where(Photo.photo_uid == lookup_value))
    if photo:
        return photo

    if lookup_value.isdigit():
        return db.get(Photo, int(lookup_value))

    return None


@router.get("/{photo_uid}/file")
def get_photo_file(
    photo_uid: str,
    db: Session = Depends(get_db),
) -> FileResponse:
    photo = get_photo_by_uid_or_id(photo_uid, db)
    if not photo:
        logger.warning("Photo file requested for missing photo_uid_or_id=%s", photo_uid)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Photo {photo_uid} was not found.",
        )

    file_path = Path(photo.saved_file_path)
    if not file_path.exists() or not file_path.is_file():
        logger.warning(
            "Photo file missing on disk photo_id=%s photo_uid=%s saved_file_path=%s",
            photo.id,
            photo.photo_uid,
            photo.saved_file_path,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Photo file was not found on disk.",
        )

    logger.info(
        "Serving photo file photo_id=%s photo_uid=%s path=%s",
        photo.id,
        photo.photo_uid,
        file_path,
    )
    return FileResponse(
        path=file_path,
        media_type=photo.content_type or "application/octet-stream",
        filename=photo.original_filename,
    )
