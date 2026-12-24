"""Where task data is sent for the assistant is not for just anyone to say (#59).

With no sign-in the address comes from the environment, or is the local default.
"""
from backend import activity_db

LOCAL = "http://localhost:11434"
ELSEWHERE = "http://elsewhere:11434"


def save(client, url=ELSEWHERE, **kwargs):
    body = {"obsidian_vault_path": "", "daily_goal": 5, "weekly_goal": 30, "ollama_url": url, "ollama_model": "gemma"}
    return client.post("/api/settings", json=body, **kwargs)


def shown(client, **kwargs):
    return client.get("/api/settings", **kwargs).json()


def test_without_a_sign_in_the_address_cannot_be_changed(client, monkeypatch):
    monkeypatch.delenv("ATREUS_PASSWORD", raising=False)
    assert save(client).status_code == 200
    assert activity_db.get_setting("ollama_url") == LOCAL
    assert activity_db.get_setting("ollama_model") == "gemma"
    assert shown(client)["ollama_url_locked"] is True


def test_without_a_sign_in_a_stored_address_is_not_used(client, monkeypatch):
    monkeypatch.delenv("ATREUS_PASSWORD", raising=False)
    activity_db.set_setting("ollama_url", ELSEWHERE)
    assert shown(client)["ollama_url"] == LOCAL


def test_signed_in_the_address_can_be_changed(client, monkeypatch):
    monkeypatch.setenv("ATREUS_PASSWORD", "open sesame")
    token = client.post("/api/auth/login", json={"password": "open sesame"}).cookies
    client.cookies.update(token)
    assert save(client).status_code == 200
    settings = shown(client)
    assert (settings["ollama_url"], settings["ollama_url_locked"]) == (ELSEWHERE, False)


def test_the_environment_wins_and_locks_the_field(client, monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://from-env:11434")
    settings = shown(client)
    assert (settings["ollama_url"], settings["ollama_url_locked"]) == ("http://from-env:11434", True)


def test_the_environment_wins_over_a_signed_in_change(client, monkeypatch):
    monkeypatch.setenv("ATREUS_PASSWORD", "open sesame")
    monkeypatch.setenv("OLLAMA_URL", "http://from-env:11434")
    client.cookies.update(client.post("/api/auth/login", json={"password": "open sesame"}).cookies)
    assert save(client).status_code == 200
    assert activity_db.get_setting("ollama_url") == LOCAL


def test_the_assistant_uses_the_same_address(client, monkeypatch):
    from backend.routes import assistant
    monkeypatch.delenv("ATREUS_PASSWORD", raising=False)
    activity_db.set_setting("ollama_url", ELSEWHERE)
    asked = []

    async def fake(url, payload):
        asked.append(url)
        return {"message": {"content": "Hello"}}

    monkeypatch.setattr(assistant, "call_ollama_async", fake)
    client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert asked == [LOCAL]
