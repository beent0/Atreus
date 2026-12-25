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


@pytest.mark.parametrize("none", ["None", "none"])
def test_an_edit_keeps_the_title_and_project_but_clears_the_date(client, make_task, none):
    client.post("/api/tasks", json=make_task(due_date="2026-03-04"))
    summary, result = propose_and_approve(
        client, f"EDIT_TASK | id: task01 | title: {none} | project: {none} | due_date: {none}")
    assert (summary, result) == ("Change “Run”: due date removed", {"ok": True})
    [task] = client.get("/api/tasks").json()
    assert (task["title"], task["project"], task["due_date"]) == ("Run", "Inbox", None)


@pytest.mark.parametrize("empty", ["null", "NULL", ""])
def test_null_and_empty_change_nothing_in_an_edit(client, make_task, empty):
    client.post("/api/tasks", json=make_task(due_date="2026-03-04"))
    summary, result = propose_and_approve(client, f"EDIT_TASK | id: task01 | due_date: {empty} | priority: {empty} | title: Jog")
    assert (summary, result) == ("Change “Run”: renamed “Jog”", {"ok": True})
    [task] = client.get("/api/tasks").json()
    assert (task["title"], task["due_date"]) == ("Jog", "2026-03-04")


def test_the_model_is_told_how_to_remove_a_date(vault):
    assert "due_date: none" in assistant.build_assistant_system_prompt()


@pytest.mark.parametrize("day", ["2027-W01-1", "20270101", "2027-1-5", "2027-02-30", "２０２７-01-01"])
def test_a_date_is_written_one_way(client, day):
    _, result = propose_and_approve(client, f"CREATE_TASK | title: A | due_date: {day}")
    assert not result["ok"] and "YYYY-MM-DD" in result["error"]


def test_what_an_edit_cannot_clear_still_fails(client, make_task):
    client.post("/api/tasks", json=make_task(recurring="every day"))
    _, result = propose_and_approve(client, "EDIT_TASK | id: task01 | priority: 1 | recurring: none")
    assert not result["ok"] and "recurring" in result["error"]
