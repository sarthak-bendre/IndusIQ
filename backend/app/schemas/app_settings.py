from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.common import AsText, optional_text

Weight = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2), AsText]


class AppSettings(BaseModel):
    """What the Administrator can change without touching a file. Each field is a row of APP_SETTINGS."""

    company_name: optional_text(120) = Field(None, description="Printed on purchase orders")
    company_address: optional_text(300) = None
    over_receipt_percent: Annotated[Decimal, Field(ge=0, le=50, decimal_places=2), AsText] = Field(
        Decimal(0), description="How much more than ordered may be received"
    )
    # How much each part counts in a supplier's score. Together they are 100.
    score_weight_delivery: Weight = Decimal(35)
    score_weight_quality: Weight = Decimal(30)
    score_weight_cost: Weight = Decimal(20)
    score_weight_reliability: Weight = Decimal(15)
