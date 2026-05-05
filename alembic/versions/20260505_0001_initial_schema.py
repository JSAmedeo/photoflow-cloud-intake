"""initial schema

Revision ID: 20260505_0001
Revises:
Create Date: 2026-05-05
"""

from alembic import op
from sqlalchemy import text

from app.database import Base

# Import models so Base.metadata includes the current schema.
from app import models  # noqa: F401

revision = "20260505_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the current schema without disturbing existing SQLite data."""
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)

    if bind.dialect.name == "sqlite":
        bind.execute(
            text(
                "INSERT OR IGNORE INTO venues (id, name, slug, setup_code, created_at) "
                "VALUES (1, 'Local Test Venue', 'local-test-venue', "
                "'LOCAL-TEST-VENUE', CURRENT_TIMESTAMP)"
            )
        )


def downgrade() -> None:
    """Do not drop local/LAN data from the initial baseline migration."""
    pass
