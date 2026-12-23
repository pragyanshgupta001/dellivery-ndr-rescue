import asyncio

from logging.config import fileConfig

from alembic import context

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.database.base import Base

# Import models so Alembic can discover the tables.
from app.database import models


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata


def get_database_url():

    database_url = (
        settings.DATABASE_URL.get_secret_value()
    )

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured"
        )

    return database_url


def run_migrations_offline():

    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations():

    engine = create_async_engine(
        get_database_url(),
        poolclass=pool.NullPool,
        hide_parameters=True
    )

    try:

        async with engine.connect() as connection:
            await connection.run_sync(
                do_run_migrations
            )

    finally:

        await engine.dispose()


def run_migrations_online():

    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()

else:
    run_migrations_online()