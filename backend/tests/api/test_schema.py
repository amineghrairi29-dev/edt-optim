"""Migrations match the models, and the solver stays free of API and database code."""

import subprocess
import sys

from sqlalchemy import Engine

from alembic import command
from tests.api.conftest import alembic_config


def test_migrations_match_the_models(engine: Engine) -> None:
    config = alembic_config()
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.check(config)  # raises if autogenerate would produce operations


def test_solver_does_not_import_api_or_database_code() -> None:
    code = (
        "import sys, solver.cpsat, solver.cli, solver.verify, solver.score; "
        "bad = [m for m in ('fastapi', 'sqlalchemy', 'psycopg', 'app') if m in sys.modules]; "
        "assert not bad, bad"
    )
    subprocess.run([sys.executable, "-c", code], check=True)
