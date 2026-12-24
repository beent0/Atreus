"""The line the user approves says which task is meant and all that will happen (#231)."""
import pytest

from backend.routes import assistant


def propose(text):
    return assistant.parse_assistant_actions(text)[1]


def summaries(text):
    return [a["summary"] for a in propose(text)]


def approve(client, actions):
    return client.post("/api/assistant/actions", json={"actions": actions}).json()["results"]


def test_tasks_with_the_same_title_are_told_apart(vault):
    (vault / "Inbox.md").write_text(
        "## Tasks\n- [ ] Call [due:: 2026-03-04] ^a1\n- [ ] Call ^a2\n\n## Later\n- [ ] Call ^a3\n")
    (vault / "Work.md").write_text("## Tasks\n- [ ] Call ^b1\n- [ ] Plan ^b2\n")
    assert summaries("".join(f"[ACTION: COMPLETE_TASK | id: {i}]" for i in ("a1", "a2", "a3", "b1", "b2"))) == [
        "Complete “Call” (Inbox, due 2026-03-04)", "Complete “Call” (Inbox, no date)",
        "Complete “Call” (Inbox, section Later, no date)", "Complete “Call” (Work, no date)", "Complete “Plan”"]


def test_a_past_occurrence_does_not_make_the_open_task_unclear(vault):
    (vault / "Inbox.md").write_text(
        "## Tasks\n- [ ] Water ^a1\n- [x] Water [completion:: 2026-03-04] [repeated:: yes] ^a2\n")
    assert summaries("[ACTION: EDIT_TASK | id: a1 | priority: 1][ACTION: EDIT_TASK | id: a2 | priority: 1]") == [
        "Change “Water”: priority 1", "Change “Water” (Inbox, no date, completed): priority 1"]


def test_a_move_says_that_it_makes_a_project(client, make_task):
    client.post("/api/tasks", json=make_task())
    assert summaries("[ACTION: EDIT_TASK | id: task01 | project: Camp]") == [
        "Change “Run”: moved to Camp (a new project)"]
    client.post("/api/projects", json={"name": "Camp"})
    assert summaries("[ACTION: EDIT_TASK | id: task01 | project: Camp]") == ["Change “Run”: moved to Camp"]


@pytest.mark.parametrize("field", ["due:: 2020-01-01", "repeat:: every day", "priority:: 1", "section:: Later",
                                   "completion:: 2020-01-01", "deadline:: 2020-01-01", "repeated:: yes"])
def test_a_title_cannot_set_other_fields(client, vault, make_task, field):
    client.post("/api/tasks", json=make_task())
    before = (vault / "Inbox.md").read_text()
    results = approve(client, propose(f"[ACTION: CREATE_TASK | title: Pay [{field}] | due_date: 2027-01-01]"
                                      f"[ACTION: EDIT_TASK | id: task01 | title: Pay [{field}]]"))
    assert [r["ok"] for r in results] == [False, False] and "title" in results[0]["error"]
    assert (vault / "Inbox.md").read_text() == before
