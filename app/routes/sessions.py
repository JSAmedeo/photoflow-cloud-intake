"""Photography session endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Device, Photo
from app.models import Session as PhotoSession
from app.schemas import (ManifestPhotoResponse, PhotoResponse,
                         SequenceCollisionSummary, SequenceGapSummary,
                         SessionCreateRequest, SessionDeviceSummary,
                         SessionManifestResponse, SessionResponse,
                         SessionSummaryResponse)
from app.config import get_settings
from app.repositories.session_repository import SessionRepository
from app.services.manifest_service import ManifestService
from app.services.session_service import SessionService
from app.services.storage_service import get_storage_service

router = APIRouter(prefix="/sessions", tags=["sessions"])
logger = logging.getLogger(__name__)
PHOTO_FILE_URL_PREFIX = "/api/v1/photos"


def sort_photos_by_capture_sequence(photos: list[Photo]) -> list[Photo]:
    return sorted(
        photos,
        key=lambda photo: (
            photo.sort_order is None,
            photo.sort_order or 0,
            photo.capture_sequence is None,
            photo.capture_sequence or 0,
            photo.uploaded_at,
        ),
    )


def get_sessions_by_code_or_404(
    venue_id: int,
    session_code: str,
    db: Session,
) -> list[PhotoSession]:
    sessions = db.scalars(
        select(PhotoSession)
        .join(Device)
        .where(
            Device.venue_id == venue_id,
            PhotoSession.session_code == session_code,
        )
    ).all()
    if not sessions:
        logger.warning(
            "Session lookup failed: venue_id=%s session_code=%s",
            venue_id,
            session_code,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_code} was not found for venue {venue_id}.",
        )

    return sessions


def build_session_summary(
    venue_id: int,
    session_code: str,
    sessions: list[PhotoSession],
) -> SessionSummaryResponse:
    photos = [photo for session in sessions for photo in session.photos]
    uploaded_times = [photo.uploaded_at for photo in photos]
    device_ids = {session.device_id for session in sessions}

    device_summaries = []
    for session in sessions:
        session_photos = session.photos
        session_uploads = [photo.uploaded_at for photo in session_photos]
        device_summaries.append(
            SessionDeviceSummary(
                device_id=session.device_id,
                venue_id=session.device.venue_id,
                venue_slug=session.device.venue_slug,
                device_uuid=session.device.device_uuid,
                display_name=session.device.display_name,
                session_id=session.id,
                session_key_type=session.session_key_type,
                display_label=session.display_label,
                photo_count=len(session_photos),
                first_upload_at=min(session_uploads) if session_uploads else None,
                last_upload_at=max(session_uploads) if session_uploads else None,
            )
        )

    sequence_groups: dict[int, list[Photo]] = {}
    for photo in photos:
        if photo.capture_sequence is None:
            continue
        sequence_groups.setdefault(photo.capture_sequence, []).append(photo)

    sequence_collisions = [
        SequenceCollisionSummary(
            capture_sequence=sequence,
            photo_count=len(sequence_photos),
            device_ids=sorted({photo.device_id for photo in sequence_photos}),
        )
        for sequence, sequence_photos in sorted(sequence_groups.items())
        if len(sequence_photos) > 1
    ]
    observed_sequences = sorted(sequence_groups)
    sequence_gaps = []
    if observed_sequences:
        start_sequence = observed_sequences[0]
        end_sequence = observed_sequences[-1]
        missing_sequences = [
            sequence
            for sequence in range(start_sequence, end_sequence + 1)
            if sequence not in sequence_groups
        ]
        if missing_sequences:
            sequence_gaps.append(
                SequenceGapSummary(
                    start_sequence=start_sequence,
                    end_sequence=end_sequence,
                    missing_sequences=missing_sequences,
                )
            )

    return SessionSummaryResponse(
        venue_id=venue_id,
        session_code=session_code,
        session_key=session_code,
        backend_session_count=len(sessions),
        device_count=len(device_ids),
        photo_count=len(photos),
        first_upload_at=min(uploaded_times) if uploaded_times else None,
        last_upload_at=max(uploaded_times) if uploaded_times else None,
        devices=sorted(device_summaries, key=lambda item: item.device_id),
        sequence_collisions=sequence_collisions,
        sequence_gaps=sequence_gaps,
    )


def build_session_manifest(
    venue_id: int,
    session_code: str,
    sessions: list[PhotoSession],
) -> SessionManifestResponse:
    storage_service = get_storage_service(get_settings().upload_dir)
    return ManifestService(storage_service).get_manifest_by_session_key(venue_id, session_code, sessions)


def get_existing_device_session(
    payload: SessionCreateRequest,
    db: Session,
) -> PhotoSession | None:
    return SessionRepository(db).get_for_device_key(payload.device_id, payload.session_code)


def build_session_from_payload(payload: SessionCreateRequest) -> PhotoSession:
    return PhotoSession(
        device_id=payload.device_id,
        session_code=payload.session_code,
        session_key_type=payload.session_key_type,
        display_label=payload.display_label or payload.session_code,
        external_session_id=payload.session_code,
        notes=payload.notes,
    )


def validate_session_device(payload: SessionCreateRequest, db: Session) -> Device:
    return SessionService(db).validate_session_device(payload)


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(payload: SessionCreateRequest, db: Session = Depends(get_db)) -> PhotoSession:
    return SessionService(db).create_session(payload)


@router.post("/upsert", response_model=SessionResponse)
def upsert_session(payload: SessionCreateRequest, db: Session = Depends(get_db)) -> PhotoSession:
    return SessionService(db).upsert_session(payload)


@router.get("/by-code/{session_code}/photos", response_model=list[PhotoResponse])
def list_session_photos_by_code(
    session_code: str,
    venue_id: int,
    db: Session = Depends(get_db),
) -> list[Photo]:
    sessions = get_sessions_by_code_or_404(venue_id, session_code, db)
    photos = [photo for session in sessions for photo in session.photos]
    sorted_photos = sort_photos_by_capture_sequence(photos)
    logger.info(
        "Listed %s photos for venue_id=%s session_code=%s",
        len(sorted_photos),
        venue_id,
        session_code,
    )
    return sorted_photos


@router.get("/by-code/{session_code}/manifest", response_model=SessionManifestResponse)
def get_session_manifest_by_code(
    session_code: str,
    venue_id: int,
    db: Session = Depends(get_db),
) -> SessionManifestResponse:
    sessions = get_sessions_by_code_or_404(venue_id, session_code, db)
    manifest = build_session_manifest(venue_id, session_code, sessions)
    logger.info(
        "manifest_requested status_code=%s venue_id=%s session_key=%s photo_count=%s",
        status.HTTP_200_OK,
        venue_id,
        session_code,
        manifest.photo_count,
    )
    return manifest


@router.get("/by-code/{session_code}", response_model=SessionSummaryResponse)
def get_session_summary_by_code(
    session_code: str,
    venue_id: int,
    db: Session = Depends(get_db),
) -> SessionSummaryResponse:
    sessions = get_sessions_by_code_or_404(venue_id, session_code, db)
    summary = build_session_summary(venue_id, session_code, sessions)
    logger.info(
        "Built summary for venue_id=%s session_code=%s photo_count=%s",
        venue_id,
        session_code,
        summary.photo_count,
    )
    return summary


@router.get("/{session_id}/photos", response_model=list[PhotoResponse])
def list_session_photos(session_id: int, db: Session = Depends(get_db)) -> list[Photo]:
    session = db.get(PhotoSession, session_id)
    if not session:
        logger.warning("Photo list requested for missing session_id=%s", session_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session {session_id} was not found.",
        )

    sorted_photos = sort_photos_by_capture_sequence(session.photos)
    logger.info("Listed %s photos for session_id=%s", len(sorted_photos), session_id)
    return sorted_photos
