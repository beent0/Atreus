"""The server answered to any host name, so a request's Origin matching its Host said nothing."""
import pytest
from fastapi import WebSocketDisconnect

UNKNOWN = "tasks.example.com:8000"


@pytest.fixture(autouse=True)
def nothing_listed(monkeypatch):
    for name in ("ATREUS_ALLOWED_ORIGINS", "ATREUS_PUBLIC_URL", "ATREUS_PASSWORD"):
        monkeypatch.delenv(name, raising=False)


def get(client, host, path="/api/tasks"):
    return client.get(path, headers={"Host": host}, follow_redirects=False)


@pytest.mark.parametrize("path", ["/", "/index.html", "/sw.js", "/api/tasks", "/api/settings", "/api/auth/status",
                                  "/docs", "/openapi.json", "/calendar/none.ics"])
def test_no_route_answers_to_an_unknown_name(client, path):
    assert get(client, UNKNOWN, path).status_code == 403


@pytest.mark.parametrize("host", [UNKNOWN, "nas", "zimaboard.local:8000", "localhost.example.com", "ts.net",
                                  "box.ts.net.example.com", "192.168.1.20.example.com", "[::1", ""])
def test_unknown_names(client, host):
    assert get(client, host).status_code == 403


@pytest.mark.parametrize("host", ["192.168.1.20:8000", "100.74.212.17", "[::1]:8000", "[fe80::1]", "localhost",
                                  "LocalHost:8000", "box.tail1234.ts.net", "Box.Tail1234.TS.net.:443"])
def test_addresses_localhost_and_tailscale_need_no_setting(client, host):
    assert get(client, host).status_code == 200


def test_a_change_from_a_page_of_that_name_is_refused(client, vault, make_task):
    response = client.post("/api/tasks", json=make_task(), headers={
        "Host": UNKNOWN, "Origin": f"http://{UNKNOWN}", "Sec-Fetch-Site": "same-origin"})
    assert response.status_code == 403
    assert not (vault / "Inbox.md").exists()


def test_the_socket_is_refused_too(client):
    with pytest.raises(WebSocketDisconnect) as refused:
        with client.websocket_connect("/ws", headers={"Host": UNKNOWN, "Origin": f"http://{UNKNOWN}"}):
            pass
    assert refused.value.code == 1008


def test_the_refusal_says_what_to_set(client):
    text = get(client, UNKNOWN, "/").text
    assert "ATREUS_ALLOWED_ORIGINS=http://tasks.example.com:8000" in text


@pytest.mark.parametrize("name, value", [
    ("ATREUS_ALLOWED_ORIGINS", "http://other:5000, https://Tasks.Example.com/"),
    ("ATREUS_PUBLIC_URL", "https://tasks.example.com"),
])
def test_a_listed_name_is_answered_on_any_port(client, monkeypatch, name, value):
    monkeypatch.setenv(name, value)  # a public URL asks for a sign-in, so read the app's page
    assert get(client, UNKNOWN, "/").status_code == 200
    assert get(client, "tasks.example.com", "/").status_code == 200
    assert get(client, "other.example.com", "/").status_code == 403


def test_a_broken_entry_lists_nothing_and_breaks_nothing(client, monkeypatch):
    monkeypatch.setenv("ATREUS_ALLOWED_ORIGINS", "*,http://[bad,tasks")
    assert get(client, UNKNOWN).status_code == 403
    assert get(client, "192.168.1.20").status_code == 200
