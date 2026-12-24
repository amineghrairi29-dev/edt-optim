"""closed slots

Phase B: slots where the establishment holds no session at all (e.g. Saturday afternoon),
stored with the time grid. Existing grids get none: nothing changes.

Revision ID: 4c8a2e6f1d3b
Revises: b7e3c1d9a5f2
Create Date: 2026-12-24 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4c8a2e6f1d3b"
down_revision: str | Sequence[str] | None = "b7e3c1d9a5f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "time_grid",
        sa.Column(
            "closed",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("time_grid", "closed")
