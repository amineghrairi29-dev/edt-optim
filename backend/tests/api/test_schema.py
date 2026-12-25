"""Migrations match the models, and the solver stays free of API and database code."""

import subprocess
import sys

from sqlalchemy import Engine, Enum, text

from alembic import command
from app.db.models import Base
from tests.api.conftest import alembic_config


def test_migrations_match_the_models(engine: Engine) -> None:
    config = alembic_config()
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.check(config)  # raises if autogenerate would produce operations


def test_enum_checks_accept_every_enum_value(engine: Engine) -> None:
    """``alembic check`` does not see a new enum value: compare the CHECKs themselves."""
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE contype = 'c'")
        ).all()
    checks = {str(name): str(definition) for name, definition in rows}
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, Enum):
                definition = checks[f"ck_{table.name}_{column.type.name}"]
                missing = [v for v in column.type.enums if f"'{v}'" not in definition]
                assert not missing, f"{table.name}.{column.name}: {missing} not in the CHECK"


def test_solver_does_not_import_api_or_database_code() -> None:
    code = (
        "import sys, solver.cpsat, solver.cli, solver.verify, solver.score; "
        "bad = [m for m in ('fastapi', 'sqlalchemy', 'psycopg', 'app') if m in sys.modules]; "
        "assert not bad, bad"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_version_and_calendar_logic_do_not_import_api_or_database_code() -> None:
    code = (
        "import sys, app.versions.diff, app.versions.edits, app.public.calendar, app.public.ics; "
        "bad = [m for m in ('fastapi', 'sqlalchemy', 'psycopg', 'app.db') if m in sys.modules]; "
        "assert not bad, bad"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_charter_logic_does_not_import_api_or_database_code() -> None:
    code = (
        "import sys, app.branding.colors, app.branding.palette, app.branding.fonts; "
        "import app.branding.logo; "
        "bad = [m for m in ('fastapi', 'sqlalchemy', 'psycopg', 'app.db') if m in sys.modules]; "
        "assert not bad, bad"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_group_naming_does_not_import_api_or_database_code() -> None:
    code = (
        "import sys, app.naming.names, app.naming.groups; "
        "bad = [m for m in ('fastapi', 'sqlalchemy', 'psycopg', 'app.db') if m in sys.modules]; "
        "assert not bad, bad"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
