"""Creates the end-to-end database if it does not exist (DATABASE_URL), then exits.

The e2e suite has its own database: the API tests wipe theirs (DROP SCHEMA) when they
start, and a run of both at once used to sign the e2e account out halfway. A volume made
before the database existed has no init script run for it, hence this step.
"""

import os

from sqlalchemy import create_engine, make_url, text

url = make_url(os.environ["DATABASE_URL"])
name = url.database
engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
with engine.connect() as connection:
    found = connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name})
    if not found:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
engine.dispose()
