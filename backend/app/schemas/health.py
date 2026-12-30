from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DatabaseHealth(BaseModel):
    status: Literal["up", "down"]
    response_ms: float | None = None


class HealthReport(BaseModel):
    status: Literal["ok", "degraded"]
    database: DatabaseHealth
    checked_at: datetime
