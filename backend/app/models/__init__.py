"""Import every model here, so Alembic and the ORM know all the tables."""

from app.models.access import Permission, RefreshToken, Role, User, role_permissions
from app.models.audit import AuditLog
from app.models.inventory import IdempotencyKey, Inventory, StockMovement
from app.models.master_data import Material, Supplier, SupplierMaterial, Warehouse
from app.models.procurement import (
    Approval,
    ApprovalRule,
    Requisition,
    RequisitionItem,
    SupplierQuotation,
)

__all__ = [
    "Approval",
    "ApprovalRule",
    "AuditLog",
    "IdempotencyKey",
    "Inventory",
    "Material",
    "Permission",
    "RefreshToken",
    "Requisition",
    "RequisitionItem",
    "Role",
    "StockMovement",
    "Supplier",
    "SupplierMaterial",
    "SupplierQuotation",
    "User",
    "Warehouse",
    "role_permissions",
]
