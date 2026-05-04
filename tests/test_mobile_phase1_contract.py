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
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PHOTOFLOW_API_KEY", "")
    monkeypatch.delenv("API_KEY", raising=False)
    get_settings.cache_clear()

    engine = create_engine(
        f"sqlite:///{tmp_path / 'mobile-contract.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    seed_session = testing_session()
    seed_session.add_all(
        [
            Venue(
                id=1,
                name="Local Test Venue",
                slug="local-test-venue",
                setup_code="LOCAL-TEST-VENUE",
            ),
            Venue(
                id=2,
                name="Second Venue",
                slug="second-venue",
                setup_code="SECOND-VENUE",
            ),
        ]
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
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("PHOTOFLOW_API_KEY", "staging-secret")
    monkeypatch.delenv("API_KEY", raising=False)
    get_settings.cache_clear()

    engine = create_engine(
        f"sqlite:///{tmp_path / 'mobile-contract-protected.db'}",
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


def register_device(
    client: TestClient,
    device_uuid: str = "android-device-001",
    setup_code: str = "LOCAL-TEST-VENUE",
) -> dict:
    response = client.post(
        "/api/v1/devices/register-with-setup-code",
        json={
            "setup_code": setup_code,
            "device_uuid": device_uuid,
            "display_name": device_uuid,
            "app_version": "1.0.0",
            "device_model": "Pixel",
            "android_version": "15",
            "station_name": "Main Gate",
        },
    )
    assert response.status_code == 201
    return response.json()


def upsert_session(client: TestClient, device_id: int, session_key: str = "BARCODE-001") -> dict:
    response = client.post(
        "/api/v1/sessions/upsert",
        json={
            "device_id": device_id,
            "session_key": session_key,
            "session_key_type": "barcode",
            "display_label": session_key,
        },
    )
    assert response.status_code == 200
    return response.json()


def upload_photo(
    client: TestClient,
    device_id: int,
    session_key: str = "BARCODE-001",
    *,
    filename: str = "guest-selected-name.jpg",
    image_bytes: bytes = b"image bytes",
    **fields,
):
    payload = {
        "session_key": session_key,
        "device_id": str(device_id),
        "idempotency_key": fields.pop("idempotency_key", "idem-001"),
        "local_photo_id": fields.pop("local_photo_id", "local-photo-001"),
        "app_version": fields.pop("app_version", "1.0.0"),
        "device_model": fields.pop("device_model", "Pixel"),
        "android_version": fields.pop("android_version", "15"),
        "station_name": fields.pop("station_name", "Main Gate"),
    }
    payload.update({key: str(value) for key, value in fields.items() if value is not None})
    return client.post(
        "/api/v1/photos/upload",
        data=payload,
        files={"file": (filename, image_bytes, "image/jpeg")},
    )


def test_device_registration_new_device(client: TestClient) -> None:
    device = register_device(client)

    assert device["device_id"] == 1
    assert device["venue_id"] == 1
    assert device["venue_slug"] == "local-test-venue"
    assert device["device_uuid"] == "android-device-001"


def test_device_registration_idempotent_by_uuid(client: TestClient) -> None:
    first = register_device(client, "android-device-001")
    second = register_device(client, "android-device-001")

    assert second["device_id"] == first["device_id"]
    assert second["device_uuid"] == first["device_uuid"]


def test_device_registration_with_same_uuid_does_not_duplicate(client: TestClient) -> None:
    register_device(client, "android-device-001")
    register_device(client, "android-device-001")

    response = client.get("/api/v1/devices")

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_device_registration_invalid_setup_code(client: TestClient) -> None:
    response = client.post(
        "/api/v1/devices/register-with-setup-code",
        json={"setup_code": "NOPE", "device_uuid": "android-device-001"},
    )

    assert response.status_code == 404
    assert "setup code" in response.json()["detail"]


def test_device_registration_missing_required_fields(client: TestClient) -> None:
    response = client.post(
        "/api/v1/devices/register-with-setup-code",
        json={"setup_code": "LOCAL-TEST-VENUE"},
    )

    assert response.status_code == 422


def test_device_registration_requires_api_key_when_configured(
    protected_client: TestClient,
) -> None:
    health_response = protected_client.get("/api/v1/health")
    missing_key_response = protected_client.post(
        "/api/v1/devices/register-with-setup-code",
        json={"setup_code": "LOCAL-TEST-VENUE", "device_uuid": "android-device-001"},
    )
    wrong_key_response = protected_client.post(
        "/api/v1/devices/register-with-setup-code",
        headers={"X-PhotoFlow-Api-Key": "wrong"},
        json={"setup_code": "LOCAL-TEST-VENUE", "device_uuid": "android-device-001"},
    )
    correct_key_response = protected_client.post(
        "/api/v1/devices/register-with-setup-code",
        headers={"X-PhotoFlow-Api-Key": "staging-secret"},
        json={"setup_code": "LOCAL-TEST-VENUE", "device_uuid": "android-device-001"},
    )

    assert health_response.status_code == 200
    assert missing_key_response.status_code == 401
    assert wrong_key_response.status_code == 401
    assert correct_key_response.status_code == 201


def test_session_upsert_first_scan_creates_session(client: TestClient) -> None:
    device = register_device(client)

    session = upsert_session(client, device["device_id"], "SCAN-001")

    assert session["session_key"] == "SCAN-001"
    assert session["device_id"] == device["device_id"]
    assert session["venue_id"] == device["venue_id"]


def test_session_upsert_same_device_same_session_key_returns_existing(
    client: TestClient,
) -> None:
    device = register_device(client)
    first = upsert_session(client, device["device_id"], "SCAN-001")
    second = upsert_session(client, device["device_id"], "SCAN-001")

    assert second["session_id"] == first["session_id"]


def test_session_upsert_same_session_key_different_devices_creates_separate_backend_sessions(
    client: TestClient,
) -> None:
    first_device = register_device(client, "android-device-001")
    second_device = register_device(client, "android-device-002")

    first = upsert_session(client, first_device["device_id"], "SHARED-001")
    second = upsert_session(client, second_device["device_id"], "SHARED-001")

    assert first["session_id"] != second["session_id"]
    assert first["session_key"] == second["session_key"] == "SHARED-001"


def test_session_upsert_same_barcode_same_venue_aggregates_correctly(
    client: TestClient,
) -> None:
    first_device = register_device(client, "android-device-001")
    second_device = register_device(client, "android-device-002")
    upsert_session(client, first_device["device_id"], "SHARED-001")
    upsert_session(client, second_device["device_id"], "SHARED-001")
    upload_photo(
        client,
        first_device["device_id"],
        "SHARED-001",
        idempotency_key="idem-1",
        local_photo_id="local-1",
        capture_code="capture-1",
        capture_sequence=1,
    )
    upload_photo(
        client,
        second_device["device_id"],
        "SHARED-001",
        idempotency_key="idem-2",
        local_photo_id="local-2",
        capture_code="capture-2",
        capture_sequence=2,
    )

    response = client.get("/api/v1/sessions/by-code/SHARED-001/manifest", params={"venue_id": 1})

    assert response.status_code == 200
    manifest = response.json()
    assert manifest["backend_session_count"] == 2
    assert manifest["device_count"] == 2
    assert manifest["photo_count"] == 2


def test_session_upsert_same_barcode_different_venues_stays_separate(
    client: TestClient,
) -> None:
    first_device = register_device(client, "android-device-001", "LOCAL-TEST-VENUE")
    second_device = register_device(client, "android-device-002", "SECOND-VENUE")
    upsert_session(client, first_device["device_id"], "SHARED-001")
    upsert_session(client, second_device["device_id"], "SHARED-001")
    upload_photo(
        client,
        first_device["device_id"],
        "SHARED-001",
        idempotency_key="idem-1",
        local_photo_id="local-1",
        capture_code="capture-1",
        capture_sequence=1,
    )
    upload_photo(
        client,
        second_device["device_id"],
        "SHARED-001",
        idempotency_key="idem-2",
        local_photo_id="local-2",
        capture_code="capture-2",
        capture_sequence=1,
    )

    first_manifest = client.get(
        "/api/v1/sessions/by-code/SHARED-001/manifest",
        params={"venue_id": first_device["venue_id"]},
    )
    second_manifest = client.get(
        "/api/v1/sessions/by-code/SHARED-001/manifest",
        params={"venue_id": second_device["venue_id"]},
    )

    assert first_manifest.json()["photo_count"] == 1
    assert second_manifest.json()["photo_count"] == 1
    assert first_manifest.json()["photos"][0]["venue_id"] == first_device["venue_id"]
    assert second_manifest.json()["photos"][0]["venue_id"] == second_device["venue_id"]


def test_upload_new_photo_returns_201(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(client, device["device_id"])

    assert response.status_code == 201
    assert response.json()["photo_uid"]


def test_upload_same_idempotency_key_returns_existing_photo_200(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])
    first = upload_photo(client, device["device_id"], idempotency_key="same-idem")
    retry = upload_photo(
        client,
        device["device_id"],
        idempotency_key="same-idem",
        local_photo_id="different-local",
        capture_code="different-capture",
    )

    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["photo_uid"] == first.json()["photo_uid"]


def test_upload_same_local_photo_id_returns_existing_photo_200(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])
    first = upload_photo(client, device["device_id"], local_photo_id="same-local")
    retry = upload_photo(
        client,
        device["device_id"],
        idempotency_key="different-idem",
        local_photo_id="same-local",
        capture_code="different-capture",
    )

    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["photo_uid"] == first.json()["photo_uid"]


def test_upload_same_capture_code_same_session_returns_existing_photo_200(
    client: TestClient,
) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])
    first = upload_photo(client, device["device_id"], capture_code="same-capture")
    retry = upload_photo(
        client,
        device["device_id"],
        idempotency_key="different-idem",
        local_photo_id="different-local",
        capture_code="same-capture",
    )

    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["photo_uid"] == first.json()["photo_uid"]


def test_upload_custom_filename_without_barcode_pattern_is_accepted(
    client: TestClient,
) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(client, device["device_id"], filename="guest-selected-name.jpg")

    assert response.status_code == 201
    assert response.json()["original_filename"] == "guest-selected-name.jpg"
    assert response.json()["capture_code"] == "guest-selected-name"


def test_upload_stores_capture_metadata_when_provided(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(
        client,
        device["device_id"],
        filename="venue-custom-name.jpg",
        capture_code="manual-capture",
        capture_sequence=7,
        sort_order=7,
        upload_source_path="/storage/emulated/0/DCIM/manual.jpg",
        custom_label="Guest 7",
    )

    body = response.json()
    assert response.status_code == 201
    assert body["capture_code"] == "manual-capture"
    assert body["capture_sequence"] == 7
    assert body["sort_order"] == 7
    assert body["upload_source_path"] == "/storage/emulated/0/DCIM/manual.jpg"
    assert body["custom_label"] == "Guest 7"


def test_upload_infers_capture_sequence_from_trailing_number_when_metadata_missing(
    client: TestClient,
) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])

    response = upload_photo(client, device["device_id"], filename="custom-name_042.jpg")

    assert response.status_code == 201
    assert response.json()["capture_sequence"] == 42
    assert response.json()["sort_order"] == 42


def test_upload_does_not_require_barcode_filename_format(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"], "BARCODE-001")

    response = upload_photo(client, device["device_id"], "BARCODE-001", filename="IMG_20260503.jpg")

    assert response.status_code == 201


def test_upload_multiple_devices_same_sequence_reports_diagnostic_not_error(
    client: TestClient,
) -> None:
    first_device = register_device(client, "android-device-001")
    second_device = register_device(client, "android-device-002")
    upsert_session(client, first_device["device_id"], "SHARED-001")
    upsert_session(client, second_device["device_id"], "SHARED-001")

    first = upload_photo(
        client,
        first_device["device_id"],
        "SHARED-001",
        idempotency_key="idem-1",
        local_photo_id="local-1",
        capture_code="capture-1",
        capture_sequence=1,
    )
    second = upload_photo(
        client,
        second_device["device_id"],
        "SHARED-001",
        idempotency_key="idem-2",
        local_photo_id="local-2",
        capture_code="capture-2",
        capture_sequence=1,
    )
    manifest = client.get("/api/v1/sessions/by-code/SHARED-001/manifest", params={"venue_id": 1})

    assert first.status_code == 201
    assert second.status_code == 201
    assert manifest.json()["sequence_collisions"][0]["capture_sequence"] == 1


def test_photo_file_retrieval_by_photo_uid(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"])
    upload = upload_photo(client, device["device_id"], image_bytes=b"download me")
    photo_uid = upload.json()["photo_uid"]

    response = client.get(f"/api/v1/photos/{photo_uid}/file")

    assert response.status_code == 200
    assert response.content == b"download me"


def test_barcode_manifest_includes_summary_devices_diagnostics_and_photos(
    client: TestClient,
) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"], "MANIFEST-001")
    upload_photo(
        client,
        device["device_id"],
        "MANIFEST-001",
        capture_code="capture-1",
        capture_sequence=1,
    )
    upload_photo(
        client,
        device["device_id"],
        "MANIFEST-001",
        idempotency_key="idem-2",
        local_photo_id="local-2",
        capture_code="capture-3",
        capture_sequence=3,
    )

    response = client.get("/api/v1/sessions/by-code/MANIFEST-001/manifest", params={"venue_id": 1})

    manifest = response.json()
    assert response.status_code == 200
    assert manifest["photo_count"] == 2
    assert manifest["devices"][0]["device_id"] == device["device_id"]
    assert manifest["sequence_gaps"][0]["missing_sequences"] == [2]
    assert manifest["photos"][0]["file_url"].startswith("/api/v1/photos/")


def test_barcode_manifest_multiple_devices_same_barcode(client: TestClient) -> None:
    first_device = register_device(client, "android-device-001")
    second_device = register_device(client, "android-device-002")
    upsert_session(client, first_device["device_id"], "MANIFEST-001")
    upsert_session(client, second_device["device_id"], "MANIFEST-001")
    upload_photo(
        client,
        first_device["device_id"],
        "MANIFEST-001",
        idempotency_key="idem-1",
        local_photo_id="local-1",
        capture_code="capture-1",
        capture_sequence=1,
    )
    upload_photo(
        client,
        second_device["device_id"],
        "MANIFEST-001",
        idempotency_key="idem-2",
        local_photo_id="local-2",
        capture_code="capture-2",
        capture_sequence=2,
    )

    response = client.get("/api/v1/sessions/by-code/MANIFEST-001/manifest", params={"venue_id": 1})

    assert response.status_code == 200
    assert response.json()["device_count"] == 2
    assert response.json()["photo_count"] == 2


def test_barcode_manifest_requires_venue_id(client: TestClient) -> None:
    response = client.get("/api/v1/sessions/by-code/MANIFEST-001/manifest")

    assert response.status_code == 422


def test_barcode_manifest_sequence_collision_diagnostic(client: TestClient) -> None:
    first_device = register_device(client, "android-device-001")
    second_device = register_device(client, "android-device-002")
    upsert_session(client, first_device["device_id"], "MANIFEST-001")
    upsert_session(client, second_device["device_id"], "MANIFEST-001")
    upload_photo(
        client,
        first_device["device_id"],
        "MANIFEST-001",
        idempotency_key="idem-1",
        local_photo_id="local-1",
        capture_code="capture-1",
        capture_sequence=1,
    )
    upload_photo(
        client,
        second_device["device_id"],
        "MANIFEST-001",
        idempotency_key="idem-2",
        local_photo_id="local-2",
        capture_code="capture-2",
        capture_sequence=1,
    )

    response = client.get("/api/v1/sessions/by-code/MANIFEST-001/manifest", params={"venue_id": 1})

    collision = response.json()["sequence_collisions"][0]
    assert collision["capture_sequence"] == 1
    assert collision["photo_count"] == 2


def test_barcode_manifest_sequence_gap_diagnostic(client: TestClient) -> None:
    device = register_device(client)
    upsert_session(client, device["device_id"], "MANIFEST-001")
    upload_photo(client, device["device_id"], "MANIFEST-001", capture_code="capture-1", capture_sequence=1)
    upload_photo(
        client,
        device["device_id"],
        "MANIFEST-001",
        idempotency_key="idem-3",
        local_photo_id="local-3",
        capture_code="capture-3",
        capture_sequence=3,
    )

    response = client.get("/api/v1/sessions/by-code/MANIFEST-001/manifest", params={"venue_id": 1})

    assert response.json()["sequence_gaps"][0]["missing_sequences"] == [2]


def test_barcode_photos_returns_all_photos_across_devices(client: TestClient) -> None:
    first_device = register_device(client, "android-device-001")
    second_device = register_device(client, "android-device-002")
    upsert_session(client, first_device["device_id"], "PHOTOS-001")
    upsert_session(client, second_device["device_id"], "PHOTOS-001")
    upload_photo(
        client,
        first_device["device_id"],
        "PHOTOS-001",
        idempotency_key="idem-1",
        local_photo_id="local-1",
        capture_code="capture-1",
        capture_sequence=1,
    )
    upload_photo(
        client,
        second_device["device_id"],
        "PHOTOS-001",
        idempotency_key="idem-2",
        local_photo_id="local-2",
        capture_code="capture-2",
        capture_sequence=2,
    )

    response = client.get("/api/v1/sessions/by-code/PHOTOS-001/photos", params={"venue_id": 1})

    assert response.status_code == 200
    assert len(response.json()) == 2
