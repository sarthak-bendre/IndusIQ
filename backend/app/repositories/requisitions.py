import re
from collections.abc import Collection

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Approval, Material, Requisition, RequisitionItem, Role, SupplierQuotation, User
from app.repositories.records import contains_text, fetch_page
from app.schemas.common import PageRequest
from app.schemas.requisitions import Decision, RequisitionFilter, RequisitionStatus

DOCUMENT_TYPE = "requisition"
OPEN_DECISIONS = (Decision.WAITING, Decision.PENDING)

ITEMS = selectinload(Requisition.items)
DETAILS = (
    joinedload(Requisition.requester),
    ITEMS.joinedload(RequisitionItem.material),
    ITEMS.joinedload(RequisitionItem.preferred_supplier),
    ITEMS.selectinload(RequisitionItem.quotations).joinedload(SupplierQuotation.supplier),
)


def get(session: Session, requisition_id: int) -> Requisition | None:
    return session.scalar(
        select(Requisition)
        .where(Requisition.requisition_id == requisition_id)
        .options(*DETAILS)
        .execution_options(populate_existing=True)
    )


def search(
    session: Session, page: PageRequest, filters: RequisitionFilter, user_id: int
) -> tuple[list[Requisition], int]:
    query = select(Requisition).options(
        joinedload(Requisition.requester), ITEMS.joinedload(RequisitionItem.material)
    )
    if filters.search:
        query = query.where(_matches(filters.search))
    if filters.status is not None:
        query = query.where(Requisition.status == filters.status)
    if filters.mine:
        query = query.where(Requisition.requested_by == user_id)
    if filters.waiting_for_me:
        query = query.where(*_waits_for(user_id))
    return fetch_page(session, query, page, filters.sort, {"created_at": Requisition.requisition_id})


def _matches(text: str):
    conditions = [
        contains_text(text, Requisition.justification),
        exists().where(
            RequisitionItem.requisition_id == Requisition.requisition_id,
            RequisitionItem.material_id == Material.material_id,
            contains_text(text, Material.material_code, Material.material_name),
        ),
    ]
    # "PR-0012", "pr 12" and "12" all mean the same one.
    if number := re.fullmatch(r"(?:pr[-\s]*)?0*(\d{1,9})", text, re.IGNORECASE):
        conditions.append(Requisition.requisition_id == int(number[1]))
    return or_(*conditions)


def _of_current_version():
    return (
        Approval.document_type == DOCUMENT_TYPE,
        Approval.document_id == Requisition.requisition_id,
        Approval.document_version == Requisition.version,
    )


def _waits_for(user_id: int) -> tuple:
    """It is this person's turn, and they neither raised it, sent it, nor approved an earlier step."""
    return (
        Requisition.status == RequisitionStatus.SUBMITTED,
        Requisition.requested_by != user_id,
        Requisition.submitted_by != user_id,
        exists().where(
            *_of_current_version(),
            Approval.decision == Decision.PENDING,
            Approval.role_id == User.role_id,
            User.user_id == user_id,
        ),
        ~exists().where(*_of_current_version(), Approval.approver_id == user_id),
    )


def pending_roles(session: Session, requisition_ids: Collection[int]) -> dict[int, str]:
    """Whose turn it is, by requisition ID."""
    rows = session.execute(
        select(Approval.document_id, Role.role_name)
        .join(Approval.role)
        .where(
            Approval.document_type == DOCUMENT_TYPE,
            Approval.document_id.in_(requisition_ids),
            Approval.decision == Decision.PENDING,
        )
    )
    return {document_id: role_name for document_id, role_name in rows}


def approvals_of(session: Session, requisition_id: int) -> list[Approval]:
    """Every step so far, newest version first."""
    return list(
        session.scalars(
            select(Approval)
            .where(Approval.document_type == DOCUMENT_TYPE, Approval.document_id == requisition_id)
            .order_by(Approval.document_version.desc(), Approval.step_number)
            .options(joinedload(Approval.role), joinedload(Approval.approver))
            .execution_options(populate_existing=True)
        )
    )


def uses_material(session: Session, material_id: int) -> bool:
    query = select(RequisitionItem.req_item_id).where(RequisitionItem.material_id == material_id)
    return session.scalar(query.limit(1)) is not None


def open_steps_of_role(session: Session, role_id: int) -> set[int]:
    """The step numbers for which a requisition still needs this role."""
    query = select(Approval.step_number).where(
        Approval.role_id == role_id, Approval.decision.in_(OPEN_DECISIONS)
    )
    return set(session.scalars(query.distinct()))
