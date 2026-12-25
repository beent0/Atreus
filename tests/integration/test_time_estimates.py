"""An optional duration on a task, as `[duration:: 1h30m]` on its line (#270)."""
from datetime import date

import pytest

from backend.note import read_task_line, task_line

from test_api import ok, tasks

LINE = "- [ ] Write report [due:: {day}] [duration:: 1h30m] [repeat:: every day] ^report"


def put(vault, text, name="Inbox.md"):
    (vault / name).write_text(f"## Tasks\n{text}\n")


def test_line_round_trip():
    line = "- [ ] Run #gym [due:: 2026-06-01] [duration:: 45m] [priority:: 1] ^abc123"
    task = read_task_line(line)
    assert (task["title"], task["duration"]) == ("Run", "45m")
    assert task_line({**task, "project": "Inbox"}) == line


@pytest.mark.parametrize("hand", [
    "[duration:: [x]]", "[duration:: ]", "[duration::]", "[duration:: a while]", "[duration:: [2h]]",
    "[duration:: 30m] [duration:: 2h]", "[duration:: soon] [duration:: later]",
])
def test_a_field_that_is_not_one_estimate_survives_a_save(client, vault, hand):
    put(vault, f"- [ ] Run {hand} ^abc123")
    task = tasks(client)["abc123"]
    assert task["duration"] is None
    ok(client.post("/api/tasks", json=task))
    assert (vault / "Inbox.md").read_text() == f"## Tasks\n- [ ] Run {hand} ^abc123\n"


def test_an_estimate_beside_a_field_that_is_none_is_read(client, vault):
    put(vault, "- [ ] Run [duration:: soon] [duration:: 30m] ^abc123")
    task = tasks(client)["abc123"]
    assert (task["title"], task["duration"]) == ("Run [duration:: soon]", "30m")


def test_reading_leaves_the_file_untouched(client, vault):
    text = "## Tasks\n- [ ] Plain ^plain1\n- [ ] Long [duration:: 2 hours] [priority:: 1] ^long01\n"
    (vault / "Inbox.md").write_text(text)
    found = tasks(client)
    assert (found["plain1"]["duration"], found["long01"]["duration"]) == (None, "2 hours")
    assert (vault / "Inbox.md").read_text() == text


def test_set_change_and_clear(client, vault, make_task):
    ok(client.post("/api/tasks", json=make_task(duration="30m")))
    assert "[duration:: 30m]" in (vault / "Inbox.md").read_text()
    ok(client.post("/api/tasks", json=make_task(duration="2h")))
    assert tasks(client)["task01"]["duration"] == "2h"
    ok(client.post("/api/tasks", json=make_task(duration=None)))
    assert "duration" not in (vault / "Inbox.md").read_text()


def test_an_older_app_that_does_not_send_it_keeps_it(client, vault, make_task):
    ok(client.post("/api/tasks", json=make_task(duration="30m")))
    ok(client.post("/api/projects", json={"name": "Work"}))
    ok(client.post("/api/tasks", json=make_task(title="Walk")))
    assert tasks(client)["task01"]["duration"] == "30m"
    ok(client.post("/api/tasks", json=make_task(project="Work", loaded_from="Inbox")))
    assert "[duration:: 30m]" in (vault / "Work.md").read_text()


def test_brackets_cannot_break_the_line(client, make_task):
    ok(client.post("/api/tasks", json=make_task(duration="30m] [priority:: 1")))
    task = tasks(client)["task01"]
    assert (task["priority"], task["title"]) == (4, "Run")


def test_repeat_duplicate_and_archive_keep_it(client, vault):
    put(vault, LINE.format(day=date.today().isoformat()))
    ok(client.post("/api/tasks/report/toggle"))
    assert [t["duration"] for t in tasks(client).values()] == ["1h30m", "1h30m"]
    ok(client.post("/api/tasks/Inbox/report/duplicate"))
    ok(client.post("/api/tasks/Inbox/report/archive"))
    assert {t["duration"] for t in ok(client.get("/api/archive"))} == {"1h30m"}
    ok(client.post("/api/tasks/Inbox/report/unarchive"))
    assert {t["duration"] for t in tasks(client).values()} == {"1h30m"}
