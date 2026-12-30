from datetime import datetime
from typing import Any

from pydantic import AwareDatetime, BaseModel


class AuditEntry(BaseModel):
    audit_id: int
    created_at: datetime
    user_id: int | None
    user_name: str | None
    action: str
    entity_type: str
    entity_id: str | None
    entity_name: str | None
    before_data: dict[str, Any] | None
    after_data: dict[str, Any] | None


class AuditFilter(BaseModel):
    user_id: int | None = None
    entity_type: str | None = None
    action: str | None = None
    created_from: AwareDatetime | None = None
    created_before: AwareDatetime | None = None
