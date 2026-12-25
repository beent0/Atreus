"""Issue 58: any website could call the API through the visitor's browser."""
import pytest
from fastapi import WebSocketDisconnect

ELSEWHERE = "http://evil.example"


def write(client, origin=None, host="testserver", **headers):
    """A request a page can send without a preflight."""
    if origin is not None:
        headers["Origin"] = origin
    return client.post("/api/backups/restore", headers={"Host": host, "Content-Type": "text/plain", **headers},
                       content='{"filename": "none.zip"}')


def create(client, make_task, origin=None, host="testserver", **headers):
    if origin is not None:
        headers["Origin"] = origin
    return client.post("/api/tasks", json=make_task(), headers={"Host": host, **headers})


@pytest.mark.parametrize("origin", [ELSEWHERE, "null", "", "http://testserver:9000", "http://testserver.evil.example",
                                    "http://localhost:3000", "file://"])
def test_another_origin_cannot_change_anything(client, vault, make_task, origin):
    assert create(client, make_task, origin).status_code == 403
    assert not (vault / "Inbox.md").exists()


def test_preflight_free_requests_are_refused_too(client, app_dirs):
    assert write(client, ELSEWHERE).status_code == 403
    assert client.post("/api/backups", headers={"Origin": ELSEWHERE}).status_code == 403
    assert not app_dirs.backups.exists()
    assert client.post("/api/templates/import", headers={"Origin": ELSEWHERE},
                       files={"template_name": ("t", b"x")}).status_code == 403
    assert client.delete("/api/projects/Inbox", headers={"Origin": ELSEWHERE}).status_code == 403


@pytest.mark.parametrize("origin, host", [
    ("http://testserver", "testserver"),
    ("http://192.168.1.20:8000", "192.168.1.20:8000"),
    ("http://[::1]:8000", "[::1]:8000"),
    ("http://ZimaBoard.local:8123", "zimaboard.local:8123"),
    # A reverse proxy that ends TLS and keeps Host, with or without the default port.
    ("https://tasks.example.com", "tasks.example.com"),
    ("https://tasks.example.com", "tasks.example.com:443"),
    ("https://tasks.example.com:8443", "tasks.example.com:8443"),
])
def test_the_app_the_server_serves_can_write(client, make_task, monkeypatch, origin, host):
    # Listed so the names are answered; over plain http, so the https ones still test the Host match
    monkeypatch.setenv("ATREUS_ALLOWED_ORIGINS", "http://zimaboard.local,http://tasks.example.com")
    assert create(client, make_task, origin, host).status_code == 200


def test_the_browser_saying_same_origin_is_enough(client, make_task):
    # With `Referrer-Policy: no-referrer`, a same-origin POST carries `Origin: null`.
    assert create(client, make_task, "null", **{"Sec-Fetch-Site": "same-origin"}).status_code == 200


@pytest.mark.parametrize("origin", ["http://localhost", "https://localhost", "capacitor://localhost"])
def test_the_android_app_can_write(client, make_task, origin):
    assert create(client, make_task, origin, "192.168.1.20:8000").status_code == 200


def test_a_listed_origin_can_write(client, make_task, monkeypatch):
    monkeypatch.setenv("ATREUS_ALLOWED_ORIGINS", " https://Tasks.example.com/ ,http://other:5000,*")
    assert create(client, make_task, "https://tasks.example.com").status_code == 200
    assert create(client, make_task, "http://other:5000").status_code == 200
    assert create(client, make_task, ELSEWHERE).status_code == 403


def test_clients_without_an_origin_can_write(client, make_task):
    assert create(client, make_task).status_code == 200


def test_another_origin_can_still_load_what_it_cannot_read(client):
    response = client.get("/api/tasks", headers={"Origin": ELSEWHERE})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def preflight(client, origin):
    return client.options("/api/tasks", headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                                 "Access-Control-Request-Headers": "content-type"})


def test_only_the_android_app_and_listed_origins_get_cors_headers(client, make_task, monkeypatch):
    monkeypatch.setenv("ATREUS_ALLOWED_ORIGINS", "http://other:5000")
    for origin in ("http://localhost", "http://other:5000"):
        assert preflight(client, origin).headers["access-control-allow-origin"] == origin
        assert create(client, make_task, origin).headers["access-control-allow-origin"] == origin
    refused = preflight(client, ELSEWHERE)
    assert refused.status_code == 400
    assert "access-control-allow-origin" not in refused.headers


def connect(client, **headers):
    with client.websocket_connect("/ws", headers=headers):
        pass


@pytest.mark.parametrize("origin", [ELSEWHERE, "null", "http://localhost:3000"])
def test_another_origin_cannot_open_the_socket(client, origin):
    with pytest.raises(WebSocketDisconnect) as refused:
        connect(client, Origin=origin)
    assert refused.value.code == 1008


@pytest.mark.parametrize("headers", [{}, {"Origin": "http://testserver"}, {"Origin": "http://localhost"},
                                     {"Origin": "capacitor://localhost"}])
def test_the_app_and_clients_without_an_origin_can_open_the_socket(client, headers):
    connect(client, **headers)
