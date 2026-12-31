"""The language model behind the assistant. Only this file knows where it runs and how to talk to it.

It speaks the chat completions format, which Ollama and most paid services understand. The rest of the
app sees two things: a text goes in, a text comes out.
"""

import logging
from threading import BoundedSemaphore

import httpx2 as httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

# Each question keeps a worker of the API waiting, and the pages need workers too.
MOST_AT_ONCE = 4
LONGEST_REPLY = 400  # In tokens, which are a little shorter than words.


class LlmError(Exception):
    """There is no answer: the service is off, too slow, too busy, or replied something unreadable."""


class Llm:
    def __init__(self, settings: Settings):
        self.model = settings.llm_model
        key = settings.llm_api_key.get_secret_value()
        self._http = httpx.Client(
            base_url=settings.llm_url,
            headers={"Authorization": f"Bearer {key}"} if key else {},
            timeout=httpx.Timeout(settings.llm_timeout_seconds, connect=3),
        )
        self._places = BoundedSemaphore(MOST_AT_ONCE)

    def is_ready(self) -> bool:
        """The service is on, and it has the model."""
        try:
            response = self._http.get("models", timeout=3).raise_for_status()
            return any(model["id"] == self.model for model in response.json()["data"])
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError) as error:
            logger.warning("The language model is not ready: %s", type(error).__name__)
            return False

    def reply(self, instructions: str, text: str, schema: dict | None = None) -> str:
        """With a JSON schema, the reply is JSON that follows it. Whoever asks must still check it."""
        request = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": text},
            ],
            "temperature": 0,  # The same question gets the same answer.
            "max_tokens": LONGEST_REPLY,
        }
        if schema:
            wanted = {"name": "reply", "strict": True, "schema": schema}
            request["response_format"] = {"type": "json_schema", "json_schema": wanted}
        if not self._places.acquire(blocking=False):
            raise LlmError("Too many questions at the same time")
        try:
            response = self._http.post("chat/completions", json=request).raise_for_status()
            return response.json()["choices"][0]["message"]["content"].strip()
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, LookupError, TypeError, AttributeError) as error:
            # Never the text: a question may contain something private.
            logger.warning("The language model gave no answer: %s", type(error).__name__)
            raise LlmError(type(error).__name__) from error
        finally:
            self._places.release()

    def close(self) -> None:
        self._http.close()
