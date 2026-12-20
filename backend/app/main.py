"""CampusSathi AI FastAPI application entrypoint."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, ai, auth, documents, student, teacher
from app.core.config import get_settings
from app.core.database import db_manager, seed_default_admin
from app.core.logging_config import setup_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging(debug=settings.DEBUG)
    logger.info("Starting %s backend...", settings.APP_NAME)
    db = db_manager.connect()
    seed_default_admin(db)
    yield
    db_manager.close()
    logger.info("Shut down %s backend.", settings.APP_NAME)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        description="Role-Based Intelligent University Assistance System using RAG & Google Gemini",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.API_PREFIX
    app.include_router(auth.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)
    app.include_router(teacher.router, prefix=prefix)
    app.include_router(student.router, prefix=prefix)
    app.include_router(documents.router, prefix=prefix)
    app.include_router(ai.router, prefix=prefix)

    @app.get("/health", tags=["Health"])
    def health_check():
        return {"status": "ok", "app": settings.APP_NAME}

    return app


app = create_app()
