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


def test_real_http_mobile_intake_workflow(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    device_response = client.post(
        "/api/v1/devices/register",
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
    created_session_response = client.post("/api/v1/sessions/upsert", json=session_payload)
    existing_session_response = client.post("/api/v1/sessions/upsert", json=session_payload)

    assert created_session_response.status_code == 200
    assert existing_session_response.status_code == 200
    assert (
        existing_session_response.json()["session_id"]
        == created_session_response.json()["session_id"]
    )

    upload_response = client.post(
        "/api/v1/photos/upload",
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
        "/api/v1/sessions/by-code/XYZHTTP001/manifest",
        params={"venue_id": 1},
    )
    assert manifest_response.status_code == 200
    manifest = manifest_response.json()
    assert manifest["photo_count"] == 1
    assert manifest["sequence_gaps"] == []
    assert manifest["devices"][0]["device_uuid"] == "mobile-device-001"
    assert manifest["photos"][0]["file_url"] == f"/api/v1/photos/{uploaded_photo['photo_uid']}/file"

    file_response = client.get(manifest["photos"][0]["file_url"])
    assert file_response.status_code == 200
    assert file_response.content == b"image bytes"

    saved_path = Path(uploaded_photo["saved_file_path"])
    assert saved_path.exists()


def test_create_session_still_rejects_duplicate_without_upsert(client: TestClient) -> None:
    device_response = client.post(
        "/api/v1/devices/register",
        json={"venue_slug": "local-test-venue", "device_uuid": "mobile-device-002"},
    )
    device_id = device_response.json()["device_id"]

    payload = {"device_id": device_id, "session_key": "XYZHTTP002"}
    first_response = client.post("/api/v1/sessions", json=payload)
    duplicate_response = client.post("/api/v1/sessions", json=payload)

    assert first_response.status_code == 201
    assert duplicate_response.status_code == 409


def test_setup_code_registration_and_idempotent_upload_retry(client: TestClient) -> None:
    device_response = client.post(
        "/api/v1/devices/register-with-setup-code",
        json={
            "setup_code": "LOCAL-TEST-VENUE",
            "device_uuid": "mobile-device-003",
            "display_name": "Panda Phone",
            "app_version": "1.2.3",
            "device_model": "Pixel Tablet",
            "android_version": "15",
            "station_name": "Panda Encounter",
        },
    )
    assert device_response.status_code == 201
    device = device_response.json()
    assert device["venue_slug"] == "local-test-venue"
    assert device["app_version"] == "1.2.3"
    assert device["station_name"] == "Panda Encounter"

    session_response = client.post(
        "/api/v1/sessions/upsert",
        json={"device_id": device["device_id"], "session_key": "XYZHTTP003"},
    )
    assert session_response.status_code == 200

    upload_payload = {
        "session_key": "XYZHTTP003",
        "device_id": str(device["device_id"]),
        "capture_code": "phone-local-capture-001",
        "capture_sequence": "1",
        "idempotency_key": "mobile-device-003:local-photo-001",
        "local_photo_id": "local-photo-001",
        "upload_source_path": "/storage/photos/local-photo-001.jpg",
        "app_version": "1.2.3",
        "device_model": "Pixel Tablet",
        "android_version": "15",
        "station_name": "Panda Encounter",
    }
    first_upload = client.post(
        "/api/v1/photos/upload",
        data=upload_payload,
        files={"file": ("panda_custom_001.jpg", b"image bytes", "image/jpeg")},
    )
    retry_upload = client.post(
        "/api/v1/photos/upload",
        data=upload_payload,
        files={"file": ("panda_custom_001.jpg", b"image bytes", "image/jpeg")},
    )

    assert first_upload.status_code == 201
    assert retry_upload.status_code == 200
    assert retry_upload.json()["photo_uid"] == first_upload.json()["photo_uid"]
    assert retry_upload.json()["idempotency_key"] == "mobile-device-003:local-photo-001"
    assert retry_upload.json()["local_photo_id"] == "local-photo-001"


def test_legacy_unversioned_routes_still_work_during_transition(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
