"""Group names: decisions of the administration, remembered (app.naming).

Revision ID: bdb44788c5a4
Revises: e12177554e34
Create Date: 2026-12-25 22:41:20.195230

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "bdb44788c5a4"
down_revision: str | Sequence[str] | None = "e12177554e34"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "group_alias",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("establishment_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "alias",
                "section",
                name="naming_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "decision",
            sa.Enum(
                "accepted",
                "refused",
                name="naming_decision",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("alias_key", sa.String(length=200), nullable=True),
        sa.Column("group_key", sa.String(length=200), nullable=True),
        sa.Column("group_keys", postgresql.ARRAY(sa.String(length=200)), nullable=True),
        sa.Column("section_name", sa.String(length=200), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(kind = 'alias' AND alias_key IS NOT NULL AND group_key IS NOT NULL"
            " AND group_keys IS NULL AND section_name IS NULL)"
            " OR (kind = 'section' AND alias_key IS NULL AND group_key IS NULL"
            " AND cardinality(group_keys) >= 2"
            " AND (decision = 'refused' OR section_name IS NOT NULL))",
            name=op.f("ck_group_alias_shape"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["app_user.id"],
            name=op.f("fk_group_alias_decided_by_app_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["establishment_id"],
            ["establishment.id"],
            name=op.f("fk_group_alias_establishment_id_establishment"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_group_alias")),
        sa.UniqueConstraint(
            "establishment_id", "key", name=op.f("uq_group_alias_establishment_id")
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("group_alias")
