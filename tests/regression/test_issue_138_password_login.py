"""With ATREUS_PASSWORD set, the API and the sync socket need a session (#138, #57)."""
import pytest
from starlette.websockets import WebSocketDisconnect

from backend import activity_db, auth

SECRET = "correct horse"


@pytest.fixture
def locked(client, monkeypatch):
    monkeypatch.setenv("ATREUS_PASSWORD", SECRET)
    auth.failures.clear()
    return client


def sign_in(client, password=SECRET):
    return client.post("/api/auth/login", json={"password": password})


def test_without_a_password_nothing_changes(client, monkeypatch):
    monkeypatch.delenv("ATREUS_PASSWORD", raising=False)
    assert client.get("/api/tasks").status_code == 200
    assert client.get("/api/auth/status").json() == {"required": False, "signed_in": True}


@pytest.mark.parametrize("method, path", [
    ("get", "/api/tasks"), ("get", "/api/settings"), ("post", "/api/backups"), ("delete", "/api/filters?name=x"),
    ("get", "/openapi.json"), ("get", "/docs"),
])
def test_every_route_is_closed(locked, method, path):
    assert getattr(locked, method)(path).status_code == 401
    assert locked.get("/api/auth/status").json() == {"required": True, "signed_in": False}


def test_the_page_itself_still_loads(locked):
    assert locked.get("/").status_code == 200


def test_the_password_opens_it_by_cookie_or_bearer(locked):
    response = sign_in(locked)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert locked.get("/api/tasks").status_code == 200
    token = response.json()["token"]
    locked.cookies.clear()
    assert locked.get("/api/tasks").status_code == 401
    assert locked.get("/api/tasks", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_signing_out_ends_the_session(locked):
    token = sign_in(locked).json()["token"]
    locked.post("/api/auth/logout")
    locked.cookies.clear()
    assert locked.get("/api/tasks", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_a_new_password_ends_old_sessions(locked, monkeypatch):
    sign_in(locked)
    monkeypatch.setenv("ATREUS_PASSWORD", "another")
    assert locked.get("/api/tasks").status_code == 401


def test_the_token_is_not_stored(locked):
    token = sign_in(locked).json()["token"]
    with activity_db.get_db() as db:
        assert token not in str([tuple(row) for row in db.execute("SELECT * FROM sessions")])


def test_guessing_is_slowed(locked):
    for _ in range(5):
        assert sign_in(locked, "wrong").status_code == 401
    assert sign_in(locked).status_code == 429


def test_the_socket_needs_a_session(locked):
    with pytest.raises(WebSocketDisconnect):
        with locked.websocket_connect("/ws"):
            pass
    token = sign_in(locked).json()["token"]
    locked.cookies.clear()
    with locked.websocket_connect("/ws", subprotocols=["atreus", token]) as socket:
        assert socket.accepted_subprotocol == "atreus"


def test_the_app_can_read_a_refusal_and_preflight(locked):
    headers = {"Origin": "http://localhost"}
    refused = locked.get("/api/tasks", headers=headers)
    assert refused.status_code == 401 and refused.headers["access-control-allow-origin"] == "http://localhost"
    preflight = locked.options("/api/tasks", headers={**headers, "Access-Control-Request-Method": "GET",
                                                     "Access-Control-Request-Headers": "authorization"})
    assert preflight.status_code == 200


def test_a_root_path_does_not_open_a_way_round(locked):
    from fastapi.testclient import TestClient
    from backend import main
    proxied = TestClient(main.app, root_path="/atreus")
    assert proxied.get("/atreus/api/tasks").status_code == 401


@pytest.mark.parametrize("other", ['x={"a":1}', "a(b)=1"])
def test_another_apps_cookie_on_the_same_host_does_not_matter(locked, other):
    token = sign_in(locked).json()["token"]
    locked.cookies.clear()
    cookie = f"{other}; atreus_session={token}"
    assert locked.get("/api/tasks", headers={"Cookie": cookie}).status_code == 200


def test_a_backup_cannot_be_used_to_guess_the_password(locked):
    import hashlib
    sign_in(locked)
    sign_in(locked)
    with activity_db.get_db() as db:
        marks = [row["mark"] for row in db.execute("SELECT mark FROM sessions")]
    assert len(set(marks)) == 2 and hashlib.sha256(SECRET.encode()).hexdigest() not in marks


def test_an_unencodable_password_is_just_wrong(locked):
    response = locked.post("/api/auth/login", content='{"password": "\\ud800"}',
                           headers={"Content-Type": "application/json"})
    assert response.status_code in (401, 422)
