from alembic import context

from atlas.config import Settings
from atlas.database import Base, engine_for

settings = Settings()
if name := context.config.attributes.get("database_name"):
    settings = Settings(db_name=name)
engine = engine_for(settings)
try:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
