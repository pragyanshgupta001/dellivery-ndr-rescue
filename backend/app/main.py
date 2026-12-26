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

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered failed delivery recovery platform",
    lifespan=database_lifespan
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