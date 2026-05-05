"""Photo upload workflow service."""

import logging
import re
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Photo
from app.repositories.device_repository import DeviceRepository
from app.repositories.photo_repository import PhotoRepository
from app.repositories.session_repository import SessionRepository
from app.services.storage_service import StorageService

logger = logging.getLogger(__name__)
CAPTURE_FILENAME_PATTERN = re.compile(r"^(?P<session_code>.+)_(?P<sequence>\d+)$")


def mobile_upload_error(status_code: int, error_category: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"error_category": error_category, "message": message})


def parse_capture_metadata(filename: str) -> tuple[str | None, int | None]:
    stem = Path(filename).stem
    match = CAPTURE_FILENAME_PATTERN.match(stem)
    if not match:
        return None, None
    return stem, int(match.group("sequence"))


class PhotoUploadService:
    def __init__(self, db: Session, storage_service: StorageService) -> None:
        self.db = db
        self.storage_service = storage_service
        self.devices = DeviceRepository(db)
        self.sessions = SessionRepository(db)
        self.photos = PhotoRepository(db)

    async def validate_upload_file(
        self,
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
                "photo_upload_failed request_id=%s status_code=%s error_category=UNSUPPORTED_CONTENT_TYPE venue_id=%s device_id=%s session_id=%s session_key=%s idempotency_key=%s local_photo_id=%s content_type=%s filename=%s",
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
                    "photo_upload_failed request_id=%s status_code=%s error_category=UPLOAD_TOO_LARGE venue_id=%s device_id=%s session_id=%s session_key=%s idempotency_key=%s local_photo_id=%s content_type=%s filename=%s max_upload_mb=%s",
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

    async def upload_photo(
        self,
        *,
        device_id: int,
        file: UploadFile,
        session_code: str | None,
        session_key: str | None,
        capture_code: str | None,
        capture_sequence: int | None,
        custom_label: str | None,
        sort_order: int | None,
        idempotency_key: str | None,
        local_photo_id: str | None,
        upload_source_path: str | None,
        app_version: str | None,
        device_model: str | None,
        android_version: str | None,
        station_name: str | None,
        request_id: str,
    ) -> tuple[Photo, int]:
        resolved_session_code = session_key or session_code
        if not resolved_session_code:
            logger.warning(
                "photo_upload_failed request_id=%s status_code=%s error_category=INVALID_SESSION_KEY session_key=%s",
                request_id,
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                resolved_session_code,
            )
            raise mobile_upload_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "INVALID_SESSION_KEY", "Either session_key or session_code is required.")

        device = self.devices.get_by_id(device_id)
        if not device:
            logger.warning(
                "photo_upload_failed request_id=%s status_code=%s error_category=UNKNOWN_DEVICE device_id=%s session_key=%s filename=%s",
                request_id,
                status.HTTP_404_NOT_FOUND,
                device_id,
                resolved_session_code,
                file.filename,
            )
            raise mobile_upload_error(status.HTTP_404_NOT_FOUND, "UNKNOWN_DEVICE", f"Device {device_id} was not found.")

        session = self.sessions.get_for_device_key(device_id, resolved_session_code)
        if not session:
            logger.warning(
                "photo_upload_failed request_id=%s status_code=%s error_category=INVALID_SESSION_KEY venue_id=%s device_id=%s session_key=%s filename=%s",
                request_id,
                status.HTTP_404_NOT_FOUND,
                device.venue_id,
                device_id,
                resolved_session_code,
                file.filename,
            )
            raise mobile_upload_error(status.HTTP_404_NOT_FOUND, "INVALID_SESSION_KEY", f"Session {resolved_session_code} was not found for device {device_id}.")

        logger.info(
            "photo_upload_started request_id=%s venue_id=%s device_id=%s session_id=%s session_key=%s idempotency_key=%s local_photo_id=%s filename=%s content_type=%s",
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
        await self.validate_upload_file(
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

        existing_retry_photo = self.photos.find_existing_upload(
            session.id,
            device_id,
            idempotency_key=idempotency_key,
            local_photo_id=local_photo_id,
        )
        if existing_retry_photo:
            self._log_deduplicated(existing_retry_photo, request_id, device.venue_id, device_id, session.id, resolved_session_code, idempotency_key, local_photo_id)
            return existing_retry_photo, status.HTTP_200_OK

        if resolved_capture_sequence is not None and resolved_capture_sequence < 1:
            logger.warning(
                "photo_upload_failed request_id=%s status_code=%s error_category=INVALID_CAPTURE_SEQUENCE venue_id=%s device_id=%s session_id=%s session_key=%s idempotency_key=%s local_photo_id=%s sequence=%s",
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
            raise mobile_upload_error(status.HTTP_400_BAD_REQUEST, "INVALID_CAPTURE_SEQUENCE", "Capture sequence must be greater than zero.")

        duplicate = self.photos.find_existing_upload(session.id, device_id, capture_code=resolved_capture_code)
        if duplicate:
            self._log_deduplicated(duplicate, request_id, device.venue_id, device_id, session.id, resolved_session_code, idempotency_key, local_photo_id, resolved_capture_code)
            return duplicate, status.HTTP_200_OK

        try:
            saved_path = await self.storage_service.save_upload(file, device.venue_id, resolved_session_code)
        except Exception:
            logger.exception(
                "photo_upload_failed request_id=%s status_code=%s error_category=UPLOAD_SAVE_FAILED venue_id=%s device_id=%s session_id=%s session_key=%s idempotency_key=%s local_photo_id=%s filename=%s",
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

        photo = self.photos.create_photo(
            Photo(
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
        )
        logger.info(
            "photo_upload_completed request_id=%s status_code=%s photo_id=%s photo_uid=%s venue_id=%s device_id=%s session_id=%s session_key=%s capture_code=%s idempotency_key=%s local_photo_id=%s saved_file_path=%s",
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
        return photo, status.HTTP_201_CREATED

    def _log_deduplicated(
        self,
        photo: Photo,
        request_id: str,
        venue_id: int,
        device_id: int,
        session_id: int,
        session_key: str,
        idempotency_key: str | None,
        local_photo_id: str | None,
        capture_code: str | None = None,
    ) -> None:
        logger.info(
            "photo_upload_deduplicated request_id=%s status_code=%s photo_id=%s photo_uid=%s venue_id=%s device_id=%s session_id=%s session_key=%s capture_code=%s idempotency_key=%s local_photo_id=%s",
            request_id,
            status.HTTP_200_OK,
            photo.id,
            photo.photo_uid,
            venue_id,
            device_id,
            session_id,
            session_key,
            capture_code,
            idempotency_key,
            local_photo_id,
        )

