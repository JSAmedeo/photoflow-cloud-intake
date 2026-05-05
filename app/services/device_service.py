"""Device registration workflows."""

import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Device, Venue
from app.repositories.device_repository import DeviceRepository
from app.repositories.venue_repository import VenueRepository
from app.schemas import DeviceRegisterRequest, DeviceSetupCodeRegisterRequest

logger = logging.getLogger(__name__)


class DeviceService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.devices = DeviceRepository(db)
        self.venues = VenueRepository(db)

    def ensure_default_venue(self) -> Venue:
        default_venue_id = get_settings().default_venue_id
        venue = self.venues.get_by_id(default_venue_id)
        if venue:
            return venue
        return self.venues.create_default(default_venue_id)

    def resolve_registration_venue(self, payload: DeviceRegisterRequest) -> Venue:
        default_venue_id = get_settings().default_venue_id
        if payload.venue_slug:
            venue = self.venues.get_by_slug(payload.venue_slug)
            if not venue:
                logger.warning(
                    "Device registration rejected: venue_slug=%s not found device_uuid=%s",
                    payload.venue_slug,
                    payload.device_uuid,
                )
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Venue {payload.venue_slug} was not found.")
            return venue

        if payload.venue_id == default_venue_id:
            return self.ensure_default_venue()

        venue = self.venues.get_by_id(payload.venue_id)
        if not venue:
            logger.warning(
                "Device registration rejected: venue_id=%s not found device_uuid=%s",
                payload.venue_id,
                payload.device_uuid,
            )
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Venue {payload.venue_id} was not found.")

        return venue

    def register(self, payload: DeviceRegisterRequest) -> Device:
        venue = self.resolve_registration_venue(payload)
        device = self.devices.register_or_update(venue.id, payload)
        logger.info(
            "device_registered status_code=%s device_id=%s venue_id=%s device_uuid=%s",
            status.HTTP_201_CREATED,
            device.id,
            device.venue_id,
            device.device_uuid,
        )
        return device

    def register_with_setup_code(self, payload: DeviceSetupCodeRegisterRequest) -> Device:
        venue = self.venues.get_by_setup_code(payload.setup_code)
        if not venue:
            logger.warning(
                "Device setup-code registration rejected: setup_code=%s device_uuid=%s",
                payload.setup_code,
                payload.device_uuid,
            )
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venue setup code was not found.")

        return self.register(
            DeviceRegisterRequest(
                venue_slug=venue.slug,
                device_uuid=payload.device_uuid,
                display_name=payload.display_name,
                app_version=payload.app_version,
                device_model=payload.device_model,
                android_version=payload.android_version,
                station_name=payload.station_name,
            )
        )

