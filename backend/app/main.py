import asyncio
import logging
import traceback

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.database.postgres import database_lifespan

from app.api.routes.evaluation import (
    router as evaluation_router
)

from app.api.routes.ops import (
    router as ops_router
)

from app.api.routes.chat import (
    router as chat_router
)

from app.workers.ndr_worker import main as run_ndr_worker

logger = logging.getLogger(__name__)


async def supervise_worker():

    while True:

        try:
            await run_ndr_worker()

            logger.warning(
                "Background worker exited"
            )

            return

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            logger.error(
                "Background worker failed: %s.%s",
                type(exc).__module__,
                type(exc).__name__
            )

            original = getattr(exc, "orig", None)

            if original is not None:
                logger.error(
                    "Underlying error: %s.%s",
                    type(original).__module__,
                    type(original).__name__
                )

            for frame in traceback.extract_tb(exc.__traceback__):
                logger.error(
                    "Worker traceback: %s:%s in %s",
                    frame.filename,
                    frame.lineno,
                    frame.name
                )

            await asyncio.sleep(15)

@asynccontextmanager
async def application_lifespan(app: FastAPI):

    async with database_lifespan(app):

        worker_task = None

        if settings.WORKER_ENABLED:

            worker_task = asyncio.create_task(
                supervise_worker(),
                name="ndr-background-worker"
            )

            logger.info(
                "Background worker task scheduled"
            )

        try:
            yield

        finally:

            if worker_task is not None:

                worker_task.cancel()

                await asyncio.gather(
                    worker_task,
                    return_exceptions=True
                )

                logger.info(
                    "Background worker stopped"
                )

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered failed delivery recovery platform",
    lifespan=application_lifespan
)

app.include_router(ops_router)

app.include_router(chat_router)

if settings.ENABLE_EVAL_ROUTES:

    app.include_router(
        evaluation_router
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["*"]
)


@app.get("/")
async def root():
    return {
        "message": f"{settings.APP_NAME} API"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "version": settings.APP_VERSION
    }

@app.get("/ready")
async def readiness_check(request: Request):

    engine = request.app.state.engine

    if engine is None:
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "database": "not_configured"
            }
        )

    try:
        async with engine.connect() as connection:

            await connection.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected"
        }

    except (SQLAlchemyError, OSError, TimeoutError) as e:
        print(type(e).__name__)
        print(str(e))

        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "database": "unavailable"
            }
        )