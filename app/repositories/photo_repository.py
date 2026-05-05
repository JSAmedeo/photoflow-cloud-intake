"""Photo database access helpers."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Photo


class PhotoRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_photo(self, photo: Photo) -> Photo:
        self.db.add(photo)
        self.db.commit()
        self.db.refresh(photo)
        return photo

    def get_by_uid(self, photo_uid: str) -> Photo | None:
        return self.db.scalar(select(Photo).where(Photo.photo_uid == photo_uid))

    def get_by_uid_or_id(self, photo_uid_or_id: str) -> Photo | None:
        lookup_value = str(photo_uid_or_id)
        photo = self.get_by_uid(lookup_value)
        if photo:
            return photo
        if lookup_value.isdigit():
            return self.db.get(Photo, int(lookup_value))
        return None

    def find_existing_upload(
        self,
        session_id: int,
        device_id: int,
        idempotency_key: str | None = None,
        local_photo_id: str | None = None,
        capture_code: str | None = None,
    ) -> Photo | None:
        if idempotency_key:
            existing = self.db.scalar(
                select(Photo).where(
                    Photo.session_id == session_id,
                    Photo.device_id == device_id,
                    Photo.idempotency_key == idempotency_key,
                )
            )
            if existing:
                return existing

        if local_photo_id:
            existing = self.db.scalar(
                select(Photo).where(
                    Photo.session_id == session_id,
                    Photo.device_id == device_id,
                    Photo.local_photo_id == local_photo_id,
                )
            )
            if existing:
                return existing

        if capture_code:
            return self.db.scalar(
                select(Photo).where(
                    Photo.session_id == session_id,
                    Photo.capture_code == capture_code,
                )
            )

        return None

