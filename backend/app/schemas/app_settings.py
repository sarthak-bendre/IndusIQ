from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.common import AsText, optional_text


class AppSettings(BaseModel):
    """What the Administrator can change without touching a file. Each field is a row of APP_SETTINGS."""

    company_name: optional_text(120) = Field(None, description="Printed on purchase orders")
    company_address: optional_text(300) = None
    over_receipt_percent: Annotated[Decimal, Field(ge=0, le=50, decimal_places=2), AsText] = Field(
        Decimal(0), description="How much more than ordered may be received"
    )
