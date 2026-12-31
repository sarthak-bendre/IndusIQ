"""Creates the API.

Run from the backend folder:
.venv\\Scripts\\python -m uvicorn app.main:create_app --factory --reload --reload-dir app
"""

import logging
from contextlib import asynccontextmanager
from math import ceil

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app.api import (
    alerts,
    analytics,
    app_settings,
    approval_rules,
    assistant,
    audit,
    auth,
    boms,
    goods_receipts,
    health,
    inventory,
    materials,
    production_plans,
    products,
    purchase_orders,
    requisitions,
    roles,
    suppliers,
    users,
    warehouses,
)
from app.core.config import Settings
from app.core.errors import ErrorResponse, register_error_handlers
from app.core.request_size import RequestSizeMiddleware
from app.db.session import create_db_engine
from app.integrations.llm import Llm
from app.services.login_limit import FailedLogins


def create_app(settings: Settings | None = None) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = settings or Settings()
    engine = create_db_engine(settings)
    llm = Llm(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        llm.close()
        engine.dispose()

    app = FastAPI(
        title="IndusIQ API",
        version="1.0.0",
        lifespan=lifespan,
        responses={"default": {"model": ErrorResponse, "description": "Any error"}},
    )
    app.state.settings = settings
    app.state.llm = llm
    failed_logins = ceil(settings.login_address_limit / settings.web_concurrency)
    app.state.failed_logins = FailedLogins(failed_logins, settings.login_attempt_minutes)
    # Keep loaded values after a commit, so building the response needs no second query.
    app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
    app.add_middleware(RequestSizeMiddleware, limit=settings.request_size_limit)
    register_error_handlers(app)
    for module in (
        health,
        auth,
        alerts,
        analytics,
        assistant,
        inventory,
        requisitions,
        purchase_orders,
        goods_receipts,
        products,
        boms,
        production_plans,
        materials,
        warehouses,
        suppliers,
        users,
        roles,
        approval_rules,
        app_settings,
        audit,
    ):
        app.include_router(module.router, prefix="/api")
    return app
