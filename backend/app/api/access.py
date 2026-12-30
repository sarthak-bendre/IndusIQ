"""Who is calling, and may they? Every protected endpoint depends on this."""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.db.session import SessionDep, SettingsDep
from app.schemas.auth import CurrentUser
from app.services import audit, auth

bearer = HTTPBearer(auto_error=False, description="The access_token from POST /api/auth/login")


def get_current_user(
    session: SessionDep,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> CurrentUser:
    return auth.load_current_user(session, settings, credentials.credentials if credentials else None)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def require_permission(*any_of: PermissionCode):
    """Use as: user: Annotated[CurrentUser, Depends(require_permission(PermissionCode.STOCK_VIEW))]

    With several permissions, one of them is enough.
    """

    def check(request: Request, session: SessionDep, user: CurrentUserDep) -> CurrentUser:
        if not user.can(*any_of):
            needed = " or ".join(any_of)
            audit.record_denied(session, user.user_id, needed, f"{request.method} {request.url.path}")
            raise AppError("not_allowed", "Your role does not allow this.", status_code=403)
        return user

    return check
