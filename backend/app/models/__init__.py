"""Import every model here, so Alembic and the ORM know all the tables."""

from app.models.access import Permission, RefreshToken, Role, User, role_permissions
from app.models.audit import AuditLog
from app.models.inventory import IdempotencyKey, Inventory, StockMovement
from app.models.master_data import Material, Supplier, SupplierMaterial, Warehouse

__all__ = [
    "AuditLog",
    "IdempotencyKey",
    "Inventory",
    "Material",
    "Permission",
    "RefreshToken",
    "Role",
    "StockMovement",
    "Supplier",
    "SupplierMaterial",
    "User",
    "Warehouse",
    "role_permissions",
]
