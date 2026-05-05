"""Device registration endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Device, Venue
from app.repositories.device_repository import DeviceRepository
from app.schemas import DeviceRegisterRequest, DeviceResponse, DeviceSessionResponse, DeviceSetupCodeRegisterRequest
from app.services.device_service import DeviceService

router = APIRouter(prefix="/devices", tags=["devices"])
logger = logging.getLogger(__name__)


def ensure_default_venue(db: Session) -> Venue:
    return DeviceService(db).ensure_default_venue()


def resolve_registration_venue(payload: DeviceRegisterRequest, db: Session) -> Venue:
    return DeviceService(db).resolve_registration_venue(payload)


@router.get("", response_model=list[DeviceResponse])
def list_devices(db: Session = Depends(get_db)) -> list[Device]:
    devices = DeviceRepository(db).list_all()
    logger.info("Listed %s registered devices", len(devices))
    return devices


@router.post("/register", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED)
def register_device(payload: DeviceRegisterRequest, db: Session = Depends(get_db)) -> Device:
    return DeviceService(db).register(payload)


@router.post("/register-with-setup-code", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED)
def register_device_with_setup_code(
    payload: DeviceSetupCodeRegisterRequest,
    db: Session = Depends(get_db),
) -> Device:
    return DeviceService(db).register_with_setup_code(payload)


@router.get("/{device_id}/sessions", response_model=list[DeviceSessionResponse])
def list_device_sessions(
    device_id: int,
    db: Session = Depends(get_db),
) -> list[DeviceSessionResponse]:
    device = DeviceRepository(db).get_by_id(device_id)
    if not device:
        logger.warning("Device sessions requested for missing device_id=%s", device_id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Device {device_id} was not found.")

    summaries = []
    for session in sorted(device.sessions, key=lambda item: item.created_at):
        upload_times = [photo.uploaded_at for photo in session.photos]
        summaries.append(
            DeviceSessionResponse(
                id=session.id,
                device_id=session.device_id,
                venue_id=device.venue_id,
                venue_slug=device.venue_slug,
                session_code=session.session_code,
                session_key=session.session_key,
                session_key_type=session.session_key_type,
                display_label=session.display_label,
                notes=session.notes,
                created_at=session.created_at,
                photo_count=len(session.photos),
                first_upload_at=min(upload_times) if upload_times else None,
                last_upload_at=max(upload_times) if upload_times else None,
            )
        )

    logger.info("Listed %s sessions for device_id=%s", len(summaries), device_id)
    return summaries

