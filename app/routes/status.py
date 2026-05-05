"""Operational status endpoint for LAN development."""

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import StatusResponse
from app.security import require_api_key
from app.services.status_service import StatusService, build_api_base_url

router = APIRouter(tags=["status"])
logger = logging.getLogger(__name__)


@router.get("/status", response_model=StatusResponse, dependencies=[Depends(require_api_key)])
def get_status(db: Session = Depends(get_db)) -> StatusResponse:
    response = StatusService(db).get_status()
    logger.info(
        "status_requested status_code=200 venues=%s devices=%s sessions=%s photos=%s warnings=%s",
        response.counts.venues,
        response.counts.devices,
        response.counts.sessions,
        response.counts.photos,
        len(response.warnings),
    )
    return response

