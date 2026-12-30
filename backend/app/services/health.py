import logging
from datetime import UTC, datetime
from time import perf_counter

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import first_line
from app.repositories import health as health_repository
from app.schemas.health import DatabaseHealth, HealthReport

logger = logging.getLogger(__name__)


def check_health(session: Session) -> HealthReport:
    started = perf_counter()
    try:
        health_repository.ping(session)
    except SQLAlchemyError as error:
        # The reason goes to the log only: this endpoint is public.
        logger.warning("Database health check failed: %s", first_line(error))
        database = DatabaseHealth(status="down")
    else:
        database = DatabaseHealth(status="up", response_ms=round((perf_counter() - started) * 1000, 1))

    return HealthReport(
        status="ok" if database.status == "up" else "degraded",
        database=database,
        checked_at=datetime.now(UTC),
    )
