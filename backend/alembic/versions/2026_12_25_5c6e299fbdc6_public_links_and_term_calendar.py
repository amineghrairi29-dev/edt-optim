"""public links and term calendar

Phase C, item 2: the token of the public timetable pages (one per establishment), and the
calendar of a term: its end and its holiday weeks (they do not count in the A/B cycle).

Revision ID: 5c6e299fbdc6
Revises: 9c2e329557a0
Create Date: 2026-12-25 01:48:50.602830

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5c6e299fbdc6"
down_revision: str | Sequence[str] | None = "9c2e329557a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "public_link",
        sa.Column("establishment_id", sa.Uuid(), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app_user.id"],
            name=op.f("fk_public_link_created_by_app_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["establishment_id"],
            ["establishment.id"],
            name=op.f("fk_public_link_establishment_id_establishment"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("establishment_id", name=op.f("pk_public_link")),
        sa.UniqueConstraint("token", name=op.f("uq_public_link_token")),
    )
    op.add_column("term", sa.Column("ends_on", sa.Date(), nullable=True))
    op.add_column(
        "term",
        sa.Column(
            "holiday_weeks",
            postgresql.ARRAY(sa.Date()),
            server_default=sa.text("'{}'::date[]"),
            nullable=False,
        ),
    )
    op.create_check_constraint(op.f("ck_term_ends_after_start"), "term", "ends_on > starts_on")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_term_ends_after_start"), "term", type_="check")
    op.drop_column("term", "holiday_weeks")
    op.drop_column("term", "ends_on")
    op.drop_table("public_link")
