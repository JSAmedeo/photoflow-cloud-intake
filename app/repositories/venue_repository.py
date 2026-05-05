"""Venue database access helpers."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Venue


class VenueRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, venue_id: int) -> Venue | None:
        return self.db.get(Venue, venue_id)

    def get_by_slug(self, slug: str) -> Venue | None:
        return self.db.scalar(select(Venue).where(Venue.slug == slug))

    def get_by_setup_code(self, setup_code: str) -> Venue | None:
        return self.db.scalar(select(Venue).where(Venue.setup_code == setup_code))

    def create_default(self, venue_id: int) -> Venue:
        venue = Venue(id=venue_id, name="Local Test Venue", slug="local-test-venue", setup_code="LOCAL-TEST-VENUE")
        self.db.add(venue)
        self.db.commit()
        self.db.refresh(venue)
        return venue

