from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.access import require_permission
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep
from app.schemas.requisitions import (
    ApproveRequest,
    QuotationCreate,
    QuotationInput,
    RejectRequest,
    RequisitionCreate,
    RequisitionFilter,
    RequisitionOut,
    RequisitionSummary,
    RequisitionUpdate,
    SeenVersion,
)
from app.services import requisitions

router = APIRouter(prefix="/procurement/requisitions", tags=["Requisitions"])

APPROVE = (PermissionCode.REQUISITION_APPROVE, PermissionCode.REQUISITION_APPROVE_HIGH_VALUE)
RequisitionReader = Annotated[
    CurrentUser,
    Depends(
        require_permission(
            PermissionCode.REQUISITION_CREATE, *APPROVE, PermissionCode.PURCHASE_ORDER_MANAGE
        )
    ),
]
RequisitionWriter = Annotated[CurrentUser, Depends(require_permission(PermissionCode.REQUISITION_CREATE))]
# Any approver may ask. Whether it is their turn depends on the requisition.
Approver = Annotated[CurrentUser, Depends(require_permission(*APPROVE))]


def _require_price_access(
    user: RequisitionWriter,
    _user: Annotated[CurrentUser, Depends(require_permission(PermissionCode.SUPPLIER_VIEW_PRICES))],
) -> CurrentUser:
    return user


QuotationEditor = Annotated[CurrentUser, Depends(_require_price_access)]


@router.get("")
def list_requisitions(
    user: RequisitionReader,
    session: SessionDep,
    page: PageDep,
    filters: Annotated[RequisitionFilter, Query()],
) -> Page[RequisitionSummary]:
    return requisitions.list_requisitions(session, user, page, filters)


@router.post("", status_code=201)
def create_requisition(
    user: RequisitionWriter, session: SessionDep, data: RequisitionCreate
) -> RequisitionOut:
    """Save a draft. Nothing is asked of anyone until it is submitted."""
    return requisitions.create(session, user, data)


@router.get("/{requisition_id}")
def get_requisition(user: RequisitionReader, session: SessionDep, requisition_id: int) -> RequisitionOut:
    return requisitions.get_requisition(session, user, requisition_id)


@router.put("/{requisition_id}")
def update_requisition(
    user: RequisitionWriter, session: SessionDep, requisition_id: int, data: RequisitionUpdate
) -> RequisitionOut:
    """Replace the content of a draft. A material that stays keeps its quotations."""
    return requisitions.update(session, user, requisition_id, data)


@router.post("/{requisition_id}/submit")
def submit_requisition(
    user: RequisitionWriter, session: SessionDep, requisition_id: int, data: SeenVersion
) -> RequisitionOut:
    """Ask for approval. The value decides how many steps it needs."""
    return requisitions.submit(session, user, requisition_id, data)


@router.post("/{requisition_id}/approve")
def approve_requisition(
    user: Approver, session: SessionDep, requisition_id: int, data: ApproveRequest
) -> RequisitionOut:
    return requisitions.approve(session, user, requisition_id, data)


@router.post("/{requisition_id}/reject")
def reject_requisition(
    user: Approver, session: SessionDep, requisition_id: int, data: RejectRequest
) -> RequisitionOut:
    return requisitions.reject(session, user, requisition_id, data)


@router.post("/{requisition_id}/revise")
def revise_requisition(user: RequisitionWriter, session: SessionDep, requisition_id: int) -> RequisitionOut:
    """Turn a rejected or approved requisition back into a draft, for example because prices rose."""
    return requisitions.revise(session, user, requisition_id)


@router.post("/{requisition_id}/items/{req_item_id}/quotations", status_code=201)
def add_quotation(
    user: QuotationEditor, session: SessionDep, requisition_id: int, req_item_id: int, data: QuotationCreate
) -> RequisitionOut:
    return requisitions.add_quotation(session, user, requisition_id, req_item_id, data)


@router.put("/{requisition_id}/quotations/{quotation_id}")
def update_quotation(
    user: QuotationEditor, session: SessionDep, requisition_id: int, quotation_id: int, data: QuotationInput
) -> RequisitionOut:
    return requisitions.update_quotation(session, user, requisition_id, quotation_id, data)


@router.delete("/{requisition_id}/quotations/{quotation_id}")
def remove_quotation(
    user: QuotationEditor, session: SessionDep, requisition_id: int, quotation_id: int
) -> RequisitionOut:
    return requisitions.remove_quotation(session, user, requisition_id, quotation_id)


@router.post("/{requisition_id}/quotations/{quotation_id}/choose")
def choose_quotation(
    user: QuotationEditor, session: SessionDep, requisition_id: int, quotation_id: int
) -> RequisitionOut:
    """Use this supplier and this price for the line."""
    return requisitions.choose_quotation(session, user, requisition_id, quotation_id)
