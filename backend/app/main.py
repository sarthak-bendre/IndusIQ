"""Creates the API.

Run from the backend folder:
.venv\\Scripts\\python -m uvicorn app.main:create_app --factory --reload --reload-dir app
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app.api import health
from app.core.config import Settings
from app.core.errors import ErrorResponse, register_error_handlers
from app.db.session import create_db_engine


def create_app(settings: Settings | None = None) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    engine = create_db_engine(settings or Settings())

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(
        title="IndusIQ API",
        version="0.1.0",
        lifespan=lifespan,
        responses={"default": {"model": ErrorResponse, "description": "Any error"}},
    )
    app.state.session_factory = sessionmaker(engine)
    register_error_handlers(app)
    app.include_router(health.router, prefix="/api")
    return app
