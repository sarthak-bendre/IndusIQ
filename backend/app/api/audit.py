from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.access import require_permission
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.schemas.audit import AuditEntry, AuditFilter
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep
from app.services import audit

router = APIRouter(prefix="/audit-logs", tags=["Audit log"])


@router.get("")
def list_audit_logs(
    user: Annotated[CurrentUser, Depends(require_permission(PermissionCode.AUDIT_VIEW))],
    session: SessionDep,
    page: PageDep,
    filters: Annotated[AuditFilter, Query()],
) -> Page[AuditEntry]:
    """Newest first. Prices are hidden from readers who may not see them."""
    return audit.list_entries(session, user, page, filters)
