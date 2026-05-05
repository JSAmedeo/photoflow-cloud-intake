"""Session workflow service."""

import logging

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Device
from app.models import Session as PhotoSession
from app.repositories.device_repository import DeviceRepository
from app.repositories.session_repository import SessionRepository
from app.schemas import SessionCreateRequest

logger = logging.getLogger(__name__)


class SessionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.devices = DeviceRepository(db)
        self.sessions = SessionRepository(db)

    def validate_session_device(self, payload: SessionCreateRequest) -> Device:
        device = self.devices.get_by_id(payload.device_id)
        if not device:
            logger.warning("Session creation rejected: missing device_id=%s", payload.device_id)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Device {payload.device_id} was not found.")
        return device

    def create_session(self, payload: SessionCreateRequest) -> PhotoSession:
        self.validate_session_device(payload)
        existing = self.sessions.get_for_device_key(payload.device_id, payload.session_code)
        if existing:
            logger.warning(
                "Session creation rejected: duplicate device_id=%s session_code=%s",
                payload.device_id,
                payload.session_code,
            )
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This device already has a session with this barcode.")

        session = self.sessions.create_from_payload(payload)
        logger.info(
            "Created session_id=%s venue_id=%s device_id=%s session_code=%s",
            session.id,
            session.venue_id,
            session.device_id,
            session.session_code,
        )
        return session

    def upsert_session(self, payload: SessionCreateRequest) -> PhotoSession:
        self.validate_session_device(payload)
        session, _created = self.sessions.upsert_for_device(payload)
        logger.info(
            "session_upserted status_code=%s session_id=%s venue_id=%s device_id=%s session_key=%s",
            status.HTTP_200_OK,
            session.id,
            session.venue_id,
            session.device_id,
            session.session_code,
        )
        return session

