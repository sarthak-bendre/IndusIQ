from collections.abc import Collection

from sqlalchemy import Row, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.models import Alert, AlertView, Approval, PurchaseOrder, Requisition, Supplier, User
from app.repositories import purchase_orders, requisitions
from app.repositories.records import fetch_rows
from app.schemas.common import PageRequest
from app.schemas.planning import AlertKind
from app.schemas.requisitions import Decision


def open_alerts(session: Session) -> list[Alert]:
    return list(session.scalars(select(Alert).where(Alert.closed_at.is_(None))))


def _for_person(user_id: int, kinds: Collection[AlertKind]):
    """Open alerts of these kinds. An approval is only for someone who may decide that step now."""
    step = aliased(Approval)
    is_my_turn = (
        select(step.approval_id)
        .join(Requisition, Requisition.requisition_id == step.document_id)
        .where(
            step.approval_id == Alert.subject_id,
            step.document_type == requisitions.DOCUMENT_TYPE,
            step.document_version == Requisition.version,
            step.decision == Decision.PENDING,
            *requisitions.waits_for(user_id),
        )
        .correlate(Alert)
        .exists()
    )
    return (
        Alert.closed_at.is_(None),
        Alert.kind.in_(kinds),
        or_(Alert.kind != AlertKind.APPROVAL, is_my_turn),
    )


def search(
    session: Session, user_id: int, kinds: Collection[AlertKind], page: PageRequest
) -> tuple[list[Row], int]:
    """The newest first."""
    query = select(Alert).where(*_for_person(user_id, kinds)).order_by(Alert.alert_id.desc())
    return fetch_rows(session, query, page)


def count(session: Session, user_id: int, kinds: Collection[AlertKind], after_id: int = 0) -> int:
    query = select(func.count()).select_from(Alert)
    return session.scalar(query.where(*_for_person(user_id, kinds), Alert.alert_id > after_id))


def last_seen(session: Session, user_id: int) -> int:
    query = select(AlertView.last_alert_id).where(AlertView.user_id == user_id)
    return session.scalar(query) or 0


def newest_id(session: Session) -> int:
    return session.scalar(select(func.max(Alert.alert_id))) or 0


def late_orders(session: Session) -> list[Row]:
    query = select(PurchaseOrder.po_id, PurchaseOrder.expected_date, Supplier.name.label("supplier_name"))
    return list(session.execute(query.join(PurchaseOrder.supplier).where(*purchase_orders.is_late())))


def pending_steps(session: Session) -> list[Row]:
    """The approval steps whose turn it is."""
    query = (
        select(
            Approval.approval_id,
            Requisition.requisition_id,
            Requisition.justification,
            Requisition.total_value,
            Requisition.submitted_at,
            User.name.label("requested_by_name"),
        )
        .join(Requisition, Requisition.requisition_id == Approval.document_id)
        .join(User, User.user_id == Requisition.requested_by)
        .where(*requisitions.is_pending())
    )
    return list(session.execute(query))
