"""Sign in with Google, for the addresses the host allows (#138). Google is faked."""
import base64
import hashlib
import json
import re
import time
from urllib.parse import parse_qs, urlsplit

import pytest

from backend import auth, google_auth

PUBLIC = "https://atreus.example.ts.net"


@pytest.fixture
def google(client, monkeypatch):
    for name, value in {"ATREUS_GOOGLE_CLIENT_ID": "id-1", "ATREUS_GOOGLE_CLIENT_SECRET": "shh",
                        "ATREUS_ALLOWED_EMAILS": " Me@Example.com, two@example.com",
                        "ATREUS_PUBLIC_URL": PUBLIC + "/"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("ATREUS_PASSWORD", raising=False)
    client.base_url = PUBLIC
    client.claims = {}
    client.asked = []

    def exchange(url, data, timeout):
        client.asked.append(data)
        claims = {"iss": "https://accounts.google.com", "aud": "id-1", "exp": time.time() + 60,
                  "email": "me@example.com", "email_verified": True, "nonce": client.nonce, **client.claims}
        body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")

        class Answer:
            ok = True

            def json(self):
                return {"id_token": f"head.{body}.signature"}
        return Answer()

    monkeypatch.setattr(google_auth.requests, "post", exchange)
    return client


def start(client):
    response = client.get("/api/auth/google/start", follow_redirects=False)
    sent = {key: values[0] for key, values in parse_qs(urlsplit(response.headers["location"]).query).items()}
    client.nonce = sent["nonce"]
    return sent


def come_back(client, state, **params):
    return client.get("/api/auth/google/callback", params={"code": "abc", "state": state, **params},
                      follow_redirects=False)


def test_status_offers_google_and_not_a_password(google):
    assert google.get("/api/auth/status").json() == {
        "required": True, "signed_in": False, "password": False, "google": True}
    assert google.get("/api/tasks").status_code == 401


@pytest.mark.parametrize("password", ["", "x"])
def test_no_password_is_right_where_none_is_set(google, password):
    assert google.post("/api/auth/login", json={"password": password}).status_code == 400
    assert auth.check_password(password, "a") == "wrong"


def test_google_is_asked_with_state_nonce_and_pkce(google):
    sent = start(google)
    assert sent["client_id"] == "id-1" and sent["scope"] == "openid email"
    assert sent["redirect_uri"] == f"{PUBLIC}/api/auth/google/callback"
    assert sent["code_challenge_method"] == "S256" and sent["state"] and sent["nonce"]


def test_an_allowed_address_is_signed_in(google):
    response = come_back(google, start(google)["state"])
    assert response.headers["location"] == "/"
    assert "secure" in response.headers["set-cookie"].lower()
    assert google.get("/api/tasks").status_code == 200
    assert google.asked[0]["code_verifier"] and google.asked[0]["client_secret"] == "shh"


def test_an_address_taken_off_the_list_is_signed_out(google, monkeypatch):
    come_back(google, start(google)["state"])
    monkeypatch.setenv("ATREUS_ALLOWED_EMAILS", "two@example.com")
    assert google.get("/api/tasks").status_code == 401


def test_signing_out_ends_a_google_session(google):
    come_back(google, start(google)["state"])
    cookie = google.cookies.get("atreus_session")
    google.post("/api/auth/logout")
    assert google.get("/api/tasks", headers={"Cookie": f"atreus_session={cookie}"}).status_code == 401


@pytest.mark.parametrize("claims, why", [
    ({"email": "other@example.com"}, "not-allowed"), ({"email_verified": False}, "not-allowed"),
    ({"aud": "someone-else"}, "failed"), ({"iss": "https://evil.example"}, "failed"),
    ({"exp": 1}, "failed"), ({"nonce": "old"}, "failed"),
])
def test_anything_wrong_with_the_answer_is_refused(google, claims, why):
    sent = start(google)
    google.claims = claims
    assert come_back(google, sent["state"]).headers["location"] == f"/?signin={why}"
    assert google.get("/api/tasks").status_code == 401


def test_an_answer_for_another_browser_or_a_second_time_is_refused(google):
    state = start(google)["state"]
    cookies = dict(google.cookies)
    google.cookies.clear()
    assert come_back(google, state).headers["location"] == "/?signin=failed"
    google.cookies.update(cookies)
    response = come_back(google, state)
    assert response.headers["location"] == "/"
    cleared = [c for c in response.headers.get_list("set-cookie") if c.startswith('atreus_google=""')]
    assert cleared and "max-age=0" in cleared[0].lower()  # and Google takes a code only once


def test_the_cookie_cannot_be_made_up(google):
    state = start(google)["state"]
    google.cookies.set("atreus_google", f"{state}.verifier.{google.nonce}.9999999999.forged")
    assert come_back(google, state).headers["location"] == "/?signin=failed"


def test_others_starting_sign_ins_do_not_end_yours(google):
    state = start(google)["state"]
    cookies, nonce = dict(google.cookies), google.nonce
    for _ in range(150):
        start(google)
    google.cookies.clear()
    google.cookies.update(cookies)
    google.nonce = nonce
    assert come_back(google, state).headers["location"] == "/"


def test_a_visit_by_another_address_moves_to_the_public_one_once(google):
    google.base_url = "http://100.74.212.17:8010"
    first = google.get("/api/auth/google/start", follow_redirects=False)
    assert first.headers["location"] == f"{PUBLIC}/api/auth/google/start?moved=1"
    again = google.get("/api/auth/google/start?moved=1", follow_redirects=False)
    assert again.headers["location"].startswith("https://accounts.google.com/")


@pytest.mark.parametrize("name", ["ATREUS_GOOGLE_CLIENT_ID", "ATREUS_GOOGLE_CLIENT_SECRET",
                                  "ATREUS_ALLOWED_EMAILS", "ATREUS_PUBLIC_URL"])
def test_a_setting_left_out_keeps_the_server_closed(google, monkeypatch, name):
    monkeypatch.setenv(name, "")
    assert google.get("/api/tasks").status_code == 401
    assert google.get("/api/auth/google/start").status_code == 404
    assert google_auth.missing() == [name]


def test_with_none_of_them_there_is_no_login(client, monkeypatch):
    for name in google_auth.SETTINGS:
        monkeypatch.delenv(name, raising=False)
    assert client.get("/api/auth/status").json()["required"] is False


VERIFIER = "v" * 43
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")


def app_code(client):
    response = client.get(f"/api/auth/google/start?app={CHALLENGE}", follow_redirects=False)
    sent = {key: values[0] for key, values in parse_qs(urlsplit(response.headers["location"]).query).items()}
    client.nonce = sent["nonce"]
    page = come_back(client, sent["state"])
    assert page.status_code == 200 and "atreus_session" not in page.headers.get("set-cookie", "")
    assert "<script" not in page.text  # the app gets nothing until someone taps
    return re.search(r'href="atreus://signed-in\?code=([^"]+)"', page.text).group(1)


def exchange_code(client, code, verifier=VERIFIER):
    client.cookies.clear()
    return client.post("/api/auth/google/app-token", json={"code": code, "verifier": verifier},
                       headers={"Origin": "http://localhost"})


def test_the_app_trades_its_code_for_a_token_once(google):
    code = app_code(google)
    token = exchange_code(google, code).json()["token"]
    assert google.get("/api/tasks", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert exchange_code(google, code).status_code == 401


def test_a_code_is_no_use_without_the_verifier_of_who_asked(google):
    code = app_code(google)
    assert exchange_code(google, code, "w" * 43).status_code == 401
    assert exchange_code(google, code + "x").status_code == 401
    assert exchange_code(google, "nonsense").status_code == 401


def test_a_code_goes_stale(google, monkeypatch):
    code = app_code(google)
    later = time.time() + 600
    monkeypatch.setattr(google_auth.time, "time", lambda: later)
    assert exchange_code(google, code).status_code == 401


def test_the_apps_challenge_survives_the_move_to_the_public_address(google):
    google.base_url = "http://100.74.212.17:8010"
    first = google.get(f"/api/auth/google/start?app={CHALLENGE}", follow_redirects=False)
    assert first.headers["location"] == f"{PUBLIC}/api/auth/google/start?moved=1&app={CHALLENGE}"
    assert google.get('/api/auth/google/start?app=<script>', follow_redirects=False).status_code == 400
