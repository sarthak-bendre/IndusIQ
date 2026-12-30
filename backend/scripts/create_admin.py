"""Create an Administrator. Needed once, because only an Administrator can add users on screen.

It is also the way back in if nobody can sign in as Administrator any more.
"""

import sys
from getpass import getpass
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # Makes "app" importable.

from app.core.config import Settings
from app.core.errors import AppError, first_line
from app.db.session import create_db_engine
from app.repositories import roles
from app.schemas.users import UserCreate, UserOut
from app.services.users import create_user

ROLE = "Administrator"


def create_admin(session: Session, name: str, email: str, password: str) -> UserOut:
    role = roles.get_by_name(session, ROLE)
    if role is None:
        raise AppError("no_roles", "There are no roles yet. Run the migrations first.")
    data = UserCreate(name=name, email=email, role_id=role.role_id, password=password)
    return create_user(session, actor_id=None, data=data)


def main() -> int:
    name = input("Name: ")
    email = input("Email: ")
    password = getpass("Password (at least 12 characters, not shown as you type): ")
    if password != getpass("Password again: "):
        print("The passwords are different. Nothing was created.", file=sys.stderr)
        return 1
    try:
        with Session(create_db_engine(Settings())) as session:
            user = create_admin(session, name, email, password)
    except ValidationError as error:
        for problem in error.errors():
            print(f"{problem['loc'][0]}: {problem['msg']}", file=sys.stderr)
        return 1
    except AppError as error:
        print(error.message, file=sys.stderr)
        return 1
    except SQLAlchemyError as error:
        print(f"Database error: {first_line(error)}", file=sys.stderr)
        return 1
    print(f"Created {user.email} as {user.role_name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
