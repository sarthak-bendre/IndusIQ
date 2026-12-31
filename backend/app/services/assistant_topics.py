"""Everything the assistant can answer.

Each topic asks the service that also fills a page. So a figure here is the figure there, and a topic
needs the same permission as its page. There is no other way to any data: the language model can only
name one of these topics.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.permissions import PermissionCode
from app.schemas.auth import CurrentUser
from app.services.analytics import APPROVES, FOLLOWS_ORDERS
from app.services.assistant_finding import Asked, Found
from app.services.assistant_purchasing import (
    delivery_words,
    find_approvals,
    find_late_orders,
    find_open_orders,
    find_price_increases,
    find_spending,
    quality_words,
    rank_suppliers,
    score_words,
)
from app.services.assistant_stock import (
    find_excess_stock,
    find_material_stock,
    find_reorder,
    find_shortages,
    find_slow_stock,
    find_stock_value,
)


@dataclass(frozen=True)
class Topic:
    title: str
    meaning: str  # Tells the language model when to choose it.
    example: str
    permissions: tuple[PermissionCode, ...]  # One of them is enough.
    find: Callable[[Session, CurrentUser, Asked], Found]
    follows: frozenset[str] = frozenset()  # Of period, material and supplier.
    needs_material: bool = False


NOW = frozenset({"material"})
TOPICS = {
    "reorder": Topic(
        "What to reorder",
        "materials that are low, below the reorder point or safety stock, or that should be bought now",
        "Which materials are below the reorder point?",
        (PermissionCode.STOCK_VIEW,),
        find_reorder,
        NOW,
    ),
    "material_stock": Topic(
        "Stock of a material",
        "how much of one named material is there, or in which warehouse it is",
        "How many BRG-6205 do we have?",
        (PermissionCode.STOCK_VIEW,),
        find_material_stock,
        NOW,
        needs_material=True,
    ),
    "shortages": Topic(
        "Shortages for production",
        "what is missing for production, whether the plans can be built, why a material is at risk of shortage",
        "What is missing for production?",
        (PermissionCode.SHORTAGE_VIEW,),
        find_shortages,
        NOW,
    ),
    "slow_stock": Topic(
        "Slow stock",
        "stock that nobody uses: slow-moving, dead, old or unused",
        "Which stock has not been used for a long time?",
        (PermissionCode.STOCK_VIEW, PermissionCode.SPEND_VIEW),
        find_slow_stock,
        NOW,
    ),
    "excess_stock": Topic(
        "Excess stock",
        "stock that is more than needed: too much, excess, overstocked",
        "What do we have too much of?",
        (PermissionCode.STOCK_VIEW, PermissionCode.SPEND_VIEW),
        find_excess_stock,
        NOW,
    ),
    "stock_value": Topic(
        "Stock value",
        "what the stock or inventory is worth in money",
        "What is our stock worth?",
        (PermissionCode.SPEND_VIEW,),
        find_stock_value,
        frozenset({"period", "material"}),
    ),
    "spending": Topic(
        "Purchase spending",
        "how much money was spent on purchases or procurement, in total, at a supplier or on a material",
        "What is our procurement spend this quarter?",
        (PermissionCode.SPEND_VIEW,),
        find_spending,
        frozenset({"period", "material", "supplier"}),
    ),
    "supplier_scores": Topic(
        "Supplier scores",
        "how good suppliers are overall: score, ranking, comparison, best or worst supplier",
        "Which supplier has the best score?",
        (PermissionCode.SUPPLIER_VIEW_SCORES,),
        rank_suppliers("score", score_words),
        frozenset({"period", "supplier"}),
    ),
    "supplier_delivery": Topic(
        "Deliveries on time",
        "which suppliers deliver on time or late, delivery record, punctuality",
        "Which supplier has the best on-time delivery record?",
        (PermissionCode.SUPPLIER_VIEW_SCORES,),
        rank_suppliers("delivery", delivery_words),
        frozenset({"period", "supplier"}),
    ),
    "supplier_quality": Topic(
        "Quality of deliveries",
        "the quality of what suppliers deliver, rejected or faulty goods",
        "Which supplier delivers the best quality?",
        (PermissionCode.SUPPLIER_VIEW_SCORES,),
        rank_suppliers("quality", quality_words),
        frozenset({"period", "supplier"}),
    ),
    "price_increases": Topic(
        "Price increases",
        "purchase prices that went up or became more expensive",
        "Which prices went up in the last 90 days?",
        (PermissionCode.SUPPLIER_VIEW_PRICES,),
        find_price_increases,
        frozenset({"period", "material", "supplier"}),
    ),
    "late_orders": Topic(
        "Late orders",
        "purchase orders and deliveries that are late, delayed or overdue now",
        "Which orders are late?",
        FOLLOWS_ORDERS,
        find_late_orders,
        frozenset({"material", "supplier"}),
    ),
    "open_orders": Topic(
        "Open orders",
        "purchase orders that are open, pending or still to arrive",
        "Which orders are still open?",
        FOLLOWS_ORDERS,
        find_open_orders,
        frozenset({"material", "supplier"}),
    ),
    "approvals": Topic(
        "Waiting for approval",
        "requisitions that wait for my approval",
        "What is waiting for my approval?",
        APPROVES,
        find_approvals,
    ),
}
