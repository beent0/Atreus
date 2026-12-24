"""An approved change that would no longer do what its line said is refused (#232)."""
import pytest

from backend.routes import assistant


def approve(client, actions):
    return client.post("/api/assistant/actions", json={"actions": actions}).json()["results"]


@pytest.mark.parametrize("tag", ["COMPLETE_TASK | id: task01", "EDIT_TASK | id: task01 | title: Walk"])
@pytest.mark.parametrize("change", [{"title": "Run a marathon"}])
def test_a_task_renamed_since_is_left_alone(client, vault, make_task, tag, change):
    client.post("/api/tasks", json=make_task())
    actions = assistant.parse_assistant_actions(f"[ACTION: {tag}]")[1]
    client.post("/api/tasks", json=make_task(**change))
    before = (vault / "Inbox.md").read_text()
    [result] = approve(client, actions)
    assert not result["ok"] and "changed since" in result["error"]
    assert (vault / "Inbox.md").read_text() == before


def test_a_task_that_repeats_since_is_not_completed(client, vault, make_task):
    client.post("/api/tasks", json=make_task())
    actions = assistant.parse_assistant_actions("[ACTION: COMPLETE_TASK | id: task01]")[1]
    client.post("/api/tasks", json=make_task(recurring="every day"))
    assert not approve(client, actions)[0]["ok"]
    assert "- [x]" not in (vault / "Inbox.md").read_text()


@pytest.mark.parametrize("fields", [{}, {"recurring": "every day", "due_date": "2026-03-04"}])
def test_a_task_completed_since_is_not_edited(client, vault, make_task, fields):
    client.post("/api/tasks", json=make_task(**fields))
    actions = assistant.parse_assistant_actions("[ACTION: EDIT_TASK | id: task01 | due_date: 2027-02-02]")[1]
    client.post("/api/tasks/task01/toggle")
    before = (vault / "Inbox.md").read_text()
    assert "changed since" in approve(client, actions)[0]["error"]
    assert (vault / "Inbox.md").read_text() == before


def test_an_edit_after_completing_in_one_answer_is_refused(client, vault, make_task):
    client.post("/api/tasks", json=make_task(recurring="every day", due_date="2026-03-04"))
    actions = assistant.parse_assistant_actions(
        "[ACTION: COMPLETE_TASK | id: task01][ACTION: EDIT_TASK | id: task01 | due_date: 2027-02-02]")[1]
    done, edited = approve(client, actions)
    assert done["ok"] and "completed" in edited["error"]
    assert "2027-02-02" not in (vault / "Inbox.md").read_text()


def test_a_completed_task_can_still_be_edited_when_the_line_says_so(client, make_task):
    client.post("/api/tasks", json=make_task(completed=True))
    actions = assistant.parse_assistant_actions("[ACTION: EDIT_TASK | id: task01 | priority: 1]")[1]
    assert actions[0]["summary"] == "Change “Run” (completed): priority 1"
    assert approve(client, actions) == [{"ok": True}]


def test_a_task_deleted_since_is_said_to_be_gone(client, make_task):
    client.post("/api/tasks", json=make_task())
    actions = assistant.parse_assistant_actions("[ACTION: COMPLETE_TASK | id: task01]")[1]
    client.delete("/api/tasks/Inbox/task01")
    assert "no such task" in approve(client, actions)[0]["error"]


def test_the_actions_of_one_proposal_do_not_block_each_other(client, make_task):
    client.post("/api/tasks", json=make_task())
    actions = assistant.parse_assistant_actions(
        "[ACTION: EDIT_TASK | id: task01 | title: Walk | project: Camp][ACTION: CREATE_TASK | title: Walk | project: Camp]"
        "[ACTION: CREATE_PROJECT | name: Camp][ACTION: COMPLETE_TASK | id: task01]")[1]
    assert approve(client, actions) == [{"ok": True}] * 4
