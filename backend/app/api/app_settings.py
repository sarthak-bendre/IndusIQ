from fastapi import APIRouter

from app.api.users import Administrator
from app.db.session import SessionDep
from app.schemas.app_settings import AppSettings
from app.services import app_settings

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("")
def get_settings(_user: Administrator, session: SessionDep) -> AppSettings:
    return app_settings.get(session)


@router.put("")
def replace_settings(user: Administrator, session: SessionDep, data: AppSettings) -> AppSettings:
    return app_settings.replace(session, user.user_id, data)
