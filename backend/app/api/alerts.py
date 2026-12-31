from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.access import require_permission
from app.db.session import SessionDep
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep
from app.schemas.planning import AlertCount, AlertKind, AlertOut, AlertsSeen
from app.services import alerts

router = APIRouter(prefix="/alerts", tags=["Alerts"])

AlertReader = Annotated[CurrentUser, Depends(require_permission(*alerts.GETS_ALERTS))]


@router.get("")
def list_alerts(
    user: AlertReader, session: SessionDep, page: PageDep, kind: AlertKind | None = None
) -> Page[AlertOut]:
    """What this person can do something about, the newest first. Looks for changes before it answers."""
    return alerts.list_alerts(session, user, kind, page)


@router.get("/count")
def count_alerts(user: AlertReader, session: SessionDep) -> AlertCount:
    return alerts.count_alerts(session, user)


@router.post("/seen", status_code=204)
def mark_seen(user: AlertReader, session: SessionDep, data: AlertsSeen) -> None:
    """Alerts up to this one are no longer new to this person. They stay open."""
    alerts.mark_seen(session, user, data.alert_id)
