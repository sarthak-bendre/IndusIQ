"""Stands in for the language model, so that the tests need none and always get the same reply."""

import json

from app.integrations.llm import LlmError


class FakeLlm:
    model = "fake"

    def __init__(self, topic="other", material="", supplier="", sentences=(1,)):
        self.sorted = {"topic": topic, "material": material, "supplier": supplier}
        self.chosen = {"sentences": list(sentences)}
        self.is_off = self.stops_after_sorting = False
        self.seen = []  # Everything that was sent to it.
        self.on_reply = lambda: None

    def is_ready(self):
        return not self.is_off

    def reply(self, instructions, text, schema=None):
        sorts = "topic" in schema["properties"]
        if self.is_off or (self.stops_after_sorting and not sorts):
            raise LlmError("Off")
        self.seen.append(f"{instructions}\n{text}")
        self.on_reply()
        reply = self.sorted if sorts else self.chosen
        return reply if isinstance(reply, str) else json.dumps(reply)
