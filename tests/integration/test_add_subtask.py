"""A subtask can be added from the app, written under its parent as the note is written (#296)."""
import pytest

from test_api import ok, tasks
from test_time_estimates import put


def add(client, parent, make_task, **fields):
    return client.post(f"/api/tasks/Inbox/{parent}/subtasks", json=make_task(id="new001", title="New", **fields))


def written(client, vault, make_task, note, parent="parent", **fields):
    put(vault, note)
    ok(add(client, parent, make_task, **fields))
    return (vault / "Inbox.md").read_text()


@pytest.mark.parametrize("before, after", [
    # no lines under the parent, and none anywhere to copy
    ("- [ ] Top ^parent", "- [ ] Top ^parent\n    - [ ] New ^new001"),
    # after the existing subtasks and what they hold, at their indentation
    ("- [ ] Top ^parent\n  - [ ] One ^one001\n    - [ ] Deep ^deep01\n- [ ] Next ^next01",
     "- [ ] Top ^parent\n  - [ ] One ^one001\n    - [ ] Deep ^deep01\n  - [ ] New ^new001\n- [ ] Next ^next01"),
    # tabs
    ("- [ ] Top ^parent\n\t- [ ] One ^one001", "- [ ] Top ^parent\n\t- [ ] One ^one001\n\t- [ ] New ^new001"),
    # after the parent's comments, level with them
    ("- [ ] Top ^parent\n  - a comment\n\n- [ ] Next ^next01",
     "- [ ] Top ^parent\n  - a comment\n  - [ ] New ^new001\n\n- [ ] Next ^next01"),
    # none under the parent: as the note indents elsewhere
    ("- [ ] Top ^parent\n- [ ] Other ^other1\n\t- [ ] One ^one001",
     "- [ ] Top ^parent\n\t- [ ] New ^new001\n- [ ] Other ^other1\n\t- [ ] One ^one001"),
])
def test_written_after_what_the_parent_holds(client, vault, make_task, before, after):
    assert written(client, vault, make_task, before) == f"## Tasks\n{after}\n"
    assert tasks(client)["new001"]["parent_id"] == "parent"


def test_nested_under_a_subtask(client, vault, make_task):
    text = written(client, vault, make_task, "- [ ] Top ^root01\n\t- [ ] Mid ^parent\n\t- [ ] Last ^last01")
    assert text == "## Tasks\n- [ ] Top ^root01\n\t- [ ] Mid ^parent\n\t\t- [ ] New ^new001\n\t- [ ] Last ^last01\n"
    assert tasks(client)["new001"]["parent_id"] == "parent"


def test_line_endings_are_kept(client, vault, make_task):
    (vault / "Inbox.md").write_bytes(b"## Tasks\r\n- [ ] Top ^parent\r\n")
    ok(add(client, "parent", make_task))
    assert (vault / "Inbox.md").read_bytes() == b"## Tasks\r\n- [ ] Top ^parent\r\n    - [ ] New ^new001\r\n"


def test_a_code_block_left_open_does_not_swallow_it(client, vault, make_task):
    written(client, vault, make_task, "- [ ] Top ^parent\n  - note\n\n  ```\n  code\n- [ ] Next ^next01")
    assert tasks(client)["new001"]["parent_id"] == "parent"


def test_fields_are_written_and_the_parent_line_is_not_touched(client, vault, make_task):
    parent = "- [ ] Top [duration:: 4h] [spent:: 1h] ^parent"
    text = written(client, vault, make_task, parent, due_date="2026-06-01", duration="30m", priority=2,
                   labels=["gym"], project="Elsewhere", section="Other", parent_id="bogus1", completed=True)
    assert text == f"## Tasks\n{parent}\n    - [ ] New #gym [due:: 2026-06-01] [duration:: 30m] [priority:: 2] ^new001\n"


def test_it_is_in_its_parents_section(client, vault, make_task):
    (vault / "Inbox.md").write_text("## Later\n- [ ] Top ^parent\n")
    ok(add(client, "parent", make_task))
    assert tasks(client)["new001"]["section"] == "Later"
    assert (vault / "Inbox.md").read_text() == "## Later\n- [ ] Top ^parent\n    - [ ] New ^new001\n"


def test_an_id_the_note_uses_is_replaced_and_answered(client, vault, make_task):
    put(vault, "- [ ] Top ^parent\n- [ ] Other ^new001")
    answer = ok(add(client, "parent", make_task))
    assert answer["task"]["id"] != "new001"
    assert tasks(client)[answer["task"]["id"]]["parent_id"] == "parent"
    assert [a["action"] for a in ok(client.get("/api/activity"))] == ["created"]


def test_a_repeating_parent_takes_it_to_its_next_occurrence(client, vault, make_task):
    written(client, vault, make_task, "- [ ] Top [due:: 2026-03-04] [repeat:: every day] ^parent")
    ok(client.post("/api/tasks/parent/toggle"))
    copies = [t for t in tasks(client).values() if t["title"] == "New" and t["id"] != "new001"]
    assert len(copies) == 1 and not copies[0]["completed"]
    assert tasks(client)[copies[0]["parent_id"]]["completed"] is False


@pytest.mark.parametrize("note, status, says", [
    ("- [ ] Other ^other1", 404, "no longer there"),
    ("- [x] Top ^parent", 409, "completed"),
])
def test_a_parent_gone_or_completed_is_refused(client, vault, make_task, note, status, says):
    put(vault, note)
    refused = add(client, "parent", make_task)
    assert refused.status_code == status and says in refused.json()["detail"]
    assert (vault / "Inbox.md").read_text() == f"## Tasks\n{note}\n"


def test_a_note_that_is_gone_is_refused(client, make_task):
    refused = client.post("/api/tasks/Nowhere/parent/subtasks", json=make_task())
    assert refused.status_code == 404 and "no longer there" in refused.json()["detail"]


def test_its_comments_go_under_it(client, vault, make_task):
    text = written(client, vault, make_task, "- [ ] Top ^parent", comments=["why"])
    assert tasks(client)["new001"]["comments"] == ["why"]
    assert text.endswith("    - [ ] New ^new001\n      - why\n"), text


def test_sending_it_again_after_a_lost_answer_adds_no_second_one(client, vault, make_task):
    """#304, for subtasks: the form keeps its ID, and what was changed since is saved."""
    put(vault, "- [ ] Top ^parent")
    ok(add(client, "parent", make_task))
    ok(client.post("/api/tasks/Inbox/parent/subtasks", json=make_task(id="new001", title="New, reworded")))
    assert (vault / "Inbox.md").read_text() == "## Tasks\n- [ ] Top ^parent\n    - [ ] New, reworded ^new001\n"
