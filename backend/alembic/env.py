from alembic import context
from sqlalchemy import text

from app import models  # noqa: F401  (register models)
from app.db import Base, engine

target_metadata = Base.metadata
IGNORE_TABLES = {"spatial_ref_sys"}


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "table" and name in IGNORE_TABLES:
        return False
    return True


# Any fixed number works; it only has to be the same for every instance that runs migrations.
MIGRATION_LOCK_ID = 7_310_442


def run_migrations_online():
    with engine.connect() as connection:
        # Several containers can start at once (Cloud Run, compose scale). The advisory lock makes them
        # take turns, so only one runs the migrations and the others find nothing left to do.
        connection.execute(text("SELECT pg_advisory_lock(:id)"), {"id": MIGRATION_LOCK_ID})
        connection.commit()
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        connection.commit()
        context.configure(connection=connection, target_metadata=target_metadata, include_object=include_object, compare_type=True)
        try:
            with context.begin_transaction():
                context.run_migrations()
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": MIGRATION_LOCK_ID})
            connection.commit()


run_migrations_online()
