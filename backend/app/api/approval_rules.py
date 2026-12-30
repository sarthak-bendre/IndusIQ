from fastapi import APIRouter

from app.api.users import Administrator
from app.db.session import SessionDep
from app.schemas.requisitions import ApprovalRulesUpdate, ApprovalStepOut
from app.services import approval_rules

router = APIRouter(prefix="/approval-rules", tags=["Requisitions"])


@router.get("")
def list_rules(_user: Administrator, session: SessionDep) -> list[ApprovalStepOut]:
    return approval_rules.list_rules(session)


@router.put("")
def set_rules(user: Administrator, session: SessionDep, data: ApprovalRulesUpdate) -> list[ApprovalStepOut]:
    """Replace every step. What is already submitted keeps the steps it was submitted with."""
    return approval_rules.set_rules(session, user.user_id, data.steps)
