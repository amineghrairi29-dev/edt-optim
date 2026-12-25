"""Establishment branding and logo: the charter (phase C, item 4).

The colours typed by the administration (checked #RRGGBB), the fonts of the closed
catalogue, and the re-encoded PNG logo. The colours served are computed at read time.

Revision ID: e12177554e34
Revises: 5c6e299fbdc6
Create Date: 2026-12-25 16:26:17.072265

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e12177554e34"
down_revision: str | Sequence[str] | None = "5c6e299fbdc6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "establishment_branding",
        sa.Column("establishment_id", sa.Uuid(), nullable=False),
        sa.Column("primary_color", sa.String(length=7), nullable=False),
        sa.Column("secondary_color", sa.String(length=7), nullable=False),
        sa.Column("accent_color", sa.String(length=7), nullable=False),
        sa.Column("font_heading", sa.String(length=40), nullable=False),
        sa.Column("font_text", sa.String(length=40), nullable=False),
        sa.Column("preset", sa.String(length=40), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "accent_color ~ '^#[0-9A-F]{6}$'",
            name=op.f("ck_establishment_branding_accent_color_hex"),
        ),
        sa.CheckConstraint(
            "primary_color ~ '^#[0-9A-F]{6}$'",
            name=op.f("ck_establishment_branding_primary_color_hex"),
        ),
        sa.CheckConstraint(
            "secondary_color ~ '^#[0-9A-F]{6}$'",
            name=op.f("ck_establishment_branding_secondary_color_hex"),
        ),
        sa.ForeignKeyConstraint(
            ["establishment_id"],
            ["establishment.id"],
            name=op.f("fk_establishment_branding_establishment_id_establishment"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("establishment_id", name=op.f("pk_establishment_branding")),
    )
    op.create_table(
        "establishment_logo",
        sa.Column("establishment_id", sa.Uuid(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "width BETWEEN 1 AND 1024 AND height BETWEEN 1 AND 1024",
            name=op.f("ck_establishment_logo_size"),
        ),
        sa.ForeignKeyConstraint(
            ["establishment_id"],
            ["establishment.id"],
            name=op.f("fk_establishment_logo_establishment_id_establishment"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("establishment_id", name=op.f("pk_establishment_logo")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("establishment_logo")
    op.drop_table("establishment_branding")
