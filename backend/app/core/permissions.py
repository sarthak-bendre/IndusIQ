"""Permission names, and the checks that every protected endpoint uses."""

from enum import StrEnum
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import AppError
from app.db.session import SessionDep, SettingsDep
from app.schemas.auth import CurrentUser
from app.services import audit, auth


class PermissionCode(StrEnum):
    """Must match the PERMISSIONS table. A test compares them."""

    SYSTEM_MANAGE = "system.manage"
    MATERIAL_MANAGE = "material.manage"
    SUPPLIER_MANAGE = "supplier.manage"
    STOCK_VIEW = "stock.view"
    STOCK_MOVE = "stock.move"
    PRODUCTION_MANAGE = "production.manage"
    SHORTAGE_VIEW = "shortage.view"
    REQUISITION_CREATE = "requisition.create"
    REQUISITION_APPROVE = "requisition.approve"
    REQUISITION_APPROVE_HIGH_VALUE = "requisition.approve_high_value"
    PURCHASE_ORDER_MANAGE = "purchase_order.manage"
    SUPPLIER_VIEW_PRICES = "supplier.view_prices"
    SUPPLIER_VIEW_SCORES = "supplier.view_scores"
    SPEND_VIEW = "spend.view"
    AUDIT_VIEW = "audit.view"
    ASSISTANT_ASK = "assistant.ask"


bearer = HTTPBearer(auto_error=False, description="The access_token from POST /api/auth/login")


def get_current_user(
    session: SessionDep,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser:
    return auth.load_current_user(session, settings, credentials.credentials if credentials else None)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def require_permission(code: PermissionCode):
    """Use as: user: Annotated[CurrentUser, Depends(require_permission(PermissionCode.STOCK_VIEW))]"""

    def check(request: Request, session: SessionDep, user: CurrentUserDep) -> CurrentUser:
        if code not in user.permissions:
            audit.record_denied(session, user.user_id, code, f"{request.method} {request.url.path}")
            raise AppError("not_allowed", "Your role does not allow this.", status_code=403)
        return user

    return check
