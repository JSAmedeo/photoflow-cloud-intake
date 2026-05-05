"""Session database access helpers."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Device
from app.models import Session as PhotoSession
from app.schemas import SessionCreateRequest


class SessionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, session_id: int) -> PhotoSession | None:
        return self.db.get(PhotoSession, session_id)

    def get_for_device_key(self, device_id: int, session_key: str) -> PhotoSession | None:
        return self.db.scalar(
            select(PhotoSession).where(
                PhotoSession.device_id == device_id,
                PhotoSession.session_code == session_key,
            )
        )

    def list_by_session_key(self, venue_id: int, session_key: str) -> list[PhotoSession]:
        return list(
            self.db.scalars(
                select(PhotoSession)
                .join(Device)
                .where(
                    Device.venue_id == venue_id,
                    PhotoSession.session_code == session_key,
                )
            ).all()
        )

    def create_from_payload(self, payload: SessionCreateRequest) -> PhotoSession:
        session = PhotoSession(
            device_id=payload.device_id,
            session_code=payload.session_code,
            session_key_type=payload.session_key_type,
            display_label=payload.display_label or payload.session_code,
            external_session_id=payload.session_code,
            notes=payload.notes,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def upsert_for_device(self, payload: SessionCreateRequest) -> tuple[PhotoSession, bool]:
        existing = self.get_for_device_key(payload.device_id, payload.session_code)
        if existing:
            return existing, False
        return self.create_from_payload(payload), True

