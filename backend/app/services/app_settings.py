"""Settings that the Administrator changes on screen."""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AppSetting
from app.schemas.app_settings import AppSettings
from app.schemas.common import plain_number
from app.services import audit


def get(session: Session) -> AppSettings:
    rows = session.scalars(select(AppSetting))
    return AppSettings(**{row.setting_name: row.setting_value for row in rows if row.setting_value is not None})


def replace(session: Session, actor_id: int | None, new: AppSettings) -> AppSettings:
    """Scripts pass None as the user."""
    rows = {
        row.setting_name: row
        for row in session.scalars(select(AppSetting).order_by(AppSetting.setting_name).with_for_update())
    }
    before = {name: row.setting_value for name, row in rows.items()}
    for name, value in new:
        rows[name].setting_value = _as_text(value)
    if changed := audit.differences(before, {name: row.setting_value for name, row in rows.items()}):
        audit.record(session, user_id=actor_id, action="updated", entity_type="settings", **changed)
    session.commit()
    return new


def _as_text(value: Any) -> str | None:
    return plain_number(value) if isinstance(value, Decimal) else value
