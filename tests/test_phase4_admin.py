from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import Base, get_db
from app.main import app
from app.models import Venue


def seed_test_db(tmp_path, monkeypatch, api_key: str = ""):
    database_path = tmp_path / "phase4.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("PHOTOFLOW_API_KEY", api_key)
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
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

    return engine, testing_session


def make_client(
    tmp_path,
    monkeypatch,
    api_key: str = "",
) -> Generator[TestClient, None, None]:
    engine, testing_session = seed_test_db(tmp_path, monkeypatch, api_key)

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
def client(tmp_path, monkeypatch) -> Generator[TestClient, None, None]:
    yield from make_client(tmp_path, monkeypatch)


@pytest.fixture()
def protected_client(tmp_path, monkeypatch) -> Generator[TestClient, None, None]:
    yield from make_client(tmp_path, monkeypatch, "staging-secret")


def auth_headers(api_key: str = "staging-secret") -> dict[str, str]:
    return {"X-PhotoFlow-Api-Key": api_key}


def register_device(client: TestClient, headers: dict[str, str] | None = None) -> dict:
    response = client.post(
        "/api/v1/devices/register-with-setup-code",
        headers=headers,
        json={
            "setup_code": "LOCAL-TEST-VENUE",
            "device_uuid": "phase4-device-001",
            "display_name": "Phase 4 Phone",
            "station_name": "Main Gate",
            "app_version": "phase4-test",
            "device_model": "pytest",
            "android_version": "n/a",
        },
    )
    assert response.status_code == 201
    return response.json()


def upsert_session(
    client: TestClient,
    device_id: int,
    headers: dict[str, str] | None = None,
) -> dict:
    response = client.post(
        "/api/v1/sessions/upsert",
        headers=headers,
        json={"device_id": device_id, "session_key": "PHASE4-ADMIN-001"},
    )
    assert response.status_code == 200
    return response.json()


def upload_photo(
    client: TestClient,
    device_id: int,
    headers: dict[str, str] | None = None,
) -> dict:
    response = client.post(
        "/api/v1/photos/upload",
        headers=headers,
        data={
            "session_key": "PHASE4-ADMIN-001",
            "device_id": str(device_id),
            "capture_code": "phase4-capture-001",
            "capture_sequence": "1",
            "custom_label": "Phase 4 Upload",
            "sort_order": "1",
            "idempotency_key": "phase4-idem-001",
            "local_photo_id": "phase4-local-001",
            "upload_source_path": "/device/photo.jpg",
            "app_version": "phase4-test",
            "device_model": "pytest",
            "android_version": "n/a",
            "station_name": "Main Gate",
        },
        files={"file": ("phase4.jpg", b"image bytes", "image/jpeg")},
    )
    assert response.status_code == 201
    return response.json()


def create_admin_fixture(
    client: TestClient,
    headers: dict[str, str] | None = None,
) -> tuple[dict, dict]:
    device = register_device(client, headers=headers)
    upsert_session(client, device["device_id"], headers=headers)
    photo = upload_photo(client, device["device_id"], headers=headers)
    return device, photo


def unlock_admin(client: TestClient) -> None:
    response = client.get("/admin", params={"api_key": "staging-secret"})
    assert response.status_code == 200


def test_admin_home_requires_auth_when_api_key_configured(
    protected_client: TestClient,
) -> None:
    response = protected_client.get("/admin")

    assert response.status_code == 401


def test_admin_home_loads_with_valid_key(protected_client: TestClient) -> None:
    response = protected_client.get("/admin", params={"api_key": "staging-secret"})

    assert response.status_code == 200
    assert "Admin Home" in response.text
    assert "Internal LAN Admin" in response.text


def test_admin_status_loads(client: TestClient) -> None:
    response = client.get("/admin/status")

    assert response.status_code == 200
    assert "Status" in response.text
    assert "Database URL" in response.text


def test_admin_uploads_loads(client: TestClient) -> None:
    _device, photo = create_admin_fixture(client)

    response = client.get("/admin/uploads")

    assert response.status_code == 200
    assert photo["photo_uid"] in response.text
    assert "phase4-capture-001" in response.text


def test_admin_sessions_loads(client: TestClient) -> None:
    create_admin_fixture(client)

    response = client.get("/admin/sessions")

    assert response.status_code == 200
    assert "PHASE4-ADMIN-001" in response.text
    assert "Recent Sessions" in response.text


def test_admin_session_detail_loads(client: TestClient) -> None:
    create_admin_fixture(client)

    response = client.get("/admin/sessions/PHASE4-ADMIN-001", params={"venue_id": 1})

    assert response.status_code == 200
    assert "Session PHASE4-ADMIN-001" in response.text
    assert "Participating Devices" in response.text
    assert "phase4-capture-001" in response.text


def test_admin_devices_loads(client: TestClient) -> None:
    device, _photo = create_admin_fixture(client)

    response = client.get("/admin/devices")

    assert response.status_code == 200
    assert str(device["device_id"]) in response.text
    assert "phase4-device-001" in response.text


def test_admin_device_detail_loads(client: TestClient) -> None:
    device, _photo = create_admin_fixture(client)

    response = client.get(f"/admin/devices/{device['device_id']}")

    assert response.status_code == 200
    assert "Device Info" in response.text
    assert "PHASE4-ADMIN-001" in response.text


def test_admin_photo_detail_loads(client: TestClient) -> None:
    _device, photo = create_admin_fixture(client)

    response = client.get(f"/admin/photos/{photo['photo_uid']}")

    assert response.status_code == 200
    assert photo["photo_uid"] in response.text
    assert "Phase 4 Upload" in response.text
    assert "Direct File Link" in response.text


def test_admin_cookie_allows_existing_photo_file_preview(
    protected_client: TestClient,
) -> None:
    _device, photo = create_admin_fixture(protected_client, headers=auth_headers())
    unlock_admin(protected_client)

    response = protected_client.get(f"/api/v1/photos/{photo['photo_uid']}/file")

    assert response.status_code == 200
    assert response.content == b"image bytes"


def test_admin_session_search_redirects(client: TestClient) -> None:
    response = client.get(
        "/admin/sessions/search",
        params={"session_key": "PHASE4-ADMIN-001", "venue_id": 1},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/admin/sessions/PHASE4-ADMIN-001?venue_id=1"


def test_admin_does_not_expose_api_key(protected_client: TestClient) -> None:
    device, photo = create_admin_fixture(protected_client, headers=auth_headers())
    unlock_admin(protected_client)

    for path in [
        "/admin",
        "/admin/status",
        "/admin/uploads",
        "/admin/sessions",
        "/admin/sessions/PHASE4-ADMIN-001?venue_id=1",
        "/admin/devices",
        f"/admin/devices/{device['device_id']}",
        f"/admin/photos/{photo['photo_uid']}",
    ]:
        response = protected_client.get(path)
        assert response.status_code == 200
        assert "staging-secret" not in response.text
