"""Import every model here, so Alembic and the ORM know all the tables."""

from app.models.access import Permission, RefreshToken, Role, User, role_permissions
from app.models.audit import AuditLog
from app.models.master_data import Material, Supplier, SupplierMaterial, Warehouse

__all__ = [
    "AuditLog",
    "Material",
    "Permission",
    "RefreshToken",
    "Role",
    "Supplier",
    "SupplierMaterial",
    "User",
    "Warehouse",
    "role_permissions",
]
