"""None and null in an assistant action mean that the value is not given (#234)."""
import pytest

from backend.routes import assistant


def propose_and_approve(client, tag):
    [action] = assistant.parse_assistant_actions(f"[ACTION: {tag}]")[1]
    [result] = client.post("/api/assistant/actions", json={"actions": [action]}).json()["results"]
    return action["summary"], result


@pytest.mark.parametrize("none", ["None", "none", "null", "NULL"])
def test_a_new_task_ignores_them(client, none):
    summary, result = propose_and_approve(client, "CREATE_TASK | title: Stretch | " + " | ".join(
        f"{key}: {none}" for key in ("project", "section", "recurring", "due_date", "priority")))
    assert (summary, result) == ("Create “Stretch” in Inbox", {"ok": True})
    [task] = client.get("/api/tasks").json()
    assert (task["project"], task["section"], task["recurring"], task["due_date"], task["priority"]) == (
        "Inbox", "Tasks", None, None, 4)


@pytest.mark.parametrize("none", ["None", "null"])
def test_an_edit_keeps_the_title_and_project_but_clears_the_date(client, make_task, none):
    client.post("/api/tasks", json=make_task(due_date="2026-03-04"))
    summary, result = propose_and_approve(
        client, f"EDIT_TASK | id: task01 | title: {none} | project: {none} | due_date: {none}")
    assert (summary, result) == ("Change “Run”: no date", {"ok": True})
    [task] = client.get("/api/tasks").json()
    assert (task["title"], task["project"], task["due_date"]) == ("Run", "Inbox", None)


def test_what_an_edit_cannot_clear_still_fails(client, make_task):
    client.post("/api/tasks", json=make_task(recurring="every day"))
    _, result = propose_and_approve(client, "EDIT_TASK | id: task01 | priority: 1 | recurring: none")
    assert not result["ok"] and "recurring" in result["error"]
