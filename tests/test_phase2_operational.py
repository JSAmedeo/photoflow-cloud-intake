from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import Base, get_db
from app.main import app
from app.models import Venue


@pytest.fixture()
def client(tmp_path, monkeypatch) -> Generator[TestClient, None, None]:
    database_path = tmp_path / "phase2.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("PHOTOFLOW_API_KEY", "")
    monkeypatch.setenv("MIN_FREE_DISK_MB", "1")
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    monkeypatch.setenv("ALLOWED_UPLOAD_CONTENT_TYPES", "image/jpeg,image/png,image/webp")
    monkeypatch.delenv("API_KEY", raising=False)
    get_settings.cache_clear()

    engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    seed_session = testing_session()
    seed_session.add(
        Venue(
            id=1,
            name="Local Test Venue",
            slug="local-test-venue",
            setup_code="LOCAL-TEST-VENUE",
        )
    )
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


@pytest.fixture()
def protected_client(tmp_path, monkeypatch) -> Generator[TestClient, None, None]:
    database_path = tmp_path / "phase2-protected.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("PHOTOFLOW_API_KEY", "staging-secret")
    monkeypatch.delenv("API_KEY", raising=False)
    get_settings.cache_clear()

    engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    seed_session = testing_session()
    seed_session.add(Venue(id=1, name="Local Test Venue", slug="local-test-venue"))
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


def register_device(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/devices/register-with-setup-code",
        json={"setup_code": "LOCAL-TEST-VENUE", "device_uuid": "phase2-device"},
    )
    assert response.status_code == 201
    return response.json()


def upsert_session(client: TestClient, device_id: int) -> dict:
    response = client.post(
        "/api/v1/sessions/upsert",
        json={"device_id": device_id, "session_key": "PHASE2-001"},
    )
    assert response.status_code == 200
    return response.json()


def upload_photo(
    client: TestClient,
    device_id: int,
    content: bytes = b"image bytes",
    content_type: str = "image/jpeg",
):
    return client.post(
        "/api/v1/photos/upload",
        data={
            "session_key": "PHASE2-001",
            "device_id": str(device_id),
            "capture_code": "phase2-capture",
            "idempotency_key": f"phase2-{content_type}-{len(content)}",
        },
        files={"file": ("phase2-upload.jpg", content, content_type)},
    )


def test_status_endpoint_returns_operational_diagnostics(client: TestClient) -> None:
    response = client.get("/api/v1/status")

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "ok"
    assert body["service"] == "PhotoFlow Cloud Intake"
    assert body["api_base_url"].endswith("/api/v1")
    assert body["database"]["database_url_safe"].startswith("sqlite:///")


def test_status_endpoint_requires_api_key_when_configured(protected_client: TestClient) -> None:
    missing_key_response = protected_client.get("/api/v1/status")
    correct_key_response = protected_client.get(
        "/api/v1/status",
        headers={"X-PhotoFlow-Api-Key": "staging-secret"},
    )

    assert missing_key_response.status_code == 401
    assert correct_key_response.status_code == 200


def test_status_endpoint_reports_counts(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])
    upload_photo(client, device["device_id"])

    response = client.get("/api/v1/status")

    counts = response.json()["counts"]
    activity = response.json()["activity"]
    assert counts == {"venues": 1, "devices": 1, "sessions": 1, "photos": 1}
    assert activity["last_device_registered_at"] is not None
    assert activity["last_session_created_at"] is not None
    assert activity["last_photo_uploaded_at"] is not None


def test_status_endpoint_reports_storage_info(client: TestClient) -> None:
    response = client.get("/api/v1/status")

    storage = response.json()["storage"]
    assert storage["upload_dir_exists"] is True
    assert storage["upload_dir_writable"] is True
    assert storage["disk_total_bytes"] > 0
    assert storage["disk_free_bytes"] > 0


def test_upload_rejects_unsupported_content_type(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(client, device["device_id"], b"plain text", "text/plain")

    assert response.status_code == 400
    assert response.json()["detail"]["error_category"] == "UNSUPPORTED_CONTENT_TYPE"


def test_upload_rejects_file_over_max_size(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(client, device["device_id"], b"x" * ((1024 * 1024) + 1))

    assert response.status_code == 413
    assert response.json()["detail"]["error_category"] == "UPLOAD_TOO_LARGE"


def test_upload_accepts_allowed_content_type(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(client, device["device_id"], b"webp bytes", "image/webp")

    assert response.status_code == 201
    assert response.json()["content_type"] == "image/webp"


def test_upload_validation_error_shape_is_mobile_friendly(client: TestClient) -> None:
    response = client.post(
        "/api/v1/photos/upload",
        data={"session_key": "PHASE2-001", "device_id": "999"},
        files={"file": ("photo.jpg", b"image bytes", "image/jpeg")},
    )

    detail = response.json()["detail"]
    assert response.status_code == 404
    assert detail["error_category"] == "UNKNOWN_DEVICE"
    assert detail["message"]
