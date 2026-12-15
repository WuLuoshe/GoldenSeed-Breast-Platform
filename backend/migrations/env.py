import asyncio
from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.event_loop import new_loop
from app.schema_v10 import schema
from app.settings import MIGRATION_DATABASE_URL

def configure(conn):
    context.configure(connection=conn, target_metadata=schema)
    with context.begin_transaction():
        context.run_migrations()

async def migrate():
    engine = create_async_engine(MIGRATION_DATABASE_URL)
    async with engine.connect() as conn:
        await conn.run_sync(configure)
    await engine.dispose()

if context.is_offline_mode():
    context.configure(url=MIGRATION_DATABASE_URL, target_metadata=schema, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(migrate(), loop_factory=new_loop)
