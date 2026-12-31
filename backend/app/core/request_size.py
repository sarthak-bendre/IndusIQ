"""Refuses requests that are larger than any form of IndusIQ needs."""

from starlette.datastructures import Headers
from starlette.exceptions import HTTPException


class RequestSizeMiddleware:
    """The framework reads the whole request before it asks who is calling.

    Without a limit, anyone could fill the server's memory without signing in.
    """

    def __init__(self, app, limit: int):
        self.app = app
        self.limit = limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        announced = Headers(scope=scope).get("content-length", "")
        received = 0

        async def receive_within_limit():
            nonlocal received
            if announced.isdigit() and int(announced) > self.limit:
                raise HTTPException(413, "The request is too large.")
            message = await receive()
            # A request may also arrive in pieces, without saying how much is to come.
            received += len(message.get("body", b""))
            if received > self.limit:
                raise HTTPException(413, "The request is too large.")
            return message

        await self.app(scope, receive_within_limit, send)
