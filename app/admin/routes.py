"""Server-rendered internal admin pages for LAN testing."""

from pathlib import Path
from secrets import compare_digest
from typing import Annotated

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Device, Photo
from app.models import Session as PhotoSession
from app.routes.debug import photo_debug_payload, session_debug_payload
from app.routes.photos import get_photo_by_uid_or_id
from app.routes.sessions import (
    build_session_manifest,
    get_sessions_by_code_or_404,
)
from app.routes.status import get_status
from app.security import ADMIN_COOKIE_NAME

router = APIRouter(prefix="/admin", tags=["admin"])
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
ADMIN_COOKIE_MAX_AGE_SECONDS = 60 * 60


def bounded_limit(limit: int) -> int:
    return max(1, min(limit, 100))


def require_admin_access(
    api_key: Annotated[str | None, Query()] = None,
    admin_cookie: Annotated[str | None, Cookie(alias=ADMIN_COOKIE_NAME)] = None,
) -> None:
    expected_api_key = get_settings().api_key
    if not expected_api_key:
        return

    provided_key = api_key or admin_cookie
    if not provided_key or not compare_digest(provided_key, expected_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid PhotoFlow admin key.",
        )


def render(
    request: Request,
    template_name: str,
    context: dict,
):
    template_response = templates.TemplateResponse(
        request,
        template_name,
        {
            "service_name": get_settings().app_name,
            **context,
        },
    )
    expected_api_key = get_settings().api_key
    query_api_key = request.query_params.get("api_key")
    if expected_api_key and query_api_key and compare_digest(query_api_key, expected_api_key):
        template_response.set_cookie(
            key=ADMIN_COOKIE_NAME,
            value=query_api_key,
            max_age=ADMIN_COOKIE_MAX_AGE_SECONDS,
            httponly=True,
            samesite="lax",
        )
    return template_response


def recent_uploads(db: Session, limit: int) -> list[Photo]:
    return list(
        db.scalars(
            select(Photo)
            .order_by(desc(Photo.uploaded_at), desc(Photo.id))
            .limit(bounded_limit(limit))
        ).all()
    )


def recent_sessions(db: Session, limit: int) -> list[PhotoSession]:
    return list(
        db.scalars(
            select(PhotoSession)
            .order_by(desc(PhotoSession.created_at), desc(PhotoSession.id))
            .limit(bounded_limit(limit))
        ).all()
    )


def device_last_activity(db: Session, device_id: int) -> dict:
    return {
        "last_session_created_at": db.scalar(
            select(func.max(PhotoSession.created_at)).where(PhotoSession.device_id == device_id)
        ),
        "last_photo_uploaded_at": db.scalar(
            select(func.max(Photo.uploaded_at)).where(Photo.device_id == device_id)
        ),
    }


@router.get("", dependencies=[Depends(require_admin_access)])
def admin_home(request: Request, db: Session = Depends(get_db)):
    status_payload = get_status(db)
    uploads = recent_uploads(db, 5)
    sessions = recent_sessions(db, 5)
    return render(
        request,
        "index.html",
        {
            "title": "Admin",
            "status": status_payload,
            "recent_uploads": uploads,
            "recent_sessions": sessions,
        },
    )


@router.get("/status", dependencies=[Depends(require_admin_access)])
def admin_status(request: Request, db: Session = Depends(get_db)):
    return render(
        request,
        "status.html",
        {
            "title": "Status",
            "status": get_status(db),
        },
    )


@router.get("/uploads", dependencies=[Depends(require_admin_access)])
def admin_uploads(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    uploads = recent_uploads(db, limit)
    return render(
        request,
        "uploads.html",
        {
            "title": "Recent Uploads",
            "limit": bounded_limit(limit),
            "uploads": [photo_debug_payload(photo) for photo in uploads],
        },
    )


@router.get("/sessions", dependencies=[Depends(require_admin_access)])
def admin_sessions(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    sessions = recent_sessions(db, limit)
    return render(
        request,
        "sessions.html",
        {
            "title": "Recent Sessions",
            "limit": bounded_limit(limit),
            "sessions": [session_debug_payload(session) for session in sessions],
        },
    )


@router.get("/sessions/search", dependencies=[Depends(require_admin_access)])
def admin_session_search(
    session_key: str,
    venue_id: int = 1,
):
    return RedirectResponse(
        url=f"/admin/sessions/{session_key}?venue_id={venue_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/sessions/{session_key}", dependencies=[Depends(require_admin_access)])
def admin_session_detail(
    request: Request,
    session_key: str,
    venue_id: int = Query(default=1),
    db: Session = Depends(get_db),
):
    sessions = get_sessions_by_code_or_404(venue_id, session_key, db)
    manifest = build_session_manifest(venue_id, session_key, sessions)
    return render(
        request,
        "session_detail.html",
        {
            "title": f"Session {session_key}",
            "manifest": manifest,
        },
    )


@router.get("/devices", dependencies=[Depends(require_admin_access)])
def admin_devices(request: Request, db: Session = Depends(get_db)):
    devices = list(db.scalars(select(Device).order_by(Device.id)).all())
    device_rows = [
        {
            "device": device,
            **device_last_activity(db, device.id),
        }
        for device in devices
    ]
    return render(
        request,
        "devices.html",
        {
            "title": "Devices",
            "devices": device_rows,
        },
    )


@router.get("/devices/search", dependencies=[Depends(require_admin_access)])
def admin_device_search(device_id: int):
    return RedirectResponse(
        url=f"/admin/devices/{device_id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/devices/{device_id}", dependencies=[Depends(require_admin_access)])
def admin_device_detail(
    request: Request,
    device_id: int,
    db: Session = Depends(get_db),
):
    device = db.get(Device, device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} was not found.",
        )

    sessions = list(
        db.scalars(
            select(PhotoSession)
            .where(PhotoSession.device_id == device_id)
            .order_by(desc(PhotoSession.created_at), desc(PhotoSession.id))
            .limit(25)
        ).all()
    )
    uploads = list(
        db.scalars(
            select(Photo)
            .where(Photo.device_id == device_id)
            .order_by(desc(Photo.uploaded_at), desc(Photo.id))
            .limit(25)
        ).all()
    )
    return render(
        request,
        "device_detail.html",
        {
            "title": f"Device {device_id}",
            "device": device,
            "recent_sessions": [session_debug_payload(session) for session in sessions],
            "recent_uploads": [photo_debug_payload(photo) for photo in uploads],
            "last_activity": device_last_activity(db, device_id),
        },
    )


@router.get("/photos/{photo_uid}", dependencies=[Depends(require_admin_access)])
def admin_photo_detail(
    request: Request,
    photo_uid: str,
    db: Session = Depends(get_db),
):
    photo = get_photo_by_uid_or_id(photo_uid, db)
    if not photo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Photo {photo_uid} was not found.",
        )

    return render(
        request,
        "photo_detail.html",
        {
            "title": f"Photo {photo.photo_uid}",
            "photo": photo,
            "file_url": f"/api/v1/photos/{photo.photo_uid}/file",
        },
    )
