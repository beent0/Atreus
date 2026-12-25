"""A repeating task keeps the subtasks ticked before it is completed (#288)."""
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


CLEAN = ("## Tasks\n"
         "- [ ] Weekly clean [due:: 2026-03-04] [duration:: 2h] [repeat:: every week] ^rec002\n"
         "  - [ ] Kitchen [duration:: 30m] ^kit002\n"
         "    - [ ] Oven ^oven02\n"
         "  - [ ] Bathroom ^bat002\n")


def write(vault, text):
    (vault / "Inbox.md").write_text(text)


def tick(client, task_id, auto_archive=True):
    """What the app sends once Undo has passed, with auto-archive on or off."""
    path = f"Inbox/{task_id}/archive" if auto_archive else f"{task_id}/toggle?completed=true"
    response = client.post(f"/api/tasks/{path}")
    assert response.status_code == 200, response.text


def by_title(client, completed):
    return {t["title"]: t for t in client.get("/api/tasks").json() if t["completed"] == completed}


def assert_whole_next_occurrence(client):
    tasks = client.get("/api/tasks").json()
    # Ticked without auto-archive, the old one stays in the note with its subtasks.
    under = {t["id"] for t in tasks if t["title"] == "Weekly clean" and not t["completed"]}
    for t in tasks:  # each parent is listed before its subtasks
        if t["parent_id"] in under:
            under.add(t["id"])
    listed = [t for t in tasks if t["id"] in under]
    assert not any(t["completed"] for t in listed)
    new = {t["title"]: t for t in listed}
    assert len(listed) == 4
    assert set(new) == {"Weekly clean", "Kitchen", "Oven", "Bathroom"}
    assert new["Weekly clean"]["due_date"] == "2026-03-11"
    assert new["Kitchen"]["parent_id"] == new["Bathroom"]["parent_id"] == new["Weekly clean"]["id"]
    assert new["Oven"]["parent_id"] == new["Kitchen"]["id"]
    assert all(t["completion_date"] is None and t["spent"] is None for t in new.values())


@pytest.mark.parametrize("auto_archive", [True, False])
@pytest.mark.parametrize("ticked", [["kit002"], ["oven02"], ["oven02", "kit002", "bat002"],
                                    ["kit002", "oven02"]])
def test_ticked_subtasks_come_round_again(client, vault, auto_archive, ticked):
    write(vault, CLEAN)
    for task_id in ticked:
        tick(client, task_id, auto_archive)
    tick(client, "rec002", auto_archive)
    assert_whole_next_occurrence(client)


def test_a_ticked_subtask_waits_for_its_parent_then_goes_with_it(client, vault):
    write(vault, CLEAN)
    tick(client, "kit002")
    tick(client, "kit002")  # sent twice, as after a lost answer
    done = by_title(client, completed=True)
    assert set(done) == {"Kitchen"}
    assert done["Kitchen"]["completion_date"] == "2026-03-04"
    assert by_title(client, completed=False)["Weekly clean"]["spent"] is None
    assert client.get("/api/archive").json() == []
    tick(client, "rec002")
    archived = {t["title"]: t["completed"] for t in client.get("/api/archive").json()}
    assert archived == {"Weekly clean": True, "Kitchen": True, "Oven": False, "Bathroom": False}


def test_reopening_and_unarchiving_keep_every_subtask(client, vault):
    write(vault, CLEAN)
    tick(client, "kit002")
    client.post("/api/tasks/kit002/toggle?completed=false")
    assert "Kitchen" in by_title(client, completed=False)
    tick(client, "kit002")
    tick(client, "rec002")
    assert client.post("/api/tasks/Inbox/rec002/unarchive").status_code == 200
    back = [t for t in client.get("/api/tasks").json() if t["title"] == "Kitchen"]
    assert sorted((t["parent_id"] == "rec002", t["completed"]) for t in back) == [(False, False), (True, True)]


def test_under_a_repeating_subtask(client, vault):
    write(vault, "## Tasks\n- [ ] Home ^home01\n"
                 "  - [ ] Floor [due:: 2026-03-04] [repeat:: every day] ^floor1\n"
                 "    - [ ] Corners ^corner\n")
    tick(client, "corner")
    tick(client, "floor1")
    assert set(by_title(client, completed=False)) == {"Home", "Floor", "Corners"}


@pytest.mark.parametrize("parent", ["", " [repeat:: now and then]"])
def test_other_subtasks_are_still_archived(client, vault, parent):
    write(vault, f"## Tasks\n- [ ] Clean{parent} ^clean1\n  - [ ] Floor ^floor1\n")
    tick(client, "floor1")
    assert [t["title"] for t in client.get("/api/archive").json()] == ["Floor"]
