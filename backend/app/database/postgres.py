from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker
)

from app.core.config import settings


@asynccontextmanager
async def database_lifespan(app: FastAPI):

    database_url = settings.DATABASE_URL.get_secret_value()

    app.state.engine = None
    app.state.session_factory = None

    if database_url:
        engine = create_async_engine(
            database_url,
            echo=False,
            pool_pre_ping=True,
            pool_recycle=300,
            pool_size=5,
            max_overflow=5,
            pool_timeout=30,
            connect_args={"timeout": 30},
            hide_parameters=True
        )

        app.state.engine = engine

        app.state.session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False
        )

    try:
        yield

    finally:
        if app.state.engine is not None:
            await app.state.engine.dispose()


async def get_db(request: Request):

    session_factory = request.app.state.session_factory

    if session_factory is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured"
        )

    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise