"""timetable versions

Phase C: terms, timetable versions (draft, published, archived; one published per term),
their sessions and the log of manual edits. No term is created: existing data is unchanged.

Revision ID: 9c2e329557a0
Revises: 4c8a2e6f1d3b
Create Date: 2026-12-25 00:44:37.331517

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9c2e329557a0"
down_revision: str | Sequence[str] | None = "4c8a2e6f1d3b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "term",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("establishment_id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["establishment_id"],
            ["establishment.id"],
            name=op.f("fk_term_establishment_id_establishment"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_term")),
    )
    op.create_index(op.f("ix_term_establishment_id"), "term", ["establishment_id"], unique=False)
    op.create_index("uq_term_label", "term", ["establishment_id", "label"], unique=True)
    op.create_table(
        "timetable_version",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("establishment_id", sa.Uuid(), nullable=False),
        sa.Column("term_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "published",
                "archived",
                name="version_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), server_default="0", nullable=False),
        sa.Column("source_run_id", sa.Uuid(), nullable=True),
        sa.Column("parent_version_id", sa.Uuid(), nullable=True),
        sa.Column("instance_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_by", sa.Uuid(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status = 'draft' OR published_at IS NOT NULL",
            name=op.f("ck_timetable_version_published_at"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["app_user.id"],
            name=op.f("fk_timetable_version_created_by_app_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["establishment_id"],
            ["establishment.id"],
            name=op.f("fk_timetable_version_establishment_id_establishment"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_version_id"],
            ["timetable_version.id"],
            name=op.f("fk_timetable_version_parent_version_id_timetable_version"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["published_by"],
            ["app_user.id"],
            name=op.f("fk_timetable_version_published_by_app_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_run_id"],
            ["solve_run.id"],
            name=op.f("fk_timetable_version_source_run_id_solve_run"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["term_id"],
            ["term.id"],
            name=op.f("fk_timetable_version_term_id_term"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_timetable_version")),
    )
    op.create_index(
        op.f("ix_timetable_version_establishment_id"),
        "timetable_version",
        ["establishment_id"],
        unique=False,
    )
    op.create_index(
        "uq_timetable_version_number", "timetable_version", ["term_id", "number"], unique=True
    )
    op.create_index(
        "uq_timetable_version_one_published",
        "timetable_version",
        ["term_id"],
        unique=True,
        postgresql_where=sa.text("status = 'published'"),
    )
    op.create_table(
        "timetable_edit",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("establishment_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "kind",
            sa.Enum(
                "move",
                "room",
                "teacher",
                name="edit_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("lesson_id", sa.String(length=64), nullable=False),
        sa.Column("session_index", sa.Integer(), nullable=False),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after_publication", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("score_before", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("score_after", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["establishment_id"],
            ["establishment.id"],
            name=op.f("fk_timetable_edit_establishment_id_establishment"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app_user.id"],
            name=op.f("fk_timetable_edit_user_id_app_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["timetable_version.id"],
            name=op.f("fk_timetable_edit_version_id_timetable_version"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_timetable_edit")),
    )
    op.create_index(
        op.f("ix_timetable_edit_establishment_id"),
        "timetable_edit",
        ["establishment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_timetable_edit_version_id"), "timetable_edit", ["version_id"], unique=False
    )
    op.create_table(
        "version_assignment",
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("lesson_id", sa.String(length=64), nullable=False),
        sa.Column("session_index", sa.Integer(), nullable=False),
        sa.Column(
            "day",
            sa.Enum(
                "MON",
                "TUE",
                "WED",
                "THU",
                "FRI",
                "SAT",
                "SUN",
                name="day",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("start_period", sa.Integer(), nullable=False),
        sa.Column("room_id", sa.String(length=64), nullable=False),
        sa.Column(
            "week",
            sa.Enum("A", "B", name="week", native_enum=False, create_constraint=True, length=32),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["timetable_version.id"],
            name=op.f("fk_version_assignment_version_id_timetable_version"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "version_id", "lesson_id", "session_index", name=op.f("pk_version_assignment")
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("version_assignment")
    op.drop_index(op.f("ix_timetable_edit_version_id"), table_name="timetable_edit")
    op.drop_index(op.f("ix_timetable_edit_establishment_id"), table_name="timetable_edit")
    op.drop_table("timetable_edit")
    op.drop_index(
        "uq_timetable_version_one_published",
        table_name="timetable_version",
        postgresql_where=sa.text("status = 'published'"),
    )
    op.drop_index("uq_timetable_version_number", table_name="timetable_version")
    op.drop_index(op.f("ix_timetable_version_establishment_id"), table_name="timetable_version")
    op.drop_table("timetable_version")
    op.drop_index("uq_term_label", table_name="term")
    op.drop_index(op.f("ix_term_establishment_id"), table_name="term")
    op.drop_table("term")
