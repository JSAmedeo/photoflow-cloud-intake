"""Device registration endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Device, Venue
from app.schemas import (DeviceRegisterRequest, DeviceResponse,
                         DeviceSessionResponse, DeviceSetupCodeRegisterRequest)

router = APIRouter(prefix="/devices", tags=["devices"])
logger = logging.getLogger(__name__)


def ensure_default_venue(db: Session) -> Venue:
    default_venue_id = get_settings().default_venue_id
    venue = db.get(Venue, default_venue_id)
    if venue:
        return venue

    venue = Venue(id=default_venue_id, name="Local Test Venue", slug="local-test-venue")
    db.add(venue)
    db.commit()
    db.refresh(venue)
    return venue


def resolve_registration_venue(payload: DeviceRegisterRequest, db: Session) -> Venue:
    default_venue_id = get_settings().default_venue_id
    if payload.venue_slug:
        venue = db.scalar(select(Venue).where(Venue.slug == payload.venue_slug))
        if not venue:
            logger.warning(
                "Device registration rejected: venue_slug=%s not found device_uuid=%s",
                payload.venue_slug,
                payload.device_uuid,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Venue {payload.venue_slug} was not found.",
            )
        return venue

    if payload.venue_id == default_venue_id:
        return ensure_default_venue(db)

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

    return venue


def update_device_metadata(device: Device, payload: DeviceRegisterRequest) -> None:
    device.display_name = payload.display_name or device.display_name
    device.app_version = payload.app_version or device.app_version
    device.device_model = payload.device_model or device.device_model
    device.android_version = payload.android_version or device.android_version
    device.station_name = payload.station_name or device.station_name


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
    venue = resolve_registration_venue(payload, db)

    existing = db.scalar(select(Device).where(Device.device_uuid == payload.device_uuid))
    if existing:
        update_device_metadata(existing, payload)
        db.commit()
        db.refresh(existing)
        logger.info(
            "device_registered status_code=%s device_id=%s venue_id=%s device_uuid=%s",
            status.HTTP_201_CREATED,
            existing.id,
            existing.venue_id,
            existing.device_uuid,
        )
        return existing

    device = Device(
        venue_id=venue.id,
        device_uuid=payload.device_uuid,
        display_name=payload.display_name,
        app_version=payload.app_version,
        device_model=payload.device_model,
        android_version=payload.android_version,
        station_name=payload.station_name,
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    logger.info(
        "device_registered status_code=%s device_id=%s venue_id=%s device_uuid=%s display_name=%s",
        status.HTTP_201_CREATED,
        device.id,
        device.venue_id,
        device.device_uuid,
        device.display_name,
    )
    return device


@router.post(
    "/register-with-setup-code",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_device_with_setup_code(
    payload: DeviceSetupCodeRegisterRequest,
    db: Session = Depends(get_db),
) -> Device:
    venue = db.scalar(select(Venue).where(Venue.setup_code == payload.setup_code))
    if not venue:
        logger.warning(
            "Device setup-code registration rejected: setup_code=%s device_uuid=%s",
            payload.setup_code,
            payload.device_uuid,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Venue setup code was not found.",
        )

    registration_payload = DeviceRegisterRequest(
        venue_slug=venue.slug,
        device_uuid=payload.device_uuid,
        display_name=payload.display_name,
        app_version=payload.app_version,
        device_model=payload.device_model,
        android_version=payload.android_version,
        station_name=payload.station_name,
    )
    return register_device(registration_payload, db)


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
