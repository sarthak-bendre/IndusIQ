from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.schemas.common import Email


class LoginRequest(BaseModel):
    email: Email
    # Only a length limit: password rules belong where a password is set, not where it is checked.
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class CurrentUser(BaseModel):
    user_id: int
    name: str
    email: str
    role_name: str
    permissions: list[str]

    def can(self, *any_of: str) -> bool:
        return any(code in self.permissions for code in any_of)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: CurrentUser
