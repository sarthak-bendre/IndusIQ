"""Import every model here, so Alembic and the ORM know all the tables."""

from app.models.access import Permission, RefreshToken, Role, User, role_permissions
from app.models.alerts import Alert, AlertCheck, AlertView
from app.models.app_settings import AppSetting
from app.models.audit import AuditLog
from app.models.inventory import IdempotencyKey, Inventory, StockMovement
from app.models.master_data import Material, Supplier, SupplierMaterial, Warehouse
from app.models.orders import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseOrder,
    PurchaseOrderItem,
    QualityInspection,
)
from app.models.procurement import (
    Approval,
    ApprovalRule,
    Requisition,
    RequisitionItem,
    SupplierQuotation,
)
from app.models.production import (
    Bom,
    BomItem,
    MaterialRequirement,
    Product,
    ProductionPlan,
    StockReservation,
)

__all__ = [
    "Alert",
    "AlertCheck",
    "AlertView",
    "AppSetting",
    "Approval",
    "ApprovalRule",
    "AuditLog",
    "Bom",
    "BomItem",
    "GoodsReceipt",
    "GoodsReceiptItem",
    "IdempotencyKey",
    "Inventory",
    "Material",
    "MaterialRequirement",
    "Permission",
    "Product",
    "ProductionPlan",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "QualityInspection",
    "RefreshToken",
    "Requisition",
    "RequisitionItem",
    "Role",
    "StockMovement",
    "StockReservation",
    "Supplier",
    "SupplierMaterial",
    "SupplierQuotation",
    "User",
    "Warehouse",
    "role_permissions",
]
