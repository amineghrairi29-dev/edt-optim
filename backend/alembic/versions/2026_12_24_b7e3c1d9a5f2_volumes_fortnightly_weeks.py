"""volumes fortnightly weeks

Step A2: a lesson is given either as a rhythm in sessions (weekly sessions plus sessions
held every other week, "Q") or as a semester volume in hours, turned into sessions by the
establishment's rhythm table. The establishment stores that table (``semester``, NULL: the
built-in one) and the first day of the semester. A placed session of a fortnightly lesson
falls on week A or week B.

Existing lessons keep their sessions and get no fortnightly session: nothing changes.

Revision ID: b7e3c1d9a5f2
Revises: f82479a9516e
Create Date: 2026-12-24 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e3c1d9a5f2"
down_revision: str | Sequence[str] | None = "f82479a9516e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "establishment",
        sa.Column("semester", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("establishment", sa.Column("semester_start", sa.Date(), nullable=True))
    op.add_column(
        "lesson",
        sa.Column("fortnightly_sessions", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "lesson",
        sa.Column("volume_h", sa.Numeric(precision=6, scale=2, asdecimal=False), nullable=True),
    )
    op.alter_column("lesson", "sessions_per_week", existing_type=sa.INTEGER(), nullable=True)
    op.drop_constraint(op.f("ck_lesson_sessions_positive"), "lesson", type_="check")
    op.create_check_constraint(
        op.f("ck_lesson_volume_or_sessions"),
        "lesson",
        "(volume_h IS NULL) <> (sessions_per_week IS NULL)",
    )
    op.create_check_constraint(
        op.f("ck_lesson_sessions_positive"),
        "lesson",
        "volume_h IS NOT NULL OR sessions_per_week + fortnightly_sessions > 0",
    )
    op.create_check_constraint(
        op.f("ck_lesson_sessions_non_negative"), "lesson", "sessions_per_week >= 0"
    )
    op.create_check_constraint(
        op.f("ck_lesson_fortnightly_non_negative"), "lesson", "fortnightly_sessions >= 0"
    )
    op.create_check_constraint(op.f("ck_lesson_volume_positive"), "lesson", "volume_h > 0")
    op.add_column(
        "assignment",
        sa.Column(
            "week",
            sa.Enum("A", "B", name="week", native_enum=False, create_constraint=True, length=32),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Downgrade schema: refused while the data uses what the old schema cannot hold."""
    bind = op.get_bind()
    blockers = {
        "fortnightly sessions": "SELECT count(*) FROM lesson WHERE fortnightly_sessions > 0",
        "lessons given in hours": "SELECT count(*) FROM lesson WHERE volume_h IS NOT NULL",
        "sessions on week A or B": "SELECT count(*) FROM assignment WHERE week IS NOT NULL",
    }
    found = [label for label, sql in blockers.items() if bind.execute(sa.text(sql)).scalar()]
    if found:
        raise RuntimeError(f"cannot downgrade: the data holds {', '.join(found)}")
    op.drop_constraint(op.f("ck_assignment_week"), "assignment", type_="check")
    op.drop_column("assignment", "week")
    for name in (
        "volume_positive",
        "fortnightly_non_negative",
        "sessions_non_negative",
        "sessions_positive",
        "volume_or_sessions",
    ):
        op.drop_constraint(op.f(f"ck_lesson_{name}"), "lesson", type_="check")
    op.create_check_constraint(
        op.f("ck_lesson_sessions_positive"), "lesson", "sessions_per_week > 0"
    )
    op.alter_column("lesson", "sessions_per_week", existing_type=sa.INTEGER(), nullable=False)
    op.drop_column("lesson", "volume_h")
    op.drop_column("lesson", "fortnightly_sessions")
    op.drop_column("establishment", "semester_start")
    op.drop_column("establishment", "semester")
