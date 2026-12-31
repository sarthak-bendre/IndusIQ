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
    # The planning periods, in days.
    usage_days: Annotated[int, Field(ge=7, le=365)] = Field(90, description="For the average use")
    order_days: Annotated[int, Field(ge=1, le=365)] = Field(30, description="How long an order should last")
    slow_days: Annotated[int, Field(ge=7, le=1095)] = Field(90, description="Unused for so long, it is slow")
    excess_days: Annotated[int, Field(ge=7, le=1095)] = Field(
        180, description="Stock that would last longer than this is in excess"
    )
    price_increase_percent: Annotated[Decimal, Field(gt=0, le=1000, decimal_places=2), AsText] = Field(
        Decimal(10), description="A price that rose by this much since the last order is pointed out"
    )


class CompanyOut(BaseModel):
    """What every page shows. The other settings are only for the Administrator."""

    company_name: str | None
