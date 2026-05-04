"""Protected JSON debug endpoints for LAN validation."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Device, Photo
from app.models import Session as PhotoSession
from app.routes.sessions import (
    build_session_manifest,
    get_sessions_by_code_or_404,
)

router = APIRouter(prefix="/debug", tags=["debug"])


def bounded_limit(limit: int) -> int:
    return max(1, min(limit, 100))


def photo_debug_payload(photo: Photo) -> dict:
    return {
        "photo_uid": photo.photo_uid,
        "uploaded_at": photo.uploaded_at,
        "venue_id": photo.venue_id,
        "device_id": photo.device_id,
        "station_name": photo.station_name or photo.device.station_name,
        "session_key": photo.session_key,
        "original_filename": photo.original_filename,
        "capture_code": photo.capture_code,
        "capture_sequence": photo.capture_sequence,
        "content_type": photo.content_type,
        "saved_file_path": photo.saved_file_path,
    }


def session_debug_payload(session: PhotoSession) -> dict:
    upload_times = [photo.uploaded_at for photo in session.photos]
    return {
        "session_id": session.id,
        "session_key": session.session_key,
        "device_id": session.device_id,
        "venue_id": session.venue_id,
        "station_name": session.device.station_name,
        "photo_count": len(session.photos),
        "created_at": session.created_at,
        "last_upload_at": max(upload_times) if upload_times else None,
    }


@router.get("/recent-uploads")
def recent_uploads(
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    photos = db.scalars(
        select(Photo).order_by(desc(Photo.uploaded_at), desc(Photo.id)).limit(bounded_limit(limit))
    ).all()
    return {
        "limit": bounded_limit(limit),
        "photos": [photo_debug_payload(photo) for photo in photos],
    }


@router.get("/recent-sessions")
def recent_sessions(
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    sessions = db.scalars(
        select(PhotoSession)
        .order_by(desc(PhotoSession.created_at), desc(PhotoSession.id))
        .limit(bounded_limit(limit))
    ).all()
    return {
        "limit": bounded_limit(limit),
        "sessions": [session_debug_payload(session) for session in sessions],
    }


@router.get("/session/{session_key}")
def debug_session(
    session_key: str,
    venue_id: int,
    db: Session = Depends(get_db),
) -> dict:
    sessions = get_sessions_by_code_or_404(venue_id, session_key, db)
    manifest = build_session_manifest(venue_id, session_key, sessions)
    return {
        "summary": {
            "venue_id": manifest.venue_id,
            "session_key": manifest.session_key,
            "backend_session_count": manifest.backend_session_count,
            "device_count": manifest.device_count,
            "photo_count": manifest.photo_count,
            "first_upload_at": manifest.first_upload_at,
            "last_upload_at": manifest.last_upload_at,
        },
        "devices": manifest.devices,
        "photos": manifest.photos,
        "sequence_diagnostics": {
            "sequence_collisions": manifest.sequence_collisions,
            "sequence_gaps": manifest.sequence_gaps,
        },
    }


@router.get("/device/{device_id}")
def debug_device(
    device_id: int,
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    device = db.get(Device, device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} was not found.",
        )

    recent_sessions_for_device = db.scalars(
        select(PhotoSession)
        .where(PhotoSession.device_id == device_id)
        .order_by(desc(PhotoSession.created_at), desc(PhotoSession.id))
        .limit(bounded_limit(limit))
    ).all()
    recent_uploads_for_device = db.scalars(
        select(Photo)
        .where(Photo.device_id == device_id)
        .order_by(desc(Photo.uploaded_at), desc(Photo.id))
        .limit(bounded_limit(limit))
    ).all()

    last_session_created_at = db.scalar(
        select(func.max(PhotoSession.created_at)).where(PhotoSession.device_id == device_id)
    )
    last_photo_uploaded_at = db.scalar(
        select(func.max(Photo.uploaded_at)).where(Photo.device_id == device_id)
    )

    return {
        "device": {
            "device_id": device.id,
            "venue_id": device.venue_id,
            "venue_slug": device.venue_slug,
            "device_uuid": device.device_uuid,
            "display_name": device.display_name,
            "app_version": device.app_version,
            "device_model": device.device_model,
            "android_version": device.android_version,
            "station_name": device.station_name,
            "registered_at": device.registered_at,
        },
        "recent_sessions": [
            session_debug_payload(session) for session in recent_sessions_for_device
        ],
        "recent_uploads": [photo_debug_payload(photo) for photo in recent_uploads_for_device],
        "last_activity": {
            "last_session_created_at": last_session_created_at,
            "last_photo_uploaded_at": last_photo_uploaded_at,
        },
    }
