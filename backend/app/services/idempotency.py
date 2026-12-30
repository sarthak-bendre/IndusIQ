"""Makes a repeated request harmless: a double click, or a retry after the connection dropped."""

from collections.abc import Callable
from hashlib import sha256

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import IdempotencyKey


def run_once[Result: BaseModel](
    session: Session,
    user_id: int,
    request_key: str,
    request: BaseModel,
    result_type: type[Result],
    work: Callable[[], Result],
    about: str = "",
) -> Result:
    """Do the work and commit. If this user already sent this key, return the first result instead.

    The key is saved in the same transaction as the work. So a request that fails leaves no key
    behind and may be sent again, and a repeat that arrives early waits here for the first one.
    about names the document, if the request itself does not.
    """
    content = f"{type(request).__name__} {about} {request.model_dump_json()}"
    request_hash = sha256(content.encode()).hexdigest()
    entry = IdempotencyKey(user_id=user_id, request_key=request_key, request_hash=request_hash)
    session.add(entry)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        first = session.get(IdempotencyKey, (user_id, request_key))
        if first is None:
            raise
        if first.request_hash != request_hash:
            raise AppError(
                "key_reused",
                "This form was already saved once with different values. Close it and check what was saved.",
            ) from None
        return result_type.model_validate(first.response)

    result = work()
    entry.response = result.model_dump(mode="json")
    session.commit()
    return result
