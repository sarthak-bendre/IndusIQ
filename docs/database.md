# The tables of IndusIQ

33 tables in four groups. Each is created by a migration in `backend/migrations/versions`, never by hand. A
line ends with a fork on the side that has many records.

Three rules hold everywhere:

- **The database checks too.** Quantities cannot fall below zero, and every reference has to exist. A mistake
  in the program cannot break these rules.
- **History cannot be changed.** The API may add stock movements and entries of the audit log. It has no right
  to change or delete them.
- **Quantities and amounts are exact decimals**, and every time is stored in UTC.

## Master data and stock

```mermaid
erDiagram
    materials ||--o{ inventory : "is in stock as"
    warehouses ||--o{ inventory : holds
    materials ||--o{ stock_movements : "moves in"
    warehouses ||--o{ stock_movements : records
    suppliers ||--o{ supplier_materials : offers
    materials ||--o{ supplier_materials : "is offered in"
    inventory {
        number quantity_on_hand
        number quantity_reserved
    }
    stock_movements {
        string movement_type
        number quantity
        number balance_after
    }
    supplier_materials {
        number unit_price
        number lead_time_days
        number min_order_quantity
        number pack_size
    }
```

`inventory` has one row for each material in each warehouse. It is always the sum of the
`stock_movements`, and `check_stock.py` proves it.

## Purchasing

```mermaid
erDiagram
    purchase_requisitions ||--|{ requisition_items : "asks for"
    requisition_items ||--o{ supplier_quotations : "is quoted in"
    suppliers ||--o{ supplier_quotations : sends
    purchase_requisitions ||--o{ purchase_orders : "is ordered with"
    suppliers ||--o{ purchase_orders : receives
    purchase_orders ||--|{ po_items : has
    requisition_items ||--o{ po_items : "is ordered as"
    purchase_orders ||--o{ goods_receipts : "arrives in"
    goods_receipts ||--|{ goods_receipt_items : has
    po_items ||--o{ goods_receipt_items : "arrives as"
    goods_receipt_items ||--o| quality_inspections : "is judged in"
    roles ||--o| approval_rules : "approves by"
    approvals }o--|| users : "is given by"
```

`approvals` keeps the document type and number instead of a reference, so that other documents can be
approved in the same way later. A delivery reaches the stock when its inspection accepts it.

## Production

```mermaid
erDiagram
    products ||--o{ bom_headers : "is built by"
    bom_headers ||--|{ bom_items : lists
    materials ||--o{ bom_items : "is used in"
    products ||--o{ production_plans : "is planned in"
    bom_headers ||--o{ production_plans : "is followed by"
    production_plans ||--o{ material_requirements : needs
    materials ||--o{ material_requirements : "is needed as"
    production_plans ||--o{ stock_reservations : "sets aside"
    materials ||--o{ stock_reservations : "is set aside as"
    warehouses ||--o{ stock_reservations : "keeps"
```

A bill of materials (BOM) has versions. A plan keeps the version and the requirements that it was confirmed
with, also when the BOM changes later.

## People, alerts and settings

```mermaid
erDiagram
    roles ||--o{ users : has
    roles ||--o{ role_permissions : has
    permissions ||--o{ role_permissions : "is given by"
    users ||--o{ refresh_tokens : "is signed in with"
    users ||--o{ audit_logs : causes
    users ||--o{ idempotency_keys : sends
    users ||--o| alert_views : "has seen alerts in"
```

Three tables stand alone. `alerts` keeps what was pointed out and when it was over, `alert_checks` the time
of the last check, and `app_settings` what the administrator can change on screen. `idempotency_keys` makes
sure that a click that is sent twice counts once.
