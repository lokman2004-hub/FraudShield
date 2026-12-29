import os

from alembic import context

from backend.app import models  # noqa: F401
from backend.app.db.base import Base
from backend.app.db.session import make_engine


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    migrate(connection)
else:
    engine = make_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()
