from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.schemas.common import Email, Text120, Update

NewPassword = Annotated[str, StringConstraints(min_length=12, max_length=128)]
UserSort = Literal["name", "-name", "email", "-email", "created_at", "-created_at"]


class UserCreate(BaseModel):
    name: Text120
    email: Email
    role_id: int
    password: NewPassword


class UserUpdate(Update):
    name: Text120 = None
    email: Email = None
    role_id: int = None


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
