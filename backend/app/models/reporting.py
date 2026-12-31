"""The views that reports read. Migration 0009 says what each column means.

They have their own metadata, because Alembic must not take them for tables.
"""

from sqlalchemy import Column, Date, Integer, MetaData, String, Table

from app.db.types import MONEY, QUANTITY

views = MetaData()

INSPECTED_GOODS = Table(
    "v_inspected_goods",
    views,
    Column("receipt_item_id", Integer),
    Column("receipt_id", Integer),
    Column("received_on", Date),
    Column("po_id", Integer),
    Column("supplier_id", Integer),
    Column("material_id", Integer),
    Column("unit_price", MONEY),
    Column("quantity", QUANTITY),
    Column("accepted_quantity", QUANTITY),
    Column("rejected_quantity", QUANTITY),
    Column("reason", String),
    Column("inspected_value", MONEY),
    Column("spend", MONEY),
    Column("standard_value", MONEY),
)
ORDER_DELIVERIES = Table(
    "v_order_deliveries",
    views,
    Column("po_id", Integer),
    Column("supplier_id", Integer),
    Column("status", String),
    Column("expected_date", Date),
    Column("last_received_on", Date),
    Column("is_complete", Integer),
    Column("is_on_time", Integer),
    Column("ordered_value", MONEY),
    Column("arrived_value", MONEY),
)
MATERIAL_STOCK = Table(
    "v_material_stock",
    views,
    Column("material_id", Integer),
    Column("quantity_on_hand", QUANTITY),
    Column("quantity_reserved", QUANTITY),
    Column("quantity_available", QUANTITY),
    Column("low_stock_level", QUANTITY),
    Column("stock_value", MONEY),
    Column("is_low", Integer),
)
