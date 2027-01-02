"""Sharing with the server while the app is closed: backend/away_sync.py."""
import json

import pytest
from fastapi.testclient import TestClient
from two_places import Place, Sync

from backend import away_sync, main, on_device, phone_sync, vault_parser

INBOX = "# Inbox\n\n## Tasks\n- [ ] Milk ^milk01\n- [ ] Ana ^ana001\n- [ ] Wax ^wax001\n- [ ] Skis ^skis01\n"


class Server:
    """What ShareJob.java sends to, over HTTP."""

    def __init__(self, place):
        self.place, self.client, self.asked = place, TestClient(main.app), []
        self.instead = lambda path, body: None  # an answer of its own, or something that happens first

    def __call__(self, path, body):
        self.asked.append((path, body))
        other = self.instead(path, body)
        if other is not None:
            return json.dumps(other)
        with self.place:
            answer = self.client.request("GET" if body is None else "POST", f"/api/copies{path}", content=body,
                                         headers={"Content-Type": "application/json"})
        return json.dumps({"status": answer.status_code, "body": answer.text})


@pytest.fixture
def both(tmp_path):
    phone, server = Place(tmp_path / "phone"), Place(tmp_path / "server")
    phone.write("Inbox.md", INBOX)
    Sync(phone, server).until_same()
    return phone, server, Server(server)


def share(phone, send):
    with phone:
        return away_sync.share(send)


def test_changes_go_both_ways(both):
    phone, server, send = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))
    server.write("Inbox.md", INBOX.replace("Ana", "Call Ana"))
    assert share(phone, send) == "done"
    assert phone.notes() == server.notes()
    assert "Oat milk" in server.notes()["Inbox.md"] and "Call Ana" in phone.notes()["Inbox.md"]


def test_with_nothing_changed_it_asks_once(both):
    phone, _, send = both
    assert share(phone, send) == "done"
    assert send.asked == [("", None)]


@pytest.mark.parametrize("answer, result", [
    ({"status": 0, "body": ""}, "later"), ({"status": 502, "body": "<html>"}, "later"),
    ({"status": 200, "body": "<html>sign in to this network"}, "later"), ({"status": 200, "body": "{}"}, "later"),
    ({"status": 401, "body": "{}"}, "needs user"), ({"status": 404, "body": "{}"}, "needs user"),
    ({"status": 302, "body": ""}, "later")])
def test_an_answer_that_is_none_changes_nothing(both, answer, result):
    phone, server, send = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))
    send.instead = lambda path, body: answer
    assert share(phone, send) == result
    assert "Oat milk" in phone.notes()["Inbox.md"] and server.notes()["Inbox.md"] == INBOX


def test_a_lost_answer_is_found_out_by_the_next_round(both):
    phone, server, send = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))

    def lose(path, body):
        if path == "" and body:
            send.instead = lambda path, body: None
            send(path, body)
            return {"status": 0, "body": ""}
    send.instead = lose
    assert share(phone, send) == "later"
    phone.write("Inbox.md", INBOX.replace("Milk", "Soy milk"))
    assert share(phone, send) == "done"
    assert phone.notes()["Inbox.md"] == server.notes()["Inbox.md"] == INBOX.replace("Milk", "Soy milk")


def test_many_deletes_wait_for_the_user(both):
    phone, server, send = both
    phone.write("Inbox.md", "# Inbox\n\n## Tasks\n- [ ] Milk ^milk01\n")
    assert share(phone, send) == "needs user"
    assert server.notes()["Inbox.md"] == INBOX


def test_two_that_never_met_are_not_joined_out_of_sight(tmp_path):
    phone, server = Place(tmp_path / "phone"), Place(tmp_path / "server")
    phone.write("Inbox.md", INBOX)
    assert share(phone, Server(server)) == "needs user"
    assert server.notes() == {}


def test_a_conflict_is_there_when_the_app_is_opened(both):
    phone, server, send = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))
    server.write("Inbox.md", INBOX.replace("Milk", "Soy milk"))
    assert share(phone, send) == "done"
    with phone:
        conflict, = phone_sync.conflicts()
    assert conflict["fields"][0]["theirs"] == {"title": "Soy milk"}


@pytest.mark.parametrize("step", ["read", "join", "send", "sent"])
def test_the_page_may_be_in_a_round_of_its_own(both, step):
    """The app is opened while this runs, or this starts as the app is left."""
    phone, server, send = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))
    server.write("Inbox.md", INBOX.replace("Wax", "Ski wax"))
    page = Sync(phone, server)

    def meanwhile(now):
        if now != step:
            return
        page.between = lambda _: None
        with phone:
            vault_parser.delete_task("Inbox", "skis01")
        server.write("Inbox.md", server.notes()["Inbox.md"].replace("Ana", "Call Ana"))
        assert share(phone, send) == "done"
        phone.write("Inbox.md", phone.notes()["Inbox.md"].replace("Call Ana", "Call Ana back"))
    page.between = meanwhile
    try:
        page.round()
    except Exception as refused:
        assert getattr(refused, "status_code", None) == 409
    page.until_same()
    assert phone.notes()["Inbox.md"] == INBOX.replace("Milk", "Oat milk").replace("Wax", "Ski wax") \
        .replace("Ana", "Call Ana back").replace("- [ ] Skis ^skis01\n", "")


def test_the_page_does_not_confirm_what_another_round_could_not_send(both):
    phone, server, send = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))
    page = Sync(phone, server)

    def meanwhile(step):
        if step == "sent":  # the server has taken the page's round, which has not heard so yet
            page.between = lambda _: None
            phone.write("Inbox.md", INBOX.replace("Milk", "Soy milk"))
            send.instead = lambda path, body: {"status": 0, "body": ""} if path == "" and body else None
            assert share(phone, send) == "later"
    page.between = meanwhile
    page.round()
    page.until_same()
    assert server.notes()["Inbox.md"] == INBOX.replace("Milk", "Soy milk")


def test_android_hands_over_who_sends(both, monkeypatch):
    phone, server, send = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))
    monkeypatch.setattr(on_device, "_start", lambda folder: None)

    class Sender:
        def send(self, path, body):
            return send(path, body)
    with phone:
        assert on_device.share("folder", Sender()) == "done"
    assert "Oat milk" in server.notes()["Inbox.md"]
