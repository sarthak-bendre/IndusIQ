from fastapi import APIRouter

from app.db.session import SessionDep
from app.schemas.health import HealthReport
from app.services.health import check_health

router = APIRouter(tags=["Operations"])


@router.get("/health")
def get_health(session: SessionDep) -> HealthReport:
    """Report whether the API and the database are working.

    Answers 200 even when the database is down: the API did its job, and the body says what failed.
    """
    return check_health(session)
