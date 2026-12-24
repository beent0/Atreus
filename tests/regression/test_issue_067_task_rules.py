"""Completing a task follows the same rules however it is done (#67)."""
from datetime import date

import pytest

from backend import vault_parser


class Today(date):
    @classmethod
    def today(cls):
        return cls(2026, 3, 4)  # a Wednesday


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(vault_parser, "date", Today)


def write(vault, text):
    (vault / "Inbox.md").write_text(text)


def tasks(client):
    return client.get("/api/tasks").json()


def save(client, task, **changes):
    """Saves a task as the app does, from its own copy."""
    response = client.post("/api/tasks", json={**task, "loaded_from": task["project"], **changes})
    assert response.status_code == 200, response.text
    return response.json()


def test_editing_a_completed_task_keeps_its_completion_date(client, vault):
    write(vault, "## Tasks\n- [x] Run [completion:: 2026-02-01] ^task01\n")
    [task] = tasks(client)
    del task["completion_date"]
    save(client, task, title="Jog")
    [task] = tasks(client)
    assert (task["title"], task["completion_date"]) == ("Jog", "2026-02-01")


def test_a_completion_date_can_be_changed(client, vault):
    write(vault, "## Tasks\n- [x] Run [completion:: 2026-02-01] ^task01\n")
    [task] = tasks(client)
    save(client, task, completion_date="2026-02-03")
    assert tasks(client)[0]["completion_date"] == "2026-02-03"


def actions(client):
    return [(a["action"], a["task_title"], a["project"], a["details"]) for a in client.get("/api/activity").json()]


WATER = "- [ ] Water [due:: 2026-03-04] [priority:: 2] [repeat:: every week] ^water1\n"


def test_saving_a_recurring_task_as_completed_creates_the_next(client, vault):
    write(vault, f"## Tasks\n{WATER}  - both pots\n  - [ ] Balcony [repeat:: every day] ^balcony\n")
    task = next(t for t in tasks(client) if t["id"] == "water1")
    answer = save(client, task, completed=True, title="Water plants")
    assert answer["next_due"] == "2026-03-11"
    assert (answer["task"]["recurring"], answer["task"]["completion_date"]) == (None, "2026-03-04")
    done = next(t for t in tasks(client) if t["id"] == "water1")
    [new] = [t for t in tasks(client) if t["recurring"] == "every week"]
    assert (done["title"], done["completed"], done["completion_date"]) == ("Water plants", True, "2026-03-04")
    assert (new["completed"], new["due_date"], new["comments"]) == (False, "2026-03-11", ["both pots"])
    assert (vault / "Inbox.md").read_text().count("[repeat::") == 2  # the next one's and its subtask's
    assert actions(client) == [("completed", "Water plants", "Inbox", {"priority": 2})]


@pytest.mark.parametrize("move", [{"project": "Garden"}, {"section": "Later"}])
def test_completing_and_moving_in_one_save(client, vault, move):
    write(vault, f"## Tasks\n{WATER}")
    (vault / "Garden.md").write_text("## Tasks\n- [ ] Dig ^dig001\n")
    [task] = [t for t in tasks(client) if t["id"] == "water1"]
    save(client, task, completed=True, **move)
    [done, new] = sorted((t for t in tasks(client) if t["title"] == "Water"), key=lambda t: not t["completed"])
    assert done == {**done, "id": "water1", "completed": True, "recurring": None, **move}
    assert (new["project"], new["section"], new["due_date"], new["recurring"]) == (
        "Inbox", "Tasks", "2026-03-11", "every week")
    assert "[repeated:: yes]" in "".join(p.read_text() for p in vault.glob("*.md"))


def test_saving_as_completed_twice_creates_one(client, vault):
    write(vault, f"## Tasks\n{WATER}")
    [task] = tasks(client)
    for _ in range(2):  # the second from the same old copy
        save(client, task, completed=True)
    assert [t["due_date"] for t in tasks(client) if t["recurring"]] == ["2026-03-11"]


@pytest.mark.parametrize("move", [{}, {"project": "Garden"}, {"section": "Later"}])
def test_an_old_copy_does_not_start_a_second_series(client, vault, move):
    write(vault, f"## Tasks\n{WATER}")
    [old] = tasks(client)
    client.post("/api/tasks/water1/toggle")  # ticked elsewhere
    save(client, old, **move)
    client.post("/api/tasks/water1/toggle")
    assert [t["due_date"] for t in tasks(client) if t["recurring"]] == ["2026-03-11"]
    assert len(tasks(client)) == 2


def test_a_past_occurrence_reopened_first_can_get_a_new_rule(client, vault):
    write(vault, "## Tasks\n- [ ] Water [repeated:: yes] ^water1\n")
    [task] = tasks(client)
    save(client, task, recurring="every day")
    assert tasks(client)[0]["recurring"] == "every day"


def test_unticking_an_unfinished_series_keeps_its_rule(client, vault):
    """Its rule is not one Atreus knows, so nothing took it over."""
    write(vault, "## Tasks\n- [x] Water [repeat:: every other day] [completion:: 2026-03-04] ^water1\n")
    [task] = tasks(client)
    save(client, task, completed=False)
    assert tasks(client)[0]["recurring"] == "every other day"
