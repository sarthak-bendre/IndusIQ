from collections.abc import Collection

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models import ApprovalRule


def list_all(session: Session) -> list[ApprovalRule]:
    return list(
        session.scalars(
            select(ApprovalRule).order_by(ApprovalRule.step_number).options(joinedload(ApprovalRule.role))
        )
    )


def replace_all(session: Session, rules: Collection[ApprovalRule]) -> None:
    session.execute(delete(ApprovalRule))
    session.add_all(rules)
    session.flush()
