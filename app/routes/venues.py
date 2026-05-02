"""Venue endpoints for the local MVP venue boundary."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Venue
from app.schemas import VenueCreateRequest, VenueResponse

router = APIRouter(prefix="/venues", tags=["venues"])


@router.get("", response_model=list[VenueResponse])
def list_venues(db: Session = Depends(get_db)) -> list[Venue]:
    return list(db.scalars(select(Venue).order_by(Venue.id)).all())


@router.post("", response_model=VenueResponse, status_code=status.HTTP_201_CREATED)
def create_venue(payload: VenueCreateRequest, db: Session = Depends(get_db)) -> Venue:
    existing = db.scalar(select(Venue).where(Venue.slug == payload.slug))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A venue with this slug already exists.",
        )
    if payload.setup_code:
        existing_setup_code = db.scalar(
            select(Venue).where(Venue.setup_code == payload.setup_code)
        )
        if existing_setup_code:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A venue with this setup code already exists.",
            )

    venue = Venue(name=payload.name, slug=payload.slug, setup_code=payload.setup_code)
    db.add(venue)
    db.commit()
    db.refresh(venue)
    return venue
