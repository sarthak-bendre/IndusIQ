"""Login, login sessions, and finding out who is calling."""

from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings
from app.core.errors import AppError
from app.db.types import utc_now
from app.models import RefreshToken, User
from app.repositories import audit as audit_repository
from app.repositories import refresh_tokens, users
from app.schemas.auth import CurrentUser
from app.services import audit

LOGIN = "login"
FAILED = "failed"


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    user: CurrentUser


def not_signed_in(message: str = "Sign in to continue.") -> AppError:
    return AppError("not_signed_in", message, status_code=401, headers={"WWW-Authenticate": "Bearer"})


def log_in(session: Session, settings: Settings, email: str, password: str) -> IssuedTokens:
    # The lock makes guesses for one account wait their turn, so many at once cannot pass the limit.
    user = users.lock_by_email(session, email)
    _refuse_repeated_failures(session, settings, email)

    password_matches = security.verify_password(password, user.password_hash if user else None)
    if not password_matches or not user.is_active:
        audit.record(session, user_id=None, action=FAILED, entity_type=LOGIN, entity_id=email)
        session.commit()
        # The same answer for a wrong email, a wrong password and a deactivated user.
        raise AppError("wrong_credentials", "The email or password is not correct.", status_code=401)

    audit.record(session, user_id=user.user_id, action="succeeded", entity_type=LOGIN, entity_id=email)
    refresh_tokens.delete_expired(session, user.user_id, utc_now())
    tokens = _issue_tokens(session, settings, user, session_id=uuid4().hex)
    session.commit()
    return tokens


def refresh(session: Session, settings: Settings, refresh_token: str | None) -> IssuedTokens:
    """Swap a refresh token for a new pair. Each token works once."""
    if not refresh_token:
        raise not_signed_in()
    now = utc_now()
    stored = refresh_tokens.lock_by_hash(session, security.hash_refresh_token(refresh_token))
    if stored is None or stored.revoked_at or stored.expires_at <= now:
        raise not_signed_in()

    if stored.used_at:
        # Someone kept a copy of this token. We cannot tell who is genuine, so end the session.
        refresh_tokens.revoke_session(session, stored.session_id, now)
        audit.record(
            session,
            user_id=stored.user_id,
            action="session_ended",
            entity_type="user",
            entity_id=stored.user_id,
            entity_name=stored.user.name,
            after={"reason": "A used refresh token was sent again"},
        )
        session.commit()
        raise not_signed_in()

    user = users.get_with_permissions(session, stored.user_id)
    if not user.is_active:
        raise not_signed_in()
    stored.used_at = now
    tokens = _issue_tokens(session, settings, user, session_id=stored.session_id)
    session.commit()
    return tokens


def log_out(session: Session, refresh_token: str | None) -> None:
    """End the login session. Safe to call when it has already ended."""
    if not refresh_token:
        return
    stored = refresh_tokens.lock_by_hash(session, security.hash_refresh_token(refresh_token))
    if stored is None or stored.revoked_at:
        return
    refresh_tokens.revoke_session(session, stored.session_id, utc_now())
    audit.record(
        session,
        user_id=stored.user_id,
        action="signed_out",
        entity_type="user",
        entity_id=stored.user_id,
        entity_name=stored.user.name,
    )
    session.commit()


def load_current_user(session: Session, settings: Settings, access_token: str | None) -> CurrentUser:
    """Read the user on every request, so a deactivation or role change takes effect at once."""
    user_id = security.read_access_token(access_token, settings) if access_token else None
    user = users.get_with_permissions(session, user_id) if user_id else None
    if user is None or not user.is_active:
        raise not_signed_in()
    return describe(user)


def describe(user: User) -> CurrentUser:
    return CurrentUser(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        role_name=user.role.role_name,
        permissions=[permission.code for permission in user.role.permissions],
    )


def _refuse_repeated_failures(session: Session, settings: Settings, email: str) -> None:
    window = timedelta(minutes=settings.login_attempt_minutes)
    now = utc_now()
    latest = audit_repository.latest_actions(
        session, LOGIN, email, since=now - window, limit=settings.login_attempt_limit
    )
    if len(latest) < settings.login_attempt_limit or any(action != FAILED for action, _ in latest):
        return
    _, oldest = latest[-1]
    seconds = max(1, round((oldest + window - now).total_seconds()))
    raise AppError(
        "too_many_attempts",
        f"Too many failed attempts. Try again in {-(-seconds // 60)} min.",
        status_code=429,
        headers={"Retry-After": str(seconds)},
    )


def _issue_tokens(session: Session, settings: Settings, user: User, session_id: str) -> IssuedTokens:
    refresh_token = security.new_refresh_token()
    refresh_tokens.add(
        session,
        RefreshToken(
            user_id=user.user_id,
            session_id=session_id,
            token_hash=security.hash_refresh_token(refresh_token),
            expires_at=utc_now() + timedelta(days=settings.refresh_token_days),
        ),
    )
    return IssuedTokens(security.create_access_token(user.user_id, settings), refresh_token, describe(user))
