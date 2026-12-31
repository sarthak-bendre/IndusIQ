"""Measure how long every page needs with five years of data.

Uses only the test schema, and empties it first. Your own data is neither read nor changed. Run it when
no tests are running, because they use the same schema:
backend\\.venv\\Scripts\\python backend\\scripts\\check_speed.py

With --keep it measures again without filling the tables first.
"""

import logging
import sys
import time
from datetime import timedelta
from pathlib import Path
from statistics import median

import oracledb
from fastapi.testclient import TestClient
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.config import Settings
from app.core.dates import company_today
from app.core.security import create_access_token
from app.main import create_app
from app.models import User
from app.schemas.analytics import MOST_DAYS
from scripts import sample_volume
from scripts.schema_for_tests import app_settings, owner_settings, rebuild

# With twice the time that the slowest page needs, a busy PC raises no false alarm.
LIMIT_MS = 2000
# The newest records, because those are opened most.
IDS = {
    "material_id": 1200,
    "supplier_id": 50,
    "requisition_id": 11_950,
    "po_id": 11_650,
    "receipt_id": 11_650,
    "product_id": 40,
    "bom_id": 40,
    "plan_id": 2_990,
}
# What people type and choose, besides opening the page.
MORE = {
    "/api/inventory": ({"search": "bearing"}, {"warehouse_id": 2, "page": 40}),
    "/api/inventory/movements": (
        {"search": "challan 5"},
        {"material_id": 1200},
        {"movement_type": "transfer_in"},
        {"page": 2000},
    ),
    "/api/procurement/requisitions": ({"search": "bearing"}, {"status": "submitted"}, {"search": "PR-0500"}),
    "/api/procurement/purchase-orders": ({"search": "bearing"}, {"status": "open"}, {"late": True}),
    "/api/procurement/receipts": ({"search": "bearing"}, {"status": "pending_inspection"}),
    "/api/production/plans": ({"search": "pump"}, {"status": "confirmed"}),
    "/api/materials": ({"search": "bearing"},),
    "/api/audit-logs": ({"entity_type": "login"}, {"action": "denied"}, {"page": 3000}),
    "/api/analytics/procurement": ({"from": "LONGEST"},),
    "/api/analytics/inventory": ({"from": "LONGEST"},),
    "/api/analytics/suppliers": ({"from": "LONGEST"},),
}


def gather_statistics() -> None:
    """Oracle does this by itself at night. It decides with them how to run each query."""
    settings = owner_settings()
    password = settings.db_owner_password.get_secret_value()
    with oracledb.connect(user=settings.db_owner_user, password=password, dsn=settings.db_dsn) as connection:
        connection.cursor().execute("BEGIN DBMS_STATS.GATHER_SCHEMA_STATS(USER); END;")


def pages(app) -> list[tuple[str, dict]]:
    """Everything that can be read, once as it opens and once for each entry above."""
    long_ago = str(company_today() - timedelta(days=MOST_DAYS - 1))
    found = []
    for path, operations in app.openapi()["paths"].items():
        # The assistant asks the same services as the other pages.
        if "get" not in operations or path.startswith(("/api/auth", "/api/assistant")):
            continue
        for query in ({}, *MORE.get(path, ())):
            values = {name: long_ago if value == "LONGEST" else value for name, value in query.items()}
            found.append((path.format(**IDS), values))
    return found


def measure(app, settings: Settings, times: int = 3) -> list[tuple[float, int, str]]:
    """Milliseconds, status and page, the slowest first."""
    with app.state.session_factory() as session:
        people = list(session.scalars(select(User.user_id).order_by(User.user_id)))
    browser = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    results = []
    for path, query in pages(app):
        for person in people:
            headers = {"Authorization": f"Bearer {create_access_token(person, settings)}"}
            took = []
            for _ in range(times):
                start = time.perf_counter()
                status = browser.get(path, params=query, headers=headers).status_code
                took.append((time.perf_counter() - start) * 1000)
                if status == 403:
                    break
            if status != 403:
                break
        name = path + ("?" + "&".join(f"{key}={value}" for key, value in query.items()) if query else "")
        results.append((median(took), status, name))
    return sorted(results, reverse=True)


def main() -> int:
    settings = app_settings()
    app = create_app(settings)
    logging.disable(logging.INFO)
    if "--keep" not in sys.argv:
        print("Filling the test schema with five years of data. This takes about a minute.")
        rebuild()
        with app.state.session_factory() as session:
            sample_volume.fill(session)
        gather_statistics()

    results = measure(app, settings)
    for took, status, name in results:
        print(f"{took:7.0f} ms  {status}  {name}")
    wrong = [name for _, status, name in results if status != 200]
    slow = [name for took, _, name in results if took > LIMIT_MS]
    print(f"{len(results)} pages, half of them within {median(took for took, _, _ in results):.0f} ms.")
    if wrong or slow:
        print(f"PROBLEM: {len(slow)} need more than {LIMIT_MS} ms, and {len(wrong)} did not open.")
        return 1
    print(f"OK: none needs more than {LIMIT_MS} ms.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
