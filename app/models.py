"""SQLAlchemy ORM models for the local MVP database."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id"), default=1, index=True)
    device_uuid: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    device_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    android_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    station_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    venue: Mapped["Venue"] = relationship(back_populates="devices")
    sessions: Mapped[list["Session"]] = relationship(back_populates="device")
    photos: Mapped[list["Photo"]] = relationship(back_populates="device")

    @property
    def venue_slug(self) -> str | None:
        return self.venue.slug if self.venue else None


class Venue(Base):
    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    slug: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    setup_code: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    devices: Mapped[list[Device]] = relationship(back_populates="venue")


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id"), index=True)
    session_code: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    session_key_type: Mapped[str] = mapped_column(String(32), default="barcode")
    display_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_session_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    device: Mapped[Device] = relationship(back_populates="sessions")
    photos: Mapped[list["Photo"]] = relationship(back_populates="session")

    @property
    def venue_id(self) -> int | None:
        return self.device.venue_id if self.device else None

    @property
    def venue_slug(self) -> str | None:
        return self.device.venue_slug if self.device else None

    @property
    def session_key(self) -> str | None:
        return self.session_code


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    photo_uid: Mapped[str] = mapped_column(
        String(64),
        default=lambda: uuid4().hex,
        unique=True,
        index=True,
    )
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"), index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id"), index=True)
    original_filename: Mapped[str] = mapped_column(String(512))
    capture_code: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    capture_sequence: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    custom_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sort_order: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    local_photo_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    upload_source_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    device_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    android_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    station_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    saved_file_path: Mapped[str] = mapped_column(String(1024))
    content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    session: Mapped[Session] = relationship(back_populates="photos")
    device: Mapped[Device] = relationship(back_populates="photos")

    @property
    def session_code(self) -> str | None:
        return self.session.session_code if self.session else None

    @property
    def session_key(self) -> str | None:
        return self.session_code

    @property
    def venue_id(self) -> int | None:
        return self.device.venue_id if self.device else None

    @property
    def venue_slug(self) -> str | None:
        return self.device.venue_slug if self.device else None
