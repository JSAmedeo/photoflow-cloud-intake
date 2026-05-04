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
    database_path = tmp_path / "phase3.db"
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


def register_device(
    client: TestClient,
    device_uuid: str = "phase3-device-001",
    station_name: str = "Main Gate Sim",
    headers: dict[str, str] | None = None,
) -> dict:
    response = client.post(
        "/api/v1/devices/register-with-setup-code",
        headers=headers,
        json={
            "setup_code": "LOCAL-TEST-VENUE",
            "device_uuid": device_uuid,
            "display_name": station_name,
            "station_name": station_name,
            "app_version": "phase3-test",
            "device_model": "pytest",
            "android_version": "n/a",
        },
    )
    assert response.status_code == 201
    return response.json()


def upsert_session(
    client: TestClient,
    device_id: int,
    session_key: str = "PHASE3-TEST-001",
    headers: dict[str, str] | None = None,
) -> dict:
    response = client.post(
        "/api/v1/sessions/upsert",
        headers=headers,
        json={"device_id": device_id, "session_key": session_key},
    )
    assert response.status_code == 200
    return response.json()


def upload_photo(
    client: TestClient,
    device_id: int,
    session_key: str = "PHASE3-TEST-001",
    *,
    capture_code: str = "phase3-capture-001",
    capture_sequence: int = 1,
    idempotency_key: str = "phase3-idem-001",
    local_photo_id: str = "phase3-local-001",
    request_id: str = "phase3-request-001",
    headers: dict[str, str] | None = None,
):
    request_headers = {"X-Request-ID": request_id}
    if headers:
        request_headers.update(headers)
    return client.post(
        "/api/v1/photos/upload",
        headers=request_headers,
        data={
            "session_key": session_key,
            "device_id": str(device_id),
            "capture_code": capture_code,
            "capture_sequence": str(capture_sequence),
            "idempotency_key": idempotency_key,
            "local_photo_id": local_photo_id,
            "station_name": "Main Gate Sim",
        },
        files={"file": ("phase3.jpg", b"image bytes", "image/jpeg")},
    )


def create_uploaded_photo(
    client: TestClient,
    *,
    headers: dict[str, str] | None = None,
    device_uuid: str = "phase3-device-001",
    session_key: str = "PHASE3-TEST-001",
    capture_code: str = "phase3-capture-001",
    capture_sequence: int = 1,
) -> tuple[dict, dict]:
    device = register_device(client, device_uuid=device_uuid, headers=headers)
    upsert_session(client, device["device_id"], session_key, headers=headers)
    response = upload_photo(
        client,
        device["device_id"],
        session_key,
        capture_code=capture_code,
        capture_sequence=capture_sequence,
        idempotency_key=f"{device_uuid}-idem-{capture_code}",
        local_photo_id=f"{device_uuid}-local-{capture_code}",
        headers=headers,
    )
    assert response.status_code == 201
    return device, response.json()


def test_debug_recent_uploads_requires_api_key_when_configured(
    protected_client: TestClient,
) -> None:
    missing_key_response = protected_client.get("/api/v1/debug/recent-uploads")
    correct_key_response = protected_client.get(
        "/api/v1/debug/recent-uploads",
        headers=auth_headers(),
    )

    assert missing_key_response.status_code == 401
    assert correct_key_response.status_code == 200


def test_debug_recent_uploads_returns_recent_photos(client: TestClient) -> None:
    device, photo = create_uploaded_photo(client)

    response = client.get("/api/v1/debug/recent-uploads")

    body = response.json()
    assert response.status_code == 200
    assert body["photos"][0]["photo_uid"] == photo["photo_uid"]
    assert body["photos"][0]["device_id"] == device["device_id"]
    assert body["photos"][0]["session_key"] == "PHASE3-TEST-001"
    assert body["photos"][0]["saved_file_path"]


def test_debug_recent_sessions_returns_recent_sessions(client: TestClient) -> None:
    device, _photo = create_uploaded_photo(client)

    response = client.get("/api/v1/debug/recent-sessions")

    session = response.json()["sessions"][0]
    assert response.status_code == 200
    assert session["session_key"] == "PHASE3-TEST-001"
    assert session["device_id"] == device["device_id"]
    assert session["photo_count"] == 1
    assert session["last_upload_at"] is not None


def test_debug_session_returns_manifest_like_summary(client: TestClient) -> None:
    create_uploaded_photo(client)

    response = client.get("/api/v1/debug/session/PHASE3-TEST-001", params={"venue_id": 1})

    body = response.json()
    assert response.status_code == 200
    assert body["summary"]["session_key"] == "PHASE3-TEST-001"
    assert body["summary"]["photo_count"] == 1
    assert body["devices"][0]["photo_count"] == 1
    assert body["photos"][0]["file_url"].startswith("/api/v1/photos/")
    assert "sequence_collisions" in body["sequence_diagnostics"]


def test_debug_device_returns_recent_activity(client: TestClient) -> None:
    device, photo = create_uploaded_photo(client)

    response = client.get(f"/api/v1/debug/device/{device['device_id']}")

    body = response.json()
    assert response.status_code == 200
    assert body["device"]["device_id"] == device["device_id"]
    assert body["recent_sessions"][0]["session_key"] == "PHASE3-TEST-001"
    assert body["recent_uploads"][0]["photo_uid"] == photo["photo_uid"]
    assert body["last_activity"]["last_photo_uploaded_at"] is not None


def test_request_id_header_is_returned(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(
        client,
        device["device_id"],
        request_id="phase3-explicit-request-id",
    )

    assert response.status_code == 201
    assert response.headers["X-Request-ID"] == "phase3-explicit-request-id"


def test_upload_logs_request_id_or_exposes_it(client: TestClient, caplog) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    with caplog.at_level("INFO"):
        response = upload_photo(
            client,
            device["device_id"],
            request_id="phase3-log-request-id",
        )

    assert response.headers["X-Request-ID"] == "phase3-log-request-id"
    assert "request_id=phase3-log-request-id" in caplog.text


def test_multi_device_same_barcode_expected_manifest_counts(client: TestClient) -> None:
    first_device = register_device(client, "phase3-device-001", "Main Gate Sim")
    second_device = register_device(client, "phase3-device-002", "Panda Encounter Sim")
    upsert_session(client, first_device["device_id"], "PHASE3-MULTI-001")
    upsert_session(client, second_device["device_id"], "PHASE3-MULTI-001")
    upload_photo(
        client,
        first_device["device_id"],
        "PHASE3-MULTI-001",
        capture_code="main-gate-001",
        idempotency_key="main-gate-idem",
        local_photo_id="main-gate-local",
    )
    upload_photo(
        client,
        second_device["device_id"],
        "PHASE3-MULTI-001",
        capture_code="panda-001",
        idempotency_key="panda-idem",
        local_photo_id="panda-local",
    )

    response = client.get(
        "/api/v1/sessions/by-code/PHASE3-MULTI-001/manifest",
        params={"venue_id": 1},
    )

    manifest = response.json()
    assert response.status_code == 200
    assert manifest["device_count"] == 2
    assert manifest["photo_count"] == 2


def test_multiple_devices_same_sequence_remains_diagnostic_not_error(
    client: TestClient,
) -> None:
    first_device = register_device(client, "phase3-device-001", "Main Gate Sim")
    second_device = register_device(client, "phase3-device-002", "Panda Encounter Sim")
    upsert_session(client, first_device["device_id"], "PHASE3-SEQUENCE-001")
    upsert_session(client, second_device["device_id"], "PHASE3-SEQUENCE-001")
    first_upload = upload_photo(
        client,
        first_device["device_id"],
        "PHASE3-SEQUENCE-001",
        capture_code="main-gate-seq-001",
        capture_sequence=1,
        idempotency_key="main-gate-seq-idem",
        local_photo_id="main-gate-seq-local",
    )
    second_upload = upload_photo(
        client,
        second_device["device_id"],
        "PHASE3-SEQUENCE-001",
        capture_code="panda-seq-001",
        capture_sequence=1,
        idempotency_key="panda-seq-idem",
        local_photo_id="panda-seq-local",
    )

    response = client.get(
        "/api/v1/debug/session/PHASE3-SEQUENCE-001",
        params={"venue_id": 1},
    )

    diagnostics = response.json()["sequence_diagnostics"]
    assert first_upload.status_code == 201
    assert second_upload.status_code == 201
    assert diagnostics["sequence_collisions"][0]["capture_sequence"] == 1
    assert diagnostics["sequence_collisions"][0]["photo_count"] == 2
