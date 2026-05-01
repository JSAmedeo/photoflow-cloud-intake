"""Device registration endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Device, Venue
from app.schemas import (DeviceRegisterRequest, DeviceResponse,
                         DeviceSessionResponse)

router = APIRouter(prefix="/devices", tags=["devices"])
DEFAULT_VENUE_ID = 1
logger = logging.getLogger(__name__)


def ensure_default_venue(db: Session) -> Venue:
    venue = db.get(Venue, DEFAULT_VENUE_ID)
    if venue:
        return venue

    venue = Venue(id=DEFAULT_VENUE_ID, name="Local Test Venue", slug="local-test-venue")
    db.add(venue)
    db.commit()
    db.refresh(venue)
    return venue


@router.get("", response_model=list[DeviceResponse])
def list_devices(db: Session = Depends(get_db)) -> list[Device]:
    devices = list(db.scalars(select(Device).order_by(Device.id)).all())
    logger.info("Listed %s registered devices", len(devices))
    return devices


@router.post(
    "/register",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_device(payload: DeviceRegisterRequest, db: Session = Depends(get_db)) -> Device:
    if payload.venue_id == DEFAULT_VENUE_ID:
        ensure_default_venue(db)

    venue = db.get(Venue, payload.venue_id)
    if not venue:
        logger.warning(
            "Device registration rejected: venue_id=%s not found device_uuid=%s",
            payload.venue_id,
            payload.device_uuid,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Venue {payload.venue_id} was not found.",
        )

    existing = db.scalar(select(Device).where(Device.device_uuid == payload.device_uuid))
    if existing:
        logger.info(
            "Device registration reused existing device_id=%s venue_id=%s device_uuid=%s",
            existing.id,
            existing.venue_id,
            existing.device_uuid,
        )
        return existing

    device = Device(
        venue_id=payload.venue_id,
        device_uuid=payload.device_uuid,
        display_name=payload.display_name,
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    logger.info(
        "Registered device_id=%s venue_id=%s device_uuid=%s display_name=%s",
        device.id,
        device.venue_id,
        device.device_uuid,
        device.display_name,
    )
    return device


@router.get("/{device_id}/sessions", response_model=list[DeviceSessionResponse])
def list_device_sessions(
    device_id: int,
    db: Session = Depends(get_db),
) -> list[DeviceSessionResponse]:
    device = db.get(Device, device_id)
    if not device:
        logger.warning("Device sessions requested for missing device_id=%s", device_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} was not found.",
        )

    summaries = []
    for session in sorted(device.sessions, key=lambda item: item.created_at):
        upload_times = [photo.uploaded_at for photo in session.photos]
        summaries.append(
            DeviceSessionResponse(
                id=session.id,
                device_id=session.device_id,
                venue_id=device.venue_id,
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
