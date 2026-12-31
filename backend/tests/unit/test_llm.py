"""The connection to the language model, against a small server on this computer."""

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from app.integrations.llm import MOST_AT_ONCE, Llm, LlmError


@pytest.fixture
def service():
    """Replies with service.status and service.body, and keeps what it was asked."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.answer({"data": [{"id": "llama3.2:3b"}]})

        def do_POST(self):
            server.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            server.keys.append(self.headers["Authorization"])
            time.sleep(server.seconds)
            self.answer(server.body)

        def answer(self, body):
            self.send_response(server.status)
            self.end_headers()
            self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.status, server.seconds, server.requests, server.keys = 200, 0, [], []
    server.body = {"choices": [{"message": {"content": " Namaskar \n"}}]}
    server.url = f"http://127.0.0.1:{server.server_port}/v1"
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


def test_a_reply(service, make_settings):
    llm = Llm(make_settings(llm_url=service.url))
    assert llm.reply("Be brief", "Hello") == "Namaskar"
    (request,) = service.requests
    assert request["model"] == "llama3.2:3b"
    assert request["messages"] == [
        {"role": "system", "content": "Be brief"},
        {"role": "user", "content": "Hello"},
    ]
    assert request["temperature"] == 0 and "response_format" not in request
    assert service.keys == [None]


def test_a_schema_and_a_key_are_sent_along(service, make_settings):
    llm = Llm(make_settings(llm_url=service.url, llm_api_key="test-key"))
    llm.reply("Sort", "Hello", {"type": "object"})
    assert service.requests[0]["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert service.keys == ["Bearer test-key"]


@pytest.mark.parametrize(
    "body", [b"<html>", {}, {"choices": []}, {"choices": [{"message": {"content": None}}]}]
)
def test_an_unreadable_reply_is_no_answer(service, make_settings, body):
    service.body = body
    with pytest.raises(LlmError):
        Llm(make_settings(llm_url=service.url)).reply("Sort", "Hello")


def test_an_error_or_a_slow_service_is_no_answer(service, make_settings, caplog):
    service.status = 500
    with pytest.raises(LlmError):
        Llm(make_settings(llm_url=service.url)).reply("Sort", "What does Amol Shinde earn?")
    service.status, service.seconds = 200, 1
    with pytest.raises(LlmError):
        Llm(make_settings(llm_url=service.url, llm_timeout_seconds=0.2)).reply("Sort", "Amol Shinde")
    assert len(caplog.records) >= 2 and "Amol" not in caplog.text


def test_is_it_ready(service, make_settings):
    assert Llm(make_settings(llm_url=service.url)).is_ready()
    assert not Llm(make_settings(llm_url=service.url, llm_model="not-installed")).is_ready()
    off = Llm(make_settings(llm_url="http://127.0.0.1:1/v1"))
    assert not off.is_ready()
    with pytest.raises(LlmError):
        off.reply("Sort", "Hello")


def test_too_many_questions_at_once_are_refused(service, make_settings):
    llm = Llm(make_settings(llm_url=service.url))
    for _ in range(MOST_AT_ONCE):
        llm._places.acquire()
    with pytest.raises(LlmError):
        llm.reply("Sort", "Hello")
    llm._places.release()
    assert llm.reply("Sort", "Hello") == "Namaskar"
    # A failed question gives its place back.
    service.status = 500
    with pytest.raises(LlmError):
        llm.reply("Sort", "Hello")
    service.status = 200
    assert llm.reply("Sort", "Hello") == "Namaskar"
