"""Permission names, which of them reveal money, and which an approval step needs."""

from enum import StrEnum


class PermissionCode(StrEnum):
    """Must match the PERMISSIONS table. A test compares them."""

    SYSTEM_MANAGE = "system.manage"
    MATERIAL_MANAGE = "material.manage"
    SUPPLIER_MANAGE = "supplier.manage"
    STOCK_VIEW = "stock.view"
    STOCK_MOVE = "stock.move"
    PRODUCTION_MANAGE = "production.manage"
    SHORTAGE_VIEW = "shortage.view"
    REQUISITION_CREATE = "requisition.create"
    REQUISITION_APPROVE = "requisition.approve"
    REQUISITION_APPROVE_HIGH_VALUE = "requisition.approve_high_value"
    PURCHASE_ORDER_MANAGE = "purchase_order.manage"
    SUPPLIER_VIEW_PRICES = "supplier.view_prices"
    SUPPLIER_VIEW_SCORES = "supplier.view_scores"
    SPEND_VIEW = "spend.view"
    AUDIT_VIEW = "audit.view"
    ASSISTANT_ASK = "assistant.ask"


# Any one of these is enough. Everyone else gets null, here and in the audit log.
SEES_SUPPLIER_PRICE = (PermissionCode.SUPPLIER_VIEW_PRICES,)
SEES_STANDARD_COST = (
    PermissionCode.MATERIAL_MANAGE,
    PermissionCode.SUPPLIER_VIEW_PRICES,
    PermissionCode.SPEND_VIEW,
)
# On requisitions and orders. Whoever approves by value must see the value.
SEES_PURCHASE_VALUE = (
    PermissionCode.SUPPLIER_VIEW_PRICES,
    PermissionCode.REQUISITION_APPROVE,
    PermissionCode.REQUISITION_APPROVE_HIGH_VALUE,
)


def approval_permission(step_number: int) -> PermissionCode:
    if step_number == 1:
        return PermissionCode.REQUISITION_APPROVE
    return PermissionCode.REQUISITION_APPROVE_HIGH_VALUE
