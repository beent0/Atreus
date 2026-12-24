"""The calendar feed: a private .ics address for a phone calendar (#268)."""
import re

import pytest

from backend import upgrade

NOTE = """# Inbox

## Tasks
- [ ] Buy milk [due:: 2026-03-04] ^allday
- [ ] Call Ana [due:: 2026-03-05 14:30] ^timed
- [ ] No date ^undated
- [x] Done [due:: 2026-03-04] [completion:: 2026-03-04] ^done01
- [ ] Bad date [due:: tomorrow] ^baddate
- [ ] Water [due:: 2026-03-06] [repeat:: every week] ^repeat
"""


@pytest.fixture
def note(vault):
    path = vault / "Inbox.md"
    path.write_text(NOTE)
    return path


def turn_on(client):
    return client.post("/api/calendar-feed").json()["token"]


def feed(client, token):
    return client.get(f"/calendar/{token}.ics")


def events(text):
    """The properties of each event, by UID, after unfolding."""
    found = {}
    for block in re.findall(r"BEGIN:VEVENT\r\n(.*?)END:VEVENT\r\n", text.replace("\r\n ", ""), re.S):
        props = dict(line.split(":", 1) for line in block.split("\r\n") if line)
        found[props["UID"]] = props
    return found


def test_it_is_off_until_turned_on(client, note):
    assert client.get("/api/calendar-feed").json() == {"token": ""}
    assert feed(client, "anything").status_code == 404


def test_turning_on_gives_a_long_token_and_the_feed(client, note):
    token = turn_on(client)
    assert len(token) >= 32
    assert client.get("/api/calendar-feed").json() == {"token": token}
    response = feed(client, token)
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"
    assert response.text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:")
    assert response.text.endswith("END:VCALENDAR\r\n")
    assert "\n" not in response.text.replace("\r\n", "")


def test_open_dated_tasks_all_day_or_timed(client, note):
    found = events(feed(client, turn_on(client)).text)
    assert sorted(found) == ["allday@atreus", "repeat@atreus", "timed@atreus"]
    allday = found["allday@atreus"]
    assert allday["SUMMARY"] == "Buy milk"
    assert allday["DTSTART;VALUE=DATE"] == "20260304"
    assert allday["DTEND;VALUE=DATE"] == "20260305"
    timed = found["timed@atreus"]
    assert timed["DTSTART"] == "20260305T143000"  # no zone: the time as written, wherever the phone is
    assert timed["DURATION"] == "PT30M"
    assert re.fullmatch(r"\d{8}T\d{6}Z", timed["DTSTAMP"])
    assert "RRULE" not in found["repeat@atreus"]


def test_an_invalid_time_leaves_an_all_day_event(client, vault):
    (vault / "Inbox.md").write_text("- [ ] Odd [due:: 2026-03-04 25:99] ^odd\n- [ ] Last [due:: 9999-12-31] ^last\n")
    found = events(feed(client, turn_on(client)).text)
    assert found["odd@atreus"]["DTSTART;VALUE=DATE"] == "20260304"
    assert found["last@atreus"]["DTSTART;VALUE=DATE"] == "99991231"


@pytest.mark.parametrize("fields, expected", [
    ("[due:: 2026-03-04] [deadline:: 2026-03-04]", {"t": ("20260304", "Deadline: T")}),
    ("[deadline:: 2026-03-09 17:00]", {"t-deadline": ("20260309T170000", "Deadline: T")}),
    ("[due:: 2026-03-04] [deadline:: 17:00]", {"t": ("20260304T170000", "Deadline: T")}),
    ("[due:: 2026-03-04 09:00] [deadline:: 2026-03-04]", {"t": ("20260304T090000", "Deadline: T")}),
    ("[due:: 2026-03-04] [deadline:: 2026-03-09]",
     {"t": ("20260304", "T"), "t-deadline": ("20260309", "Deadline: T")}),
    ("[due:: 2026-03-04 09:00] [deadline:: 2026-03-04 17:00]",
     {"t": ("20260304T090000", "T"), "t-deadline": ("20260304T170000", "Deadline: T")}),
    ("[deadline:: 17:00]", {}),
])
def test_deadlines_are_marked(client, vault, fields, expected):
    (vault / "Inbox.md").write_text(f"- [ ] T {fields} ^t\n")
    found = events(feed(client, turn_on(client)).text)
    got = {uid.removesuffix("@atreus"): (e.get("DTSTART") or e["DTSTART;VALUE=DATE"], e["SUMMARY"])
           for uid, e in found.items()}
    # A deadline alone is the task's only event, under its deadline UID or its own
    if "[due::" not in fields:
        expected = {uid.removesuffix("-deadline"): value for uid, value in expected.items()}
    assert got == expected


def test_uids_survive_edits(client, note):
    token = turn_on(client)
    before = set(events(feed(client, token).text))
    note.write_text(note.read_text().replace("Buy milk [due:: 2026-03-04]", "Buy oat milk [due:: 2026-03-08]"))
    assert set(events(feed(client, token).text)) == before


def test_the_same_id_in_two_notes_gives_two_uids(client, vault):
    for name in ("Inbox.md", "Work.md"):
        (vault / name).write_text("- [ ] Same [due:: 2026-03-04] ^same\n")
    assert len(events(feed(client, turn_on(client)).text)) == 2


def test_text_is_escaped_and_long_lines_folded(client, vault):
    title = "a; b, c\\d " + "çãé漢🎉" * 30
    (vault / "Inbox.md").write_text(f"- [ ] {title} [due:: 2026-03-04] ^t\n")
    response = feed(client, turn_on(client))
    for line in response.content.split(b"\r\n"):
        assert len(line) <= 75
        line.decode("utf-8")  # no character is cut in two
    assert events(response.text)["t@atreus"]["SUMMARY"] == "a\\; b\\, c\\\\d " + "çãé漢🎉" * 30


def test_a_new_token_or_turning_off_closes_the_old_address(client, note):
    first = turn_on(client)
    second = turn_on(client)
    assert first != second
    assert feed(client, first).status_code == 404
    assert feed(client, second).status_code == 200
    assert client.delete("/api/calendar-feed").json() == {"status": "success", "token": ""}
    assert feed(client, second).status_code == 404


def test_the_token_opens_the_feed_and_nothing_else(client, note, monkeypatch):
    token = turn_on(client)
    monkeypatch.setenv("ATREUS_PASSWORD", "secret")
    assert feed(client, token).status_code == 200
    bearer = {"Authorization": f"Bearer {token}"}
    for method in (client.get, client.post, client.delete):
        assert method("/api/calendar-feed", headers=bearer).status_code == 401
    assert client.get("/api/tasks", headers=bearer).status_code == 401
    assert client.post(f"/calendar/{token}.ics").status_code == 405


@pytest.mark.parametrize("method", ["post", "delete"])
def test_another_website_cannot_change_the_feed(client, note, method):
    token = turn_on(client)
    response = getattr(client, method)("/api/calendar-feed", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert feed(client, token).status_code == 200


def test_the_settings_answer_does_not_hold_the_token(client, note):
    token = turn_on(client)
    assert token not in client.get("/api/settings").text


def test_the_address_can_be_closed_while_the_vault_is_read_only(client, note, monkeypatch):
    turn_on(client)
    monkeypatch.setattr(upgrade.status, "blocked", "older lines are left")
    assert client.delete("/api/calendar-feed").status_code == 200


def test_joiners_stay_and_control_characters_go(client, vault):
    family, persian = "\U0001F468\u200d\U0001F469\u200d\U0001F467", "\u0645\u06cc\u200c\u0631\u0648\u0645"
    (vault / "Inbox.md").write_text(f"- [ ] {family} {persian}\x00\x07\x1b\x7f\x9f [due:: 2026-03-04] ^t\n")
    assert events(feed(client, turn_on(client)).text)["t@atreus"]["SUMMARY"] == f"{family} {persian}"


def test_head_answers_like_get_without_a_body(client, note):
    token = turn_on(client)
    head, get = client.head(f"/calendar/{token}.ics"), feed(client, token)
    assert head.status_code == 200 and head.content == b""
    for name in ("content-type", "cache-control", "content-length"):
        assert head.headers[name] == get.headers[name]
    assert client.head("/calendar/wrong.ics").status_code == 404
