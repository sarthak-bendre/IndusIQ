from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response

from app.api.access import CurrentUserDep
from app.core.config import Settings
from app.db.session import SessionDep, SettingsDep
from app.schemas.auth import CurrentUser, LoginRequest, TokenResponse
from app.services import auth

router = APIRouter(prefix="/auth", tags=["Login"])

COOKIE = "indusiq_refresh"
# JavaScript cannot read the cookie, other sites cannot send it, and only these endpoints receive it.
COOKIE_OPTIONS = {"path": "/api/auth", "httponly": True, "secure": True, "samesite": "strict"}

RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE)]


def send_tokens(response: Response, settings: Settings, tokens: auth.IssuedTokens) -> TokenResponse:
    max_age = settings.refresh_token_days * 24 * 60 * 60
    response.set_cookie(COOKIE, tokens.refresh_token, max_age=max_age, **COOKIE_OPTIONS)
    return TokenResponse(
        access_token=tokens.access_token, expires_in=settings.access_token_minutes * 60, user=tokens.user
    )


@router.post("/login")
def log_in(
    data: LoginRequest, request: Request, response: Response, session: SessionDep, settings: SettingsDep
) -> TokenResponse:
    address = request.client.host if request.client else "unknown"
    with request.app.state.failed_logins.attempt(address):
        tokens = auth.log_in(session, settings, data.email, data.password)
    return send_tokens(response, settings, tokens)


@router.post("/refresh")
def refresh(
    response: Response, session: SessionDep, settings: SettingsDep, indusiq_refresh: RefreshCookie = None
) -> TokenResponse:
    """Swap the refresh cookie for a new access token and a new cookie."""
    return send_tokens(response, settings, auth.refresh(session, settings, indusiq_refresh))


@router.post("/logout", status_code=204)
def log_out(response: Response, session: SessionDep, indusiq_refresh: RefreshCookie = None) -> None:
    auth.log_out(session, indusiq_refresh)
    response.delete_cookie(COOKIE, **COOKIE_OPTIONS)


@router.get("/me")
def get_me(user: CurrentUserDep) -> CurrentUser:
    return user
