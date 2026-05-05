"""Device database access helpers."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Device
from app.schemas import DeviceRegisterRequest


class DeviceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, device_id: int) -> Device | None:
        return self.db.get(Device, device_id)

    def get_by_uuid(self, device_uuid: str) -> Device | None:
        return self.db.scalar(select(Device).where(Device.device_uuid == device_uuid))

    def list_all(self) -> list[Device]:
        return list(self.db.scalars(select(Device).order_by(Device.id)).all())

    def register_or_update(self, venue_id: int, payload: DeviceRegisterRequest) -> Device:
        existing = self.get_by_uuid(payload.device_uuid)
        if existing:
            existing.display_name = payload.display_name or existing.display_name
            existing.app_version = payload.app_version or existing.app_version
            existing.device_model = payload.device_model or existing.device_model
            existing.android_version = payload.android_version or existing.android_version
            existing.station_name = payload.station_name or existing.station_name
            self.db.commit()
            self.db.refresh(existing)
            return existing

        device = Device(
            venue_id=venue_id,
            device_uuid=payload.device_uuid,
            display_name=payload.display_name,
            app_version=payload.app_version,
            device_model=payload.device_model,
            android_version=payload.android_version,
            station_name=payload.station_name,
        )
        self.db.add(device)
        self.db.commit()
        self.db.refresh(device)
        return device

