"""Limits failed logins by network address.

The limit for one email stops many guesses at one account. This one stops one guess at every account.
"""

from collections import deque
from contextlib import contextmanager
from threading import Lock
from time import monotonic

from app.core.errors import AppError

WRONG_CREDENTIALS = "wrong_credentials"


def too_many_attempts(seconds: float) -> AppError:
    seconds = max(1, round(seconds))
    return AppError(
        "too_many_attempts",
        f"Too many failed attempts. Try again in {-(-seconds // 60)} min.",
        status_code=429,
        headers={"Retry-After": str(seconds)},
    )


class FailedLogins:
    """Kept in memory, so the count starts again when the API does."""

    def __init__(self, limit: int, minutes: int):
        self.limit = limit
        self.seconds = minutes * 60
        self._times: dict[str, deque[float]] = {}
        self._lock = Lock()

    @contextmanager
    def attempt(self, address: str):
        """Wrap each login in this. It counts from the start, so many at once cannot pass the limit."""
        now = monotonic()
        with self._lock:
            self._forget_before(now - self.seconds)
            times = self._times.setdefault(address, deque())
            if len(times) >= self.limit:
                raise too_many_attempts(times[0] + self.seconds - now)
            times.append(now)
        has_failed = False
        try:
            yield
        except AppError as error:
            has_failed = error.code == WRONG_CREDENTIALS
            raise
        finally:
            if not has_failed:
                with self._lock:
                    times.remove(now)

    def _forget_before(self, start: float) -> None:
        for address, times in list(self._times.items()):
            while times and times[0] <= start:
                times.popleft()
            if not times:
                del self._times[address]
