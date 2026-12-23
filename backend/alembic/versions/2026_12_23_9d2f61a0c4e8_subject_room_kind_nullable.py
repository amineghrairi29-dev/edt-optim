"""subject room kind nullable

A subject without a room kind follows the establishment's default room kind of each
session kind (lecture, tutorial, practical...). Existing subjects keep theirs.

Revision ID: 9d2f61a0c4e8
Revises: 5a8a638e96f4
Create Date: 2026-12-23 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9d2f61a0c4e8"
down_revision: str | Sequence[str] | None = "5a8a638e96f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("subject", "room_kind", existing_type=sa.String(64), nullable=True)


def downgrade() -> None:
    # Before, a subject without a room kind was "standard".
    op.execute("UPDATE subject SET room_kind = 'standard' WHERE room_kind IS NULL")
    op.alter_column("subject", "room_kind", existing_type=sa.String(64), nullable=False)
