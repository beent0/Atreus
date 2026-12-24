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
