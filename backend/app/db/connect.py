"""Log in to Oracle with a time limit.

oracledb limits how long the network connection may take, but not the login after it.
If Oracle accepts the connection and then freezes, oracledb.connect() waits forever.
"""

from concurrent.futures import Future
from threading import BoundedSemaphore, Thread

import oracledb


class OracleConnector:
    """Call it to get a new connection. Raises OperationalError once the time limit passes."""

    def __init__(self, timeout_seconds: float, max_attempts: int, **parameters):
        self._timeout = timeout_seconds
        self._parameters = {**parameters, "tcp_connect_timeout": timeout_seconds}
        # An abandoned login keeps its thread until Oracle replies, so limit how many can exist.
        self._attempts = BoundedSemaphore(max_attempts)

    def __call__(self) -> oracledb.Connection:
        if not self._attempts.acquire(timeout=self._timeout):
            raise self._timed_out()
        outcome = Future()
        Thread(target=self._log_in, args=(outcome,), daemon=True).start()
        try:
            return outcome.result(timeout=self._timeout)
        except TimeoutError:
            if outcome.cancel():
                raise self._timed_out() from None
            # The login finished at the last moment.
            return outcome.result()

    def _log_in(self, outcome: Future) -> None:
        connection = failure = None
        try:
            connection = oracledb.connect(**self._parameters)
        except Exception as error:
            failure = error
        finally:
            self._attempts.release()

        still_wanted = outcome.set_running_or_notify_cancel()
        if failure:
            if still_wanted:
                outcome.set_exception(failure)
        elif still_wanted:
            outcome.set_result(connection)
        else:
            connection.close()

    def _timed_out(self) -> oracledb.OperationalError:
        return oracledb.OperationalError(f"Oracle did not complete the login within {self._timeout} seconds")
