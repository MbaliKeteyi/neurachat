"""Initial schema migration

Revision ID: 001_initial_schema
Revises:
Create Date: 2024-06-15 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create initial database schema."""
    pass  # Schema created directly by SQLAlchemy Base.metadata.create_all()


def downgrade() -> None:
    """Drop initial database schema."""
    pass
