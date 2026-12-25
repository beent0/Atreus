"""An old copy of an open past occurrence does not bring its repeat rule back (#259)."""
import pytest


def write(vault, text):
    (vault / "Inbox.md").write_text(text)


def tasks(client):
    return client.get("/api/tasks").json()


def get(client, task_id):
    return next(t for t in tasks(client) if t["id"] == task_id)


def save(client, task, **changes):
    """Saves a task as the app does: its own copy, and the rule that copy had when it was read."""
    response = client.post("/api/tasks", json={
        **task, "loaded_from": task["project"], "loaded_recurring": task["recurring"], **changes})
    assert response.status_code == 200, response.text


def repeating(client):
    return sorted(t["title"] for t in tasks(client) if t["recurring"])


CLEAN = ("## Tasks\n- [ ] Clean [due:: 2026-03-04] [repeat:: every week] ^clean1\n"
         "  - [ ] Floor [repeat:: every day] ^floor1\n")
WATER = "## Tasks\n- [ ] Water [due:: 2026-03-04] [repeat:: every week] ^water1\n"
MOVES = [{}, {"project": "Garden"}]


@pytest.mark.parametrize("move", MOVES)
def test_an_open_subtask_of_a_ticked_parent(client, vault, move):
    write(vault, CLEAN)
    old = get(client, "floor1")
    client.post("/api/tasks/clean1/toggle")  # ticked elsewhere, not archived
    save(client, old, **move)
    assert get(client, "floor1")["recurring"] is None
    assert repeating(client) == ["Clean", "Floor"]  # the next occurrence's only


@pytest.mark.parametrize("move", MOVES)
def test_a_past_occurrence_ticked_and_unticked(client, vault, move):
    write(vault, WATER)
    old = get(client, "water1")
    client.post("/api/tasks/water1/toggle")
    client.post("/api/tasks/water1/toggle")
    save(client, old, priority=1, **move)
    assert (get(client, "water1")["priority"], get(client, "water1")["recurring"]) == (1, None)
    assert repeating(client) == ["Water"]


@pytest.mark.parametrize("new_rule", ["every week", "every month"])
def test_a_rule_given_on_purpose_is_kept(client, vault, new_rule):
    write(vault, WATER)
    client.post("/api/tasks/water1/toggle")
    client.post("/api/tasks/water1/toggle")
    save(client, get(client, "water1"), recurring=new_rule)  # read without a rule
    assert get(client, "water1")["recurring"] == new_rule


def test_a_rule_changed_on_an_old_copy_is_kept(client, vault):
    write(vault, WATER)
    old = get(client, "water1")
    client.post("/api/tasks/water1/toggle")
    client.post("/api/tasks/water1/toggle")
    save(client, old, recurring="every month")
    assert get(client, "water1")["recurring"] == "every month"
