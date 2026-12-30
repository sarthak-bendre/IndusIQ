from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints, model_validator

from app.schemas.common import Email, Text120

NewPassword = Annotated[str, StringConstraints(min_length=12, max_length=128)]
UserSort = Literal["name", "-name", "email", "-email", "created_at", "-created_at"]


class UserCreate(BaseModel):
    name: Text120
    email: Email
    role_id: int
    password: NewPassword


class UserUpdate(BaseModel):
    """Send only what changes."""

    name: Text120 = None
    email: Email = None
    role_id: int = None

    @model_validator(mode="after")
    def something_changes(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        return self


class PasswordReset(BaseModel):
    password: NewPassword


class UserOut(BaseModel):
    user_id: int
    name: str
    email: str
    role_id: int
    role_name: str
    is_active: bool
    created_at: datetime
