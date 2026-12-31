from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.access import require_permission
from app.core.permissions import PermissionCode
from app.db.session import SessionDep
from app.integrations.llm import Llm
from app.schemas.assistant import Answer, AssistantInfo, Question
from app.schemas.auth import CurrentUser
from app.services import assistant

router = APIRouter(prefix="/assistant", tags=["Assistant"])

Asker = Annotated[CurrentUser, Depends(require_permission(PermissionCode.ASSISTANT_ASK))]


def get_llm(request: Request) -> Llm:
    return request.app.state.llm


LlmDep = Annotated[Llm, Depends(get_llm)]


@router.get("")
def get_info(user: Asker, llm: LlmDep) -> AssistantInfo:
    """Whether the language model is running, and what this role can ask."""
    return assistant.get_info(llm, user)


@router.post("/ask")
def ask(user: Asker, session: SessionDep, llm: LlmDep, data: Question) -> Answer:
    """Answer from the data this role may see. It reads, and never changes anything.

    A question that is refused, not supported or without data is an answer too: see status.
    """
    return assistant.ask(session, llm, user, data.question)
