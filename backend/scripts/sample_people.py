"""The people of the made-up company. Every movement and approval names one."""

from secrets import token_urlsafe

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Role, User
from app.repositories.users import get_with_permissions
from app.schemas.auth import CurrentUser
from app.schemas.users import UserCreate
from app.services.auth import describe
from app.services.users import create_user

STOREKEEPER = "Store/Warehouse Executive"
PLANNER = "Production Planner"
OFFICER = "Procurement Officer"
PEOPLE = {
    STOREKEEPER: "Ganesh Jadhav",
    PLANNER: "Sneha Patil",
    OFFICER: "Amol Shinde",
    "Procurement Manager": "Madhuri Kulkarni",
    "Finance Manager": "Shantanu Deshmukh",
    "Management Viewer": "Rohini Gaikwad",
}


def sample_user(session: Session, role_name: str) -> CurrentUser:
    """Adds the person the first time.

    Nobody knows the passwords of these accounts. An administrator can set one to sign in as them.
    """
    name = PEOPLE[role_name]
    email = f"{name.lower().replace(' ', '.')}@example.com"
    user_id = session.scalar(select(User.user_id).where(User.email == email))
    if user_id is None:
        role_id = session.scalar(select(Role.role_id).where(Role.role_name == role_name))
        data = UserCreate(name=f"{name} (demo)", email=email, role_id=role_id, password=token_urlsafe(32))
        user_id = create_user(session, None, data).user_id
    return describe(get_with_permissions(session, user_id))
