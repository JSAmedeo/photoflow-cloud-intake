import asyncio
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from starlette.datastructures import Headers
from starlette.responses import Response

from app.config import get_settings
from app.database import Base
from app.models import Venue
from app.routes.devices import (list_device_sessions, list_devices,
                                register_device)
from app.routes.photos import get_photo_file
from app.routes.photos import upload_photo as route_upload_photo
from app.routes.sessions import (create_session, get_session_manifest_by_code,
                                 get_session_summary_by_code,
                                 list_session_photos_by_code)
from app.routes.venues import create_venue
from app.schemas import (DeviceRegisterRequest, PhotoResponse,
                         SessionCreateRequest, VenueCreateRequest)


@pytest.fixture()
def db(tmp_path, monkeypatch) -> Session:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()

    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = testing_session()
    session.add(Venue(id=1, name="Local Test Venue", slug="local-test-venue"))
    session.commit()

    try:
        yield session
    finally:
        session.close()
        engine.dispose()
        get_settings.cache_clear()


def make_upload(filename: str, content: bytes = b"image bytes") -> UploadFile:
    return UploadFile(
        file=BytesIO(content),
        filename=filename,
        headers=Headers({"content-type": "image/jpeg"}),
    )


async def upload_photo(
    session_code: str | None,
    device_id: int,
    file: UploadFile,
    db: Session,
    **kwargs,
):
    return await route_upload_photo(
        device_id=device_id,
        file=file,
        response=Response(),
        session_code=session_code,
        db=db,
        **kwargs,
    )


def test_same_barcode_can_be_used_by_multiple_devices(db: Session) -> None:
    main_gate = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    panda = register_device(
        DeviceRegisterRequest(device_uuid="panda-encounter-phone"),
        db,
    )

    first_session = create_session(
        SessionCreateRequest(device_id=main_gate.id, session_code="XYZ123457"),
        db,
    )
    second_session = create_session(
        SessionCreateRequest(device_id=panda.id, session_code="XYZ123457"),
        db,
    )

    assert first_session.session_code == second_session.session_code
    assert first_session.device_id != second_session.device_id


def test_same_device_cannot_create_duplicate_barcode_session(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)

    with pytest.raises(HTTPException) as exc_info:
        create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)

    assert exc_info.value.status_code == 409


def test_create_session_accepts_session_key_alias_and_metadata(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    payload = SessionCreateRequest.model_validate(
        {
            "device_id": device.id,
            "session_key": "SmithFamily",
            "session_key_type": "custom",
            "display_label": "Smith Family",
        }
    )

    session = create_session(payload, db)

    assert session.session_code == "SmithFamily"
    assert session.session_key == "SmithFamily"
    assert session.session_key_type == "custom"
    assert session.display_label == "Smith Family"


def test_list_devices_returns_registered_devices(db: Session) -> None:
    register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone", display_name="Main Gate"),
        db,
    )
    register_device(
        DeviceRegisterRequest(device_uuid="panda-encounter-phone", display_name="Panda"),
        db,
    )

    devices = list_devices(db)

    assert [device.device_uuid for device in devices] == [
        "main-gate-phone",
        "panda-encounter-phone",
    ]


def test_list_device_sessions_includes_photo_counts(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone", display_name="Main Gate"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)
    asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_01.jpg"), db))
    asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_02.jpg"), db))

    sessions = list_device_sessions(device.id, db)

    assert len(sessions) == 1
    assert sessions[0].session_code == "XYZ123457"
    assert sessions[0].photo_count == 2
    assert sessions[0].first_upload_at is not None
    assert sessions[0].last_upload_at is not None


def test_list_device_sessions_returns_404_for_missing_device(db: Session) -> None:
    with pytest.raises(HTTPException) as exc_info:
        list_device_sessions(999, db)

    assert exc_info.value.status_code == 404


def test_barcode_photo_lookup_combines_devices_and_allows_sequence_collisions(
    db: Session,
) -> None:
    main_gate = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    panda = register_device(
        DeviceRegisterRequest(device_uuid="panda-encounter-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=main_gate.id, session_code="XYZ123457"), db)
    create_session(SessionCreateRequest(device_id=panda.id, session_code="XYZ123457"), db)

    asyncio.run(upload_photo("XYZ123457", main_gate.id, make_upload("XYZ123457_01.jpg"), db))
    asyncio.run(upload_photo("XYZ123457", panda.id, make_upload("XYZ123457_01.jpg"), db))

    photos = list_session_photos_by_code("XYZ123457", main_gate.venue_id, db)

    assert len(photos) == 2
    assert {photo.device_id for photo in photos} == {main_gate.id, panda.id}
    assert [photo.capture_sequence for photo in photos] == [1, 1]
    assert all(photo.session_code == "XYZ123457" for photo in photos)


def test_session_summary_reports_devices_counts_and_sequence_collisions(
    db: Session,
) -> None:
    main_gate = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone", display_name="Main Gate"),
        db,
    )
    panda = register_device(
        DeviceRegisterRequest(device_uuid="panda-encounter-phone", display_name="Panda"),
        db,
    )
    create_session(SessionCreateRequest(device_id=main_gate.id, session_code="XYZ123457"), db)
    create_session(SessionCreateRequest(device_id=panda.id, session_code="XYZ123457"), db)

    asyncio.run(upload_photo("XYZ123457", main_gate.id, make_upload("XYZ123457_01.jpg"), db))
    asyncio.run(upload_photo("XYZ123457", main_gate.id, make_upload("XYZ123457_02.jpg"), db))
    asyncio.run(upload_photo("XYZ123457", panda.id, make_upload("XYZ123457_01.jpg"), db))

    summary = get_session_summary_by_code("XYZ123457", main_gate.venue_id, db)

    assert summary.venue_id == main_gate.venue_id
    assert summary.session_code == "XYZ123457"
    assert summary.backend_session_count == 2
    assert summary.device_count == 2
    assert summary.photo_count == 3
    assert summary.first_upload_at is not None
    assert summary.last_upload_at is not None
    assert [(device.device_uuid, device.photo_count) for device in summary.devices] == [
        ("main-gate-phone", 2),
        ("panda-encounter-phone", 1),
    ]
    assert len(summary.sequence_collisions) == 1
    assert summary.sequence_collisions[0].capture_sequence == 1
    assert summary.sequence_collisions[0].photo_count == 2
    assert summary.sequence_collisions[0].device_ids == [main_gate.id, panda.id]
    assert summary.sequence_gaps == []


def test_session_manifest_includes_summary_photos_and_file_urls(db: Session) -> None:
    main_gate = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone", display_name="Main Gate"),
        db,
    )
    panda = register_device(
        DeviceRegisterRequest(device_uuid="panda-encounter-phone", display_name="Panda"),
        db,
    )
    create_session(SessionCreateRequest(device_id=main_gate.id, session_code="XYZ123457"), db)
    create_session(SessionCreateRequest(device_id=panda.id, session_code="XYZ123457"), db)

    main_photo = asyncio.run(
        upload_photo("XYZ123457", main_gate.id, make_upload("XYZ123457_01.jpg"), db)
    )
    panda_photo = asyncio.run(
        upload_photo("XYZ123457", panda.id, make_upload("XYZ123457_01.jpg"), db)
    )

    manifest = get_session_manifest_by_code("XYZ123457", main_gate.venue_id, db)

    assert manifest.venue_id == main_gate.venue_id
    assert manifest.session_code == "XYZ123457"
    assert manifest.backend_session_count == 2
    assert manifest.device_count == 2
    assert manifest.photo_count == 2
    assert [photo.capture_sequence for photo in manifest.photos] == [1, 1]
    assert {photo.photo_uid for photo in manifest.photos} == {
        main_photo.photo_uid,
        panda_photo.photo_uid,
    }
    assert all(photo.file_url == f"/api/v1/photos/{photo.photo_uid}/file" for photo in manifest.photos)
    assert all(photo.has_sequence_collision for photo in manifest.photos)
    assert all(
        photo.sequence_collision_device_ids == [main_gate.id, panda.id]
        for photo in manifest.photos
    )
    assert len(manifest.sequence_collisions) == 1
    assert manifest.sequence_collisions[0].capture_sequence == 1
    assert manifest.sequence_gaps == []


def test_session_manifest_reports_sequence_gaps(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone", display_name="Main Gate"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)

    asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_01.jpg"), db))
    asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_02.jpg"), db))
    asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_04.jpg"), db))
    asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_05.jpg"), db))

    manifest = get_session_manifest_by_code("XYZ123457", device.venue_id, db)

    assert len(manifest.sequence_gaps) == 1
    assert manifest.sequence_gaps[0].start_sequence == 1
    assert manifest.sequence_gaps[0].end_sequence == 5
    assert manifest.sequence_gaps[0].missing_sequences == [3]


def test_upload_accepts_user_defined_filename_format(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)

    photo = asyncio.run(upload_photo("XYZ123457", device.id, make_upload("thfhv_XYZ123457_01.jpg"), db))

    assert photo.original_filename == "thfhv_XYZ123457_01.jpg"
    assert photo.capture_code == "thfhv_XYZ123457_01"
    assert photo.capture_sequence == 1


def test_upload_accepts_explicit_capture_metadata_for_user_defined_filename(
    db: Session,
) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)

    photo = asyncio.run(
        upload_photo(
            "XYZ123457",
            device.id,
            make_upload("guest-selected-name.jpg"),
            capture_code="XYZ123457_01",
            capture_sequence=1,
            db=db,
        )
    )

    assert photo.original_filename == "guest-selected-name.jpg"
    assert photo.capture_code == "XYZ123457_01"
    assert photo.capture_sequence == 1


def test_upload_accepts_explicit_capture_code_that_does_not_start_with_session_key(
    db: Session,
) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)

    photo = asyncio.run(
        upload_photo(
            "XYZ123457",
            device.id,
            make_upload("guest-selected-name.jpg"),
            capture_code="main_gate_guest_001",
            capture_sequence=1,
            db=db,
        )
    )

    assert photo.capture_code == "main_gate_guest_001"
    assert photo.capture_sequence == 1


def test_upload_accepts_session_key_alias(
    db: Session,
) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="SmithFamily"), db)

    photo = asyncio.run(
        upload_photo(
            None,
            device.id,
            make_upload("guest-selected-name.jpg"),
            session_key="SmithFamily",
            db=db,
        )
    )

    assert photo.session_code == "SmithFamily"


def test_upload_accepts_custom_label_and_sort_order(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(
        SessionCreateRequest(
            device_id=device.id,
            session_code="SmithFamily",
            session_key_type="custom",
            display_label="Smith Family",
        ),
        db,
    )

    photo = asyncio.run(
        upload_photo(
            "SmithFamily",
            device.id,
            make_upload("guest-selected-name.jpg"),
            custom_label="SmithFamily_01",
            sort_order=1,
            db=db,
        )
    )

    assert photo.capture_code == "guest-selected-name"
    assert photo.capture_sequence is None
    assert photo.custom_label == "SmithFamily_01"
    assert photo.sort_order == 1


def test_get_photo_file_returns_file_response(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)
    photo = asyncio.run(
        upload_photo(
            "XYZ123457",
            device.id,
            make_upload("XYZ123457_01.jpg", content=b"download me"),
            db,
        )
    )

    response = get_photo_file(photo.photo_uid, db)

    assert photo.photo_uid
    assert Path(response.path) == Path(photo.saved_file_path)
    assert response.media_type == "image/jpeg"
    assert response.filename == "XYZ123457_01.jpg"


def test_get_photo_file_still_accepts_numeric_photo_id(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)
    photo = asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_01.jpg"), db))

    response = get_photo_file(str(photo.id), db)

    assert Path(response.path) == Path(photo.saved_file_path)


def test_photo_response_uses_explicit_photo_fields(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)
    photo = asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_01.jpg"), db))

    response = PhotoResponse.model_validate(photo)

    assert response.photo_id == photo.id
    assert response.photo_uid == photo.photo_uid
    assert response.session_id == photo.session_id
    assert response.device_id == photo.device_id


def test_get_photo_file_returns_404_for_missing_photo(db: Session) -> None:
    with pytest.raises(HTTPException) as exc_info:
        get_photo_file("missing-photo-uid", db)

    assert exc_info.value.status_code == 404


def test_get_photo_file_returns_404_for_missing_disk_file(db: Session) -> None:
    device = register_device(
        DeviceRegisterRequest(device_uuid="main-gate-phone"),
        db,
    )
    create_session(SessionCreateRequest(device_id=device.id, session_code="XYZ123457"), db)
    photo = asyncio.run(upload_photo("XYZ123457", device.id, make_upload("XYZ123457_01.jpg"), db))
    Path(photo.saved_file_path).unlink()

    with pytest.raises(HTTPException) as exc_info:
        get_photo_file(photo.id, db)

    assert exc_info.value.status_code == 404


def test_barcode_lookup_is_scoped_by_venue(db: Session) -> None:
    aquarium = create_venue(
        VenueCreateRequest(name="Downtown Aquarium", slug="downtown-aquarium"),
        db,
    )
    zoo_phone = register_device(
        DeviceRegisterRequest(device_uuid="zoo-main-gate", venue_id=1),
        db,
    )
    aquarium_phone = register_device(
        DeviceRegisterRequest(device_uuid="aquarium-main-gate", venue_id=aquarium.id),
        db,
    )
    create_session(SessionCreateRequest(device_id=zoo_phone.id, session_code="XYZ123457"), db)
    create_session(
        SessionCreateRequest(device_id=aquarium_phone.id, session_code="XYZ123457"),
        db,
    )

    asyncio.run(upload_photo("XYZ123457", zoo_phone.id, make_upload("XYZ123457_01.jpg"), db))
    asyncio.run(
        upload_photo("XYZ123457", aquarium_phone.id, make_upload("XYZ123457_01.jpg"), db)
    )

    zoo_photos = list_session_photos_by_code("XYZ123457", zoo_phone.venue_id, db)
    aquarium_photos = list_session_photos_by_code("XYZ123457", aquarium.id, db)

    assert len(zoo_photos) == 1
    assert len(aquarium_photos) == 1
    assert zoo_photos[0].device_id == zoo_phone.id
    assert aquarium_photos[0].device_id == aquarium_phone.id
    assert zoo_photos[0].venue_id == zoo_phone.venue_id
    assert aquarium_photos[0].venue_id == aquarium.id
