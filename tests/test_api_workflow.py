from collections.abc import Generator
from pathlib import Path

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
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()

    engine = create_engine(
        f"sqlite:///{tmp_path / 'api-test.db'}",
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


def test_real_http_mobile_intake_workflow(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    device_response = client.post(
        "/devices/register",
        json={
            "venue_slug": "local-test-venue",
            "device_uuid": "mobile-device-001",
            "display_name": "Main Gate Phone",
        },
    )
    assert device_response.status_code == 201
    device = device_response.json()
    assert device["venue_id"] == 1
    assert device["venue_slug"] == "local-test-venue"

    session_payload = {
        "device_id": device["device_id"],
        "session_key": "XYZHTTP001",
        "session_key_type": "barcode",
        "display_label": "XYZHTTP001",
    }
    created_session_response = client.post("/sessions/upsert", json=session_payload)
    existing_session_response = client.post("/sessions/upsert", json=session_payload)

    assert created_session_response.status_code == 200
    assert existing_session_response.status_code == 200
    assert (
        existing_session_response.json()["session_id"]
        == created_session_response.json()["session_id"]
    )

    upload_response = client.post(
        "/photos/upload",
        data={
            "session_key": "XYZHTTP001",
            "device_id": str(device["device_id"]),
            "capture_code": "main_gate_guest_001",
            "capture_sequence": "1",
            "custom_label": "Guest 001",
            "sort_order": "1",
        },
        files={"file": ("venue-defined-name.jpg", b"image bytes", "image/jpeg")},
    )
    assert upload_response.status_code == 201
    uploaded_photo = upload_response.json()
    assert uploaded_photo["photo_uid"]
    assert uploaded_photo["capture_code"] == "main_gate_guest_001"
    assert uploaded_photo["session_code"] == "XYZHTTP001"
    assert uploaded_photo["venue_slug"] == "local-test-venue"

    manifest_response = client.get(
        "/sessions/by-code/XYZHTTP001/manifest",
        params={"venue_id": 1},
    )
    assert manifest_response.status_code == 200
    manifest = manifest_response.json()
    assert manifest["photo_count"] == 1
    assert manifest["devices"][0]["device_uuid"] == "mobile-device-001"
    assert manifest["photos"][0]["file_url"] == f"/photos/{uploaded_photo['photo_uid']}/file"

    file_response = client.get(manifest["photos"][0]["file_url"])
    assert file_response.status_code == 200
    assert file_response.content == b"image bytes"

    saved_path = Path(uploaded_photo["saved_file_path"])
    assert saved_path.exists()


def test_create_session_still_rejects_duplicate_without_upsert(client: TestClient) -> None:
    device_response = client.post(
        "/devices/register",
        json={"venue_slug": "local-test-venue", "device_uuid": "mobile-device-002"},
    )
    device_id = device_response.json()["device_id"]

    payload = {"device_id": device_id, "session_key": "XYZHTTP002"}
    first_response = client.post("/sessions", json=payload)
    duplicate_response = client.post("/sessions", json=payload)

    assert first_response.status_code == 201
    assert duplicate_response.status_code == 409
