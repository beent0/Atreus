"""An old copy of a recurring subtask does not start a second series once its parent is completed (#256)."""
import pytest


def write(vault, text):
    (vault / "Inbox.md").write_text(text)


def tasks(client):
    return client.get("/api/tasks").json()


def get(client, task_id):
    return next(t for t in tasks(client) if t["id"] == task_id)


def save(client, task, **changes):
    """Saves a task as the app does, from its own copy."""
    response = client.post("/api/tasks", json={**task, "loaded_from": task["project"], **changes})
    assert response.status_code == 200, response.text


def repeating(client):
    return sorted(t["title"] for t in tasks(client) if t["recurring"])


CLEAN = ("## Tasks\n- [ ] Clean [due:: 2026-03-04] [repeat:: every week] ^clean1\n"
         "  - [ ] Floor [repeat:: every day] ^floor1\n"
         "    - [ ] Corners [repeat:: every month] ^corner\n"
         "  - [ ] Windows ^wind01\n")
SERIES = ["Clean", "Corners", "Floor"]
MOVES = [{}, {"project": "Garden"}]


@pytest.mark.parametrize("subtask", ["floor1", "corner"])
@pytest.mark.parametrize("move", MOVES)
def test_after_the_parent_is_archived(client, vault, subtask, move):
    write(vault, CLEAN)
    old = get(client, subtask)
    client.post("/api/tasks/Inbox/clean1/archive")
    save(client, old, **move)
    assert get(client, subtask)["recurring"] is None  # added back, as before
    assert repeating(client) == SERIES


@pytest.mark.parametrize("subtask", ["floor1", "corner"])
@pytest.mark.parametrize("completed", [True, False])
@pytest.mark.parametrize("move", MOVES)
def test_after_the_parent_is_ticked(client, vault, subtask, completed, move):
    write(vault, CLEAN)
    old = get(client, subtask)
    client.post("/api/tasks/clean1/toggle")
    client.post(f"/api/tasks/{subtask}/toggle")
    save(client, old, completed=completed, **move)
    assert repeating(client) == SERIES


def test_an_open_subtask_saved_as_completed(client, vault):
    write(vault, CLEAN)
    old = get(client, "floor1")
    client.post("/api/tasks/clean1/toggle")
    save(client, old, completed=True)
    assert repeating(client) == SERIES


@pytest.mark.parametrize("path", ["{}/toggle", "Inbox/{}/archive"])
def test_a_subtask_of_an_ordinary_task_keeps_its_rule(client, vault, path):
    write(vault, "## Tasks\n- [ ] Clean ^clean1\n  - [x] Floor [repeat:: every day] [completion:: 2026-03-04] ^floor1\n"
                 "  - [x] Windows [completion:: 2026-03-04] ^wind01\n")
    floor, windows = get(client, "floor1"), get(client, "wind01")
    client.post("/api/tasks/" + path.format("clean1"))
    save(client, floor, priority=1)
    save(client, windows, recurring="every week")
    assert repeating(client) == ["Floor", "Windows"]


@pytest.mark.parametrize("how", ["toggle", "archive"])
@pytest.mark.parametrize("move", MOVES)
def test_a_reopened_parent_with_a_new_rule_still_copies_its_subtasks(client, vault, how, move):
    write(vault, CLEAN)
    if how == "toggle":
        client.post("/api/tasks/clean1/toggle")
        client.post("/api/tasks/clean1/toggle")
    else:
        client.post("/api/tasks/Inbox/clean1/archive")
        client.post("/api/tasks/Inbox/clean1/unarchive")
    save(client, get(client, "clean1"), recurring="every month", **move)
    client.post("/api/tasks/clean1/toggle")
    [new] = [t for t in tasks(client) if t["title"] == "Clean" and t["recurring"] == "every month"]
    assert sorted(t["title"] for t in tasks(client) if t["parent_id"] == new["id"]) == ["Floor", "Windows"]
