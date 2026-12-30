from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AppSetting(Base):
    """One setting that the Administrator can change. Migrations add the rows."""

    __tablename__ = "app_settings"

    setting_name: Mapped[str] = mapped_column(String(60), primary_key=True)
    setting_value: Mapped[str | None] = mapped_column(String(500))
