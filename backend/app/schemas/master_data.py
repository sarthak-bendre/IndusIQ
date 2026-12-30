"""Requests and responses for materials, warehouses, suppliers and supplier materials."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.schemas.common import (
    Code,
    Email,
    Money,
    PositiveQuantity,
    Quantity,
    Text120,
    Update,
    optional_text,
    text,
)


class Unit(StrEnum):
    """How a material is counted. To add a unit, add it here and in the page's schemas.js."""

    PIECE = "pcs"
    SET = "set"
    KILOGRAM = "kg"
    METRE = "m"
    SQUARE_METRE = "sq m"
    LITRE = "l"

    @property
    def is_whole(self) -> bool:
        """Half a bearing does not exist."""
        return self in (Unit.PIECE, Unit.SET)


OptionalEmail = Annotated[
    Email | None, BeforeValidator(lambda v: None if isinstance(v, str) and not v.strip() else v)
]
LeadTime = Annotated[int, Field(ge=0, le=730)]
MaterialSort = Literal[
    "material_code", "-material_code", "material_name", "-material_name", "category", "-category"
]
WarehouseSort = Literal["warehouse_code", "-warehouse_code", "warehouse_name", "-warehouse_name"]
SupplierSort = Literal["name", "-name", "created_at", "-created_at"]


class Record(BaseModel):
    """Base for responses that are built straight from a table row."""

    model_config = ConfigDict(from_attributes=True)

    is_active: bool
    created_at: datetime


class MaterialCreate(BaseModel):
    material_code: Code
    material_name: Text120
    category: text(60)
    unit: Unit
    standard_cost: Money
    safety_stock: Quantity = Decimal(0)
    reorder_level: Quantity | None = None


class MaterialUpdate(Update):
    material_code: Code = None
    material_name: Text120 = None
    category: text(60) = None
    unit: Unit = None
    standard_cost: Money = None
    safety_stock: Quantity = None
    reorder_level: Quantity | None = None


class MaterialOut(Record):
    material_id: int
    material_code: str
    material_name: str
    category: str
    unit: Unit
    standard_cost: Money | None = Field(description="null if your role may not see costs")
    safety_stock: Quantity
    reorder_level: Quantity | None


class WarehouseCreate(BaseModel):
    warehouse_code: Code
    warehouse_name: Text120
    location: optional_text(200) = None


class WarehouseUpdate(Update):
    warehouse_code: Code = None
    warehouse_name: Text120 = None
    location: optional_text(200) = None


class WarehouseOut(Record):
    warehouse_id: int
    warehouse_code: str
    warehouse_name: str
    location: str | None


class SupplierCreate(BaseModel):
    name: Text120
    contact_person: optional_text(120) = None
    email: OptionalEmail = None
    phone: optional_text(40) = None
    address: optional_text(300) = None
    payment_terms: optional_text(120) = None


class SupplierUpdate(SupplierCreate, Update):
    name: Text120 = None


class SupplierOut(Record):
    supplier_id: int
    name: str
    contact_person: str | None
    email: str | None
    phone: str | None
    address: str | None
    payment_terms: str | None


class SupplierMaterialCreate(BaseModel):
    material_id: int
    supplier_part_number: optional_text(60) = None
    unit_price: Money
    lead_time_days: LeadTime
    min_order_quantity: PositiveQuantity = Decimal(1)
    pack_size: PositiveQuantity = Decimal(1)


class SupplierMaterialUpdate(Update):
    supplier_part_number: optional_text(60) = None
    unit_price: Money = None
    lead_time_days: LeadTime = None
    min_order_quantity: PositiveQuantity = None
    pack_size: PositiveQuantity = None


class SupplierMaterialOut(Record):
    supplier_id: int
    supplier_name: str
    supplier_is_active: bool
    material_id: int
    material_code: str
    material_name: str
    material_is_active: bool
    unit: Unit
    supplier_part_number: str | None
    unit_price: Money | None = Field(description="null if your role may not see supplier prices")
    lead_time_days: int
    min_order_quantity: Quantity
    pack_size: Quantity
