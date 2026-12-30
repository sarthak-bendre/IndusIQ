from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.permissions import PermissionCode, require_permission
from app.db.session import SessionDep
from app.schemas.audit import AuditEntry, AuditFilter
from app.schemas.auth import CurrentUser
from app.schemas.common import Page, PageDep
from app.services import audit

router = APIRouter(prefix="/audit-logs", tags=["Audit log"])


@router.get("")
def list_audit_logs(
    _user: Annotated[CurrentUser, Depends(require_permission(PermissionCode.AUDIT_VIEW))],
    session: SessionDep,
    page: PageDep,
    filters: Annotated[AuditFilter, Query()],
) -> Page[AuditEntry]:
    """Newest first."""
    return audit.list_entries(session, page, filters)
