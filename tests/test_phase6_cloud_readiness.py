import asyncio
from collections.abc import Generator
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import app
from app.models import Venue
from app.services.auth_service import ApiKeyAuthService
from app.services.storage_service import LocalDiskStorageService


@pytest.fixture()
def client(tmp_path, monkeypatch) -> Generator[TestClient, None, None]:
    database_path = tmp_path / "phase6.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("PHOTOFLOW_API_KEY", "")
    monkeypatch.setenv("ENVIRONMENT", "local-dev")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("DATABASE_BACKEND", "sqlite")
    monkeypatch.setenv("AUTH_MODE", "api-key")
    monkeypatch.delenv("API_KEY", raising=False)
    get_settings.cache_clear()

    engine = create_engine(f"sqlite:///{database_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    seed_session = testing_session()
    seed_session.add(Venue(id=1, name="Local Test Venue", slug="local-test-venue", setup_code="LOCAL-TEST-VENUE"))
    seed_session.commit()
    seed_session.close()

    def override_get_db() -> Generator[Session, None, None]:
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        get_settings.cache_clear()


def register_device(client: TestClient, device_uuid: str = "phase6-device") -> dict:
    response = client.post(
        "/api/v1/devices/register-with-setup-code",
        json={"setup_code": "LOCAL-TEST-VENUE", "device_uuid": device_uuid},
    )
    assert response.status_code == 201
    return response.json()


def upsert_session(client: TestClient, device_id: int, session_key: str = "PHASE6-001") -> dict:
    response = client.post("/api/v1/sessions/upsert", json={"device_id": device_id, "session_key": session_key})
    assert response.status_code == 200
    return response.json()


def upload_photo(client: TestClient, device_id: int, session_key: str = "PHASE6-001", **fields):
    payload = {
        "session_key": session_key,
        "device_id": str(device_id),
        "idempotency_key": fields.pop("idempotency_key", "phase6-idem"),
        "local_photo_id": fields.pop("local_photo_id", "phase6-local"),
    }
    payload.update({key: str(value) for key, value in fields.items() if value is not None})
    return client.post(
        "/api/v1/photos/upload",
        data=payload,
        files={"file": ("phase6-upload.jpg", b"phase6 image", "image/jpeg")},
    )


def test_storage_service_saves_upload_to_expected_local_path(tmp_path) -> None:
    service = LocalDiskStorageService(tmp_path / "uploads")
    upload = UploadFile(filename="guest.jpg", file=BytesIO(b"image bytes"))

    saved_path = asyncio.run(service.save_upload(upload, 12, "BARCODE-123"))

    assert saved_path.exists()
    assert saved_path.read_bytes() == b"image bytes"
    assert saved_path.parent.name == "BARCODE-123"
    assert saved_path.parent.parent.name == "12"


def test_storage_service_retrieves_existing_photo_file(tmp_path) -> None:
    service = LocalDiskStorageService(tmp_path / "uploads")
    file_path = tmp_path / "uploads" / "1" / "SESSION" / "photo.jpg"
    file_path.parent.mkdir(parents=True)
    file_path.write_bytes(b"download")

    assert service.file_exists(str(file_path)) is True
    assert service.get_file_path(str(file_path)) == file_path


def test_photo_upload_service_new_upload_returns_201(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(client, device["device_id"])

    assert response.status_code == 201
    assert response.json()["photo_uid"]


def test_photo_upload_service_retry_paths_return_existing_photo(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])
    first = upload_photo(client, device["device_id"], idempotency_key="same-idem")
    idempotency_retry = upload_photo(client, device["device_id"], idempotency_key="same-idem", local_photo_id="other-local", capture_code="other-capture")
    local_retry = upload_photo(client, device["device_id"], idempotency_key="other-idem", local_photo_id="phase6-local", capture_code="local-capture")
    capture_retry = upload_photo(client, device["device_id"], idempotency_key="third-idem", local_photo_id="third-local", capture_code=first.json()["capture_code"])

    assert first.status_code == 201
    assert idempotency_retry.status_code == 200
    assert local_retry.status_code == 200
    assert capture_retry.status_code == 200
    assert {idempotency_retry.json()["photo_uid"], local_retry.json()["photo_uid"], capture_retry.json()["photo_uid"]} == {first.json()["photo_uid"]}


def test_manifest_service_multi_device_counts_unchanged(client: TestClient) -> None:
    first_device = register_device(client, "phase6-device-1")
    second_device = register_device(client, "phase6-device-2")
    upsert_session(client, first_device["device_id"], "PHASE6-MULTI")
    upsert_session(client, second_device["device_id"], "PHASE6-MULTI")
    upload_photo(client, first_device["device_id"], "PHASE6-MULTI", idempotency_key="idem-1", local_photo_id="local-1", capture_code="capture-1")
    upload_photo(client, second_device["device_id"], "PHASE6-MULTI", idempotency_key="idem-2", local_photo_id="local-2", capture_code="capture-2")

    response = client.get("/api/v1/sessions/by-code/PHASE6-MULTI/manifest", params={"venue_id": 1})

    assert response.status_code == 200
    assert response.json()["device_count"] == 2
    assert response.json()["photo_count"] == 2


def test_status_service_reports_environment_profile(client: TestClient) -> None:
    response = client.get("/api/v1/status")

    assert response.status_code == 200
    assert response.json()["runtime"] == {
        "environment": "local-dev",
        "storage_backend": "local",
        "database_backend": "sqlite",
        "auth_mode": "api-key",
    }


def test_unsupported_backend_config_fails_clearly() -> None:
    with pytest.raises(ValidationError, match="STORAGE_BACKEND"):
        Settings(storage_backend="s3")
    with pytest.raises(ValidationError, match="DATABASE_BACKEND"):
        Settings(database_backend="postgres")
    with pytest.raises(ValidationError, match="AUTH_MODE"):
        Settings(auth_mode="jwt")


def test_auth_service_preserves_api_key_behavior(monkeypatch) -> None:
    monkeypatch.delenv("PHOTOFLOW_API_KEY", raising=False)
    open_auth = ApiKeyAuthService(Settings(_env_file=None))
    monkeypatch.setenv("PHOTOFLOW_API_KEY", "secret")
    protected_auth = ApiKeyAuthService(Settings(_env_file=None))

    open_auth.validate_api_key(None)
    protected_auth.validate_api_key("secret")
    with pytest.raises(HTTPException) as exc_info:
        protected_auth.validate_api_key("wrong")

    assert exc_info.value.status_code == 401
