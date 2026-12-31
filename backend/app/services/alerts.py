"""What needs attention: who is told, when an alert is raised, and when it closes.

A check compares everything that is wrong now with the open alerts. What is new is raised, what is
solved is closed, and the figures of the rest are brought up to date. So nothing is ever reported twice,
and nobody has to tick anything off.

The page with the alerts always checks first. The number in the menu asks for a check if the last one is
more than five minutes old. While nobody is signed in there is nobody to tell, so nothing runs then.
"""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any, NamedTuple

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import SEES_SUPPLIER_PRICE, PermissionCode
from app.db.types import utc_now
from app.models import Alert, AlertCheck, AlertView
from app.repositories import alerts
from app.repositories.records import lock
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageRequest, plain_number, to_page
from app.schemas.planning import AlertCount, AlertKind, AlertOut
from app.services import price_changes, reorder, shortages

CHECK_AGAIN_AFTER = timedelta(minutes=5)
APPROVES = (PermissionCode.REQUISITION_APPROVE, PermissionCode.REQUISITION_APPROVE_HIGH_VALUE)
# Each kind goes to the people who can do something about it.
AUDIENCE = {
    AlertKind.SHORTAGE: (PermissionCode.PRODUCTION_MANAGE, PermissionCode.PURCHASE_ORDER_MANAGE),
    AlertKind.REORDER: (PermissionCode.REQUISITION_CREATE,),
    AlertKind.LATE_ORDER: (PermissionCode.PURCHASE_ORDER_MANAGE, PermissionCode.REQUISITION_APPROVE),
    AlertKind.APPROVAL: APPROVES,
    AlertKind.PRICE_INCREASE: APPROVES,
}
GETS_ALERTS = tuple(dict.fromkeys(code for codes in AUDIENCE.values() for code in codes))


class Finding(NamedTuple):
    kind: AlertKind
    subject_id: int
    details: dict[str, Any]


def list_alerts(
    session: Session, user: CurrentUser, kind: AlertKind | None, page: PageRequest
) -> Page[AlertOut]:
    check(session)
    kinds = [each for each in _kinds_for(user) if kind in (None, each)]
    found, total = alerts.search(session, user.user_id, kinds, page)
    seen = alerts.last_seen(session, user.user_id)
    items = [
        AlertOut(
            alert_id=alert.alert_id,
            kind=alert.kind,
            raised_at=alert.raised_at,
            is_new=alert.alert_id > seen,
            details=alert.details,
        )
        for (alert,) in found
    ]
    return to_page(items, total, page)


def count_alerts(session: Session, user: CurrentUser) -> AlertCount:
    """Asked for again and again by every open browser, so it seldom does the whole check."""
    last_check = session.get(AlertCheck, 1).checked_at
    if last_check is None or utc_now() - last_check > CHECK_AGAIN_AFTER:
        check(session)
    kinds = _kinds_for(user)
    seen = alerts.last_seen(session, user.user_id)
    return AlertCount(
        total=alerts.count(session, user.user_id, kinds),
        new=alerts.count(session, user.user_id, kinds, after_id=seen),
    )


def mark_seen(session: Session, user: CurrentUser, alert_id: int) -> None:
    """Up to this one. What was raised while the page was open stays new."""
    if alert_id > alerts.newest_id(session):
        raise AppError("not_found", "There is no such alert.", status_code=404)
    view = session.get(AlertView, user.user_id, with_for_update=True)
    if view is None:
        session.add(AlertView(user_id=user.user_id, last_alert_id=alert_id))
    else:
        view.last_alert_id = max(view.last_alert_id, alert_id)
    session.commit()


def check(session: Session) -> None:
    """The lock makes a second check wait. It then finds the alerts of the first one."""
    last_check = lock(session, AlertCheck, 1)
    now = utc_now()
    wrong = {(finding.kind, finding.subject_id): finding for finding in _find(session)}
    for alert in alerts.open_alerts(session):
        finding = wrong.pop((alert.kind, alert.subject_id), None)
        if finding is None:
            alert.closed_at = now
        elif alert.details != finding.details:
            alert.details = finding.details
    # In this order, so that the most serious ones get the highest numbers and come first in the list.
    for finding in reversed(wrong.values()):
        alert = Alert(kind=finding.kind, subject_id=finding.subject_id, details=finding.details, raised_at=now)
        session.add(alert)
        session.flush()
    last_check.checked_at = now
    session.commit()


def _kinds_for(user: CurrentUser) -> list[AlertKind]:
    kinds = [kind for kind, permissions in AUDIENCE.items() if user.can(*permissions)]
    if not user.can(*SEES_SUPPLIER_PRICE):
        kinds = [kind for kind in kinds if kind != AlertKind.PRICE_INCREASE]
    return kinds


# What is wrong now, the most serious first


def _find(session: Session) -> Iterator[Finding]:
    short = set()
    for shortage in shortages.find_shortages(session):
        # Without one, the plans have what they need, and only the safety stock is touched.
        if shortage.shortage > 0:
            short.add(shortage.material_id)
            yield Finding(
                AlertKind.SHORTAGE,
                shortage.material_id,
                {
                    **_material(shortage),
                    "shortage": plain_number(shortage.shortage),
                    "short_from": shortage.short_from.isoformat(),
                    "plans": [{"plan_id": plan.plan_id, "number": plan.number} for plan in shortage.plans],
                },
            )
    for order in alerts.late_orders(session):
        yield Finding(
            AlertKind.LATE_ORDER,
            order.po_id,
            {
                "po_id": order.po_id,
                "number": f"PO-{order.po_id:04d}",
                "supplier_name": order.supplier_name,
                "expected_date": order.expected_date.isoformat(),
            },
        )
    for step in alerts.pending_steps(session):
        yield Finding(
            AlertKind.APPROVAL,
            step.approval_id,
            {
                "requisition_id": step.requisition_id,
                "number": f"PR-{step.requisition_id:04d}",
                "justification": step.justification,
                "total_value": plain_number(step.total_value),
                "requested_by_name": step.requested_by_name,
                "submitted_at": step.submitted_at.isoformat(),
            },
        )
    for increase in price_changes.find_open(session):
        yield Finding(
            AlertKind.PRICE_INCREASE,
            increase.po_item_id,
            {
                **_material(increase),
                "po_id": increase.po_id,
                "number": increase.number,
                "supplier_name": increase.supplier_name,
                "unit_price": plain_number(increase.unit_price),
                "last_price": plain_number(increase.last_order.unit_price),
                "increase_percent": plain_number(increase.increase_percent),
            },
        )
    for advice in reorder.find_due(session):
        # A shortage is the more serious of the two. And what is already requested needs nobody.
        if advice.suggested_quantity > 0 and advice.material_id not in short:
            yield Finding(
                AlertKind.REORDER,
                advice.material_id,
                {
                    **_material(advice),
                    "projected": plain_number(advice.projected_quantity),
                    "reorder_point": plain_number(advice.reorder_point),
                    "suggested": plain_number(advice.suggested_quantity),
                },
            )


def _material(found) -> dict[str, Any]:
    return {name: str(getattr(found, name)) for name in ("material_code", "material_name", "unit")} | {
        "material_id": found.material_id
    }
