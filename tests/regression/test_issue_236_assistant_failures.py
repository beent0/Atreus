"""What the user is told when Ollama gives no usable answer (#236, #237)."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests

from backend.routes import assistant


@pytest.fixture
def ask(client, monkeypatch):
    """Asks through a fake Ollama that gives one answer."""
    answer = {}

    class Ollama(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(answer["status"])
            self.send_header("Content-Length", str(len(answer["body"]) + answer["missing"]))
            self.end_headers()
            self.wfile.write(answer["body"])
            self.wfile.flush()
            time.sleep(answer["stall"])

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Ollama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OLLAMA_URL", f"http://127.0.0.1:{server.server_port}")

    def ask(body, status=200, missing=0, stall=0):
        answer.update(status=status, missing=missing, stall=stall, body=body if isinstance(body, bytes) else json.dumps(body).encode())
        response = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]})
        assert response.status_code == 200
        return response.json()

    yield ask
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("content", ["", " \n"])
def test_an_empty_answer_is_a_failure(ask, content):
    reply = ask({"message": {"content": content}})
    assert "empty answer" in reply["response"] and reply["error"]


def test_an_answer_with_only_actions_is_not(ask):
    reply = ask({"message": {"content": "[ACTION: CREATE_TASK | title: A]"}})
    assert reply["response"] == "" and len(reply["actions"]) == 1 and "error" not in reply


def test_a_missing_model(ask):
    reply = ask({"error": "model 'llama3' not found"}, 404)
    assert "does not have the model" in reply["response"] and "ollama pull llama3" in reply["error"]


@pytest.mark.parametrize("status", [200, 500])
def test_an_error_from_ollama_is_passed_on(ask, status):
    reply = ask({"error": "model requires more system memory"}, status)
    assert reply["response"] == "Ollama could not answer."
    assert "more system memory" in reply["error"] and "ollama serve" not in reply["error"]


@pytest.mark.parametrize("status, body", [
    (404, b"404 page not found"), (404, {"detail": "Not Found"}), (502, b"<html>Bad Gateway</html>"), (200, b"{cut"),
    (200, b""), (200, []), (200, {}), (200, {"message": None}), (200, {"message": {"content": None}}),
])
def test_another_program_at_the_address(ask, status, body):
    reply = ask(body, status)
    assert reply["response"] == "The server at the Ollama address did not answer as Ollama does."
    assert "ollama pull" not in reply["error"] and "NoneType" not in reply["error"]


def test_a_slow_model_is_not_called_unreachable(ask, monkeypatch):
    def slow(*args, **kwargs):
        raise requests.exceptions.ReadTimeout()
    monkeypatch.setattr(assistant.requests, "post", slow)
    reply = ask({})
    assert reply["response"] == "Ollama did not answer within 40 seconds."
    assert "ollama serve" not in reply["error"]


def test_an_address_that_cannot_be_reached(ask, monkeypatch):
    def unreachable(*args, **kwargs):
        raise requests.exceptions.ConnectTimeout()
    monkeypatch.setattr(assistant.requests, "post", unreachable)
    reply = ask({})
    assert "Could not communicate" in reply["response"] and "ollama serve" in reply["error"]


def test_a_connection_that_drops_partway(ask):
    reply = ask(b"{", missing=100)
    assert reply["response"] == "The connection to Ollama closed before the answer was complete."
    assert "ollama serve" not in reply["error"]


def test_an_answer_that_stalls_partway_is_slow(ask, monkeypatch):
    post = requests.post
    monkeypatch.setattr(assistant.requests, "post", lambda *a, **kw: post(*a, **{**kw, "timeout": 0.3}))
    assert ask(b"{", missing=100, stall=1)["response"] == "Ollama did not answer within 40 seconds."


@pytest.mark.parametrize("body", [b'{"message": {"content": "hi \\ud800"}}', b'{"error": "bad \\ud800"}'])
def test_half_a_character_does_not_break_the_reply(ask, body):
    reply = ask(body)
    assert "hi ?" in reply["response"] or "bad ?" in reply["error"]
