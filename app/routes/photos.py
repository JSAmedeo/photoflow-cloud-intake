"""Photo upload endpoints."""

import logging
import re
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import (APIRouter, Depends, File, Form, Header, HTTPException, Response,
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


def mobile_upload_error(
    status_code: int,
    error_category: str,
    message: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "error_category": error_category,
            "message": message,
        },
    )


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
    venue_id: int,
    session_key: str,
    idempotency_key: str | None,
    local_photo_id: str | None,
    request_id: str,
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
                "photo_upload_deduplicated request_id=%s status_code=%s photo_id=%s "
                "photo_uid=%s venue_id=%s device_id=%s session_id=%s session_key=%s "
                "idempotency_key=%s local_photo_id=%s",
                request_id,
                status.HTTP_200_OK,
                existing_by_idempotency_key.id,
                existing_by_idempotency_key.photo_uid,
                venue_id,
                device_id,
                session_id,
                session_key,
                idempotency_key,
                local_photo_id,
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
                "photo_upload_deduplicated request_id=%s status_code=%s photo_id=%s "
                "photo_uid=%s venue_id=%s device_id=%s session_id=%s session_key=%s "
                "idempotency_key=%s local_photo_id=%s",
                request_id,
                status.HTTP_200_OK,
                existing_by_local_photo_id.id,
                existing_by_local_photo_id.photo_uid,
                venue_id,
                device_id,
                session_id,
                session_key,
                idempotency_key,
                local_photo_id,
            )
            return existing_by_local_photo_id

    return None


async def validate_upload_file(
    file: UploadFile,
    request_id: str,
    device_id: int | None = None,
    venue_id: int | None = None,
    session_id: int | None = None,
    session_key: str | None = None,
    idempotency_key: str | None = None,
    local_photo_id: str | None = None,
) -> None:
    settings = get_settings()
    content_type = (file.content_type or "").lower()
    allowed_content_types = settings.allowed_upload_content_type_set
    max_upload_bytes = settings.max_upload_mb * 1024 * 1024

    if content_type not in allowed_content_types:
        logger.warning(
            "photo_upload_failed request_id=%s status_code=%s "
            "error_category=UNSUPPORTED_CONTENT_TYPE venue_id=%s device_id=%s "
            "session_id=%s session_key=%s idempotency_key=%s local_photo_id=%s "
            "content_type=%s filename=%s",
            request_id,
            status.HTTP_400_BAD_REQUEST,
            venue_id,
            device_id,
            session_id,
            session_key,
            idempotency_key,
            local_photo_id,
            file.content_type,
            file.filename,
        )
        raise mobile_upload_error(
            status.HTTP_400_BAD_REQUEST,
            "UNSUPPORTED_CONTENT_TYPE",
            f"Unsupported upload content type. Allowed types: {', '.join(sorted(allowed_content_types))}.",
        )

    total_bytes = 0
    while chunk := await file.read(1024 * 1024):
        total_bytes += len(chunk)
        if total_bytes > max_upload_bytes:
            await file.seek(0)
            logger.warning(
                "photo_upload_failed request_id=%s status_code=%s "
                "error_category=UPLOAD_TOO_LARGE venue_id=%s device_id=%s "
                "session_id=%s session_key=%s idempotency_key=%s local_photo_id=%s "
                "content_type=%s filename=%s max_upload_mb=%s",
                request_id,
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                venue_id,
                device_id,
                session_id,
                session_key,
                idempotency_key,
                local_photo_id,
                file.content_type,
                file.filename,
                settings.max_upload_mb,
            )
            raise mobile_upload_error(
                status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                "UPLOAD_TOO_LARGE",
                f"Upload is larger than MAX_UPLOAD_MB ({settings.max_upload_mb} MB).",
            )

    await file.seek(0)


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
    resolved_session_code = session_key or session_code
    if not resolved_session_code:
        logger.warning(
            "photo_upload_failed request_id=%s status_code=%s "
            "error_category=INVALID_SESSION_KEY session_key=%s",
            request_id,
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            resolved_session_code,
        )
        raise mobile_upload_error(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_category="INVALID_SESSION_KEY",
            message="Either session_key or session_code is required.",
        )

    device = db.get(Device, device_id)
    if not device:
        logger.warning(
            "photo_upload_failed request_id=%s status_code=%s "
            "error_category=UNKNOWN_DEVICE device_id=%s session_key=%s filename=%s",
            request_id,
            status.HTTP_404_NOT_FOUND,
            device_id,
            resolved_session_code,
            file.filename,
        )
        raise mobile_upload_error(
            status_code=status.HTTP_404_NOT_FOUND,
            error_category="UNKNOWN_DEVICE",
            message=f"Device {device_id} was not found.",
        )

    session = db.scalar(
        select(PhotoSession).where(
            PhotoSession.device_id == device_id,
            PhotoSession.session_code == resolved_session_code,
        )
    )
    if not session:
        logger.warning(
            "photo_upload_failed request_id=%s status_code=%s "
            "error_category=INVALID_SESSION_KEY venue_id=%s device_id=%s "
            "session_key=%s filename=%s",
            request_id,
            status.HTTP_404_NOT_FOUND,
            device.venue_id,
            device_id,
            resolved_session_code,
            file.filename,
        )
        raise mobile_upload_error(
            status_code=status.HTTP_404_NOT_FOUND,
            error_category="INVALID_SESSION_KEY",
            message=f"Session {resolved_session_code} was not found for device {device_id}.",
        )

    logger.info(
        "photo_upload_started request_id=%s venue_id=%s device_id=%s session_id=%s "
        "session_key=%s idempotency_key=%s local_photo_id=%s filename=%s content_type=%s",
        request_id,
        device.venue_id,
        device_id,
        session.id,
        resolved_session_code,
        idempotency_key,
        local_photo_id,
        file.filename,
        file.content_type,
    )
    await validate_upload_file(
        file,
        request_id,
        device_id=device_id,
        venue_id=device.venue_id,
        session_id=session.id,
        session_key=resolved_session_code,
        idempotency_key=idempotency_key,
        local_photo_id=local_photo_id,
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
        device.venue_id,
        resolved_session_code,
        idempotency_key,
        local_photo_id,
        request_id,
    )
    if existing_retry_photo:
        response.status_code = status.HTTP_200_OK
        return existing_retry_photo

    if resolved_capture_sequence is not None and resolved_capture_sequence < 1:
        logger.warning(
            "photo_upload_failed request_id=%s status_code=%s "
            "error_category=INVALID_CAPTURE_SEQUENCE venue_id=%s device_id=%s "
            "session_id=%s session_key=%s idempotency_key=%s local_photo_id=%s sequence=%s",
            request_id,
            status.HTTP_400_BAD_REQUEST,
            device.venue_id,
            device_id,
            session.id,
            resolved_session_code,
            idempotency_key,
            local_photo_id,
            resolved_capture_sequence,
        )
        raise mobile_upload_error(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_category="INVALID_CAPTURE_SEQUENCE",
            message="Capture sequence must be greater than zero.",
        )

    duplicate = db.scalar(
        select(Photo).where(
            Photo.session_id == session.id,
            Photo.capture_code == resolved_capture_code,
        )
    )
    if duplicate:
        logger.info(
            "photo_upload_deduplicated request_id=%s status_code=%s photo_id=%s "
            "photo_uid=%s venue_id=%s device_id=%s session_id=%s session_key=%s "
            "capture_code=%s idempotency_key=%s local_photo_id=%s",
            request_id,
            status.HTTP_200_OK,
            duplicate.id,
            duplicate.photo_uid,
            device.venue_id,
            device_id,
            session.id,
            resolved_session_code,
            resolved_capture_code,
            idempotency_key,
            local_photo_id,
        )
        response.status_code = status.HTTP_200_OK
        return duplicate

    settings = get_settings()
    storage_service = get_storage_service(settings.upload_dir)
    try:
        saved_path = await storage_service.save_upload(
            file,
            device.venue_id,
            resolved_session_code,
        )
    except Exception:
        logger.exception(
            "photo_upload_failed request_id=%s status_code=%s "
            "error_category=UPLOAD_SAVE_FAILED venue_id=%s device_id=%s session_id=%s "
            "session_key=%s idempotency_key=%s local_photo_id=%s filename=%s",
            request_id,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            device.venue_id,
            device_id,
            session.id,
            resolved_session_code,
            idempotency_key,
            local_photo_id,
            original_filename,
        )
        raise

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
        "photo_upload_completed request_id=%s status_code=%s photo_id=%s photo_uid=%s "
        "venue_id=%s device_id=%s session_id=%s session_key=%s capture_code=%s "
        "idempotency_key=%s local_photo_id=%s saved_file_path=%s",
        request_id,
        status.HTTP_201_CREATED,
        photo.id,
        photo.photo_uid,
        device.venue_id,
        device_id,
        session.id,
        resolved_session_code,
        photo.capture_code,
        idempotency_key,
        local_photo_id,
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
