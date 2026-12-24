"""Another site could show the app in a hidden frame and have the visitor click in it, which
the origin check lets through: the click comes from the app's own page."""
import pytest


def framers(response):
    policy = response.headers.get("content-security-policy", "")
    assert policy.startswith("frame-ancestors "), policy
    return policy.split()[1:]


@pytest.mark.parametrize("path", ["/", "/index.html", "/api/tasks", "/api/auth/google/callback"])
def test_only_the_app_itself_may_frame_it(client, monkeypatch, path):
    monkeypatch.delenv("ATREUS_ALLOWED_ORIGINS", raising=False)
    assert framers(client.get(path, follow_redirects=False)) == ["'self'"]


def test_a_refusal_to_sign_in_says_so_too(client, monkeypatch):
    monkeypatch.setenv("ATREUS_PASSWORD", "secret")
    refused = client.get("/api/tasks")
    assert refused.status_code == 401 and framers(refused) == ["'self'"]


def test_a_listed_origin_may_frame_it_but_no_wildcard(client, monkeypatch):
    monkeypatch.setenv("ATREUS_ALLOWED_ORIGINS", " https://Home.example.com/ ,*,https://*.example.com,http://é.example")
    assert framers(client.get("/")) == ["'self'", "https://home.example.com"]
