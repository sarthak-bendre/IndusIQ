from fastapi import APIRouter

from app.api.access import CurrentUserDep
from app.api.users import Administrator
from app.db.session import SessionDep
from app.schemas.app_settings import AppSettings, CompanyOut
from app.services import app_settings

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("")
def get_settings(_user: Administrator, session: SessionDep) -> AppSettings:
    return app_settings.get(session)


@router.put("")
def replace_settings(user: Administrator, session: SessionDep, data: AppSettings) -> AppSettings:
    return app_settings.replace(session, user.user_id, data)


@router.get("/company")
def get_company(_user: CurrentUserDep, session: SessionDep) -> CompanyOut:
    return CompanyOut(company_name=app_settings.get(session).company_name)
