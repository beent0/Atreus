"""An edit kept on a device, merged field by field into the note (#333, slice 3)."""
import pytest

from backend import activity_db

LINE = "- [ ] Water the plants #home [priority:: 2] [due:: 2026-03-05] ^plant1"
INBOX = f"# Inbox\n\n## Tasks\n{LINE}\n  - use the can\n"

BASE = {"title": "Water the plants", "priority": 2, "due_date": "2026-03-05", "due_time": None, "deadline": None,
        "is_deadline": False, "recurring": None, "duration": None, "labels": ["home"],
        "comments": ["use the can"], "completed": False}


@pytest.fixture(autouse=True)
def notes(vault):
    (vault / "Inbox.md").write_text(INBOX)


def edit(change_id="change-0000000001", base=None, task_id="plant1", project="Inbox", **values):
    base = {**BASE, **(base or {})}
    mine = {k: v for k, v in {**base, **values}.items() if k != "completed"}
    return {"change_id": change_id, "kind": "edit", "task": {"id": task_id, "project": project},
            "base": base, "day": "2026-03-04", "values": mine}


def inbox(vault):
    return (vault / "Inbox.md").read_text()


def note(vault, old, new):
    """As typed in Obsidian."""
    (vault / "Inbox.md").write_text(inbox(vault).replace(old, new))


def test_an_edit_changes_its_fields_and_leaves_the_notes_other_ones(client, vault):
    note(vault, "Water the plants", "Water all the plants")
    result = client.post("/api/changes", json=edit(priority=1)).json()
    assert result["conflicts"] == []
    assert (result["task"]["title"], result["task"]["priority"]) == ("Water all the plants", 1)
    assert "- [ ] Water all the plants #home [due:: 2026-03-05] [priority:: 1] ^plant1\n  - use the can\n" in inbox(vault)
    assert [a["action"] for a in activity_db.get_activity_log()] == ["edited"]


def test_where_both_changed_a_field_the_note_keeps_it_and_the_answer_says_so(client, vault):
    note(vault, "Water the plants", "Water all the plants")
    result = client.post("/api/changes", json=edit(title="Water the fern", priority=1)).json()
    assert result["conflicts"] == [{"field": "title", "mine": {"title": "Water the fern"},
                                    "theirs": {"title": "Water all the plants"}}]
    assert "- [ ] Water all the plants #home [due:: 2026-03-05] [priority:: 1]" in inbox(vault)
    assert "fern" not in inbox(vault)


def test_a_conflict_alone_writes_nothing(client, vault):
    note(vault, "[priority:: 2]", "[priority:: 3]")
    before = inbox(vault)
    assert client.post("/api/changes", json=edit(priority=1)).json()["conflicts"][0]["field"] == "priority"
    assert inbox(vault) == before
    assert activity_db.get_activity_log() == []


def test_the_same_change_on_both_sides_is_no_conflict(client, vault):
    note(vault, "[priority:: 2]", "[priority:: 1]")
    assert client.post("/api/changes", json=edit(priority=1)).json()["conflicts"] == []


@pytest.mark.parametrize("mine", [{"due_date": "2026-03-09"}, {"due_time": "09:00"},
                                  {"deadline": "2026-03-09", "is_deadline": True}, {"recurring": "every day"}])
def test_dates_time_deadline_and_repeat_are_one_field(client, vault, mine):
    note(vault, "[due:: 2026-03-05]", "[due:: 2026-03-07]")
    before = inbox(vault)
    result = client.post("/api/changes", json=edit(**mine)).json()
    assert [c["field"] for c in result["conflicts"]] == ["due"]
    assert result["conflicts"][0]["theirs"]["due_date"] == "2026-03-07"
    assert inbox(vault) == before


def test_a_time_written_short_in_the_note_is_the_same_time(client, vault):
    note(vault, "[due:: 2026-03-05]", "[due:: 2026-03-05 9:00]")
    result = client.post("/api/changes", json=edit(base={"due_time": "09:00"}, due_date="2026-03-06")).json()
    assert result["conflicts"] == []
    assert "[due:: 2026-03-06 09:00]" in inbox(vault)


def test_labels_and_comments_from_both_sides_are_kept(client, vault):
    note(vault, "#home", "#home #garden")
    note(vault, "  - use the can\n", "  - use the can\n  - and the hose\n")
    result = client.post("/api/changes", json=edit(labels=["weekly"], comments=["use the can", "before noon"])).json()
    assert result["conflicts"] == []
    assert sorted(result["task"]["labels"]) == ["garden", "weekly"]
    assert result["task"]["comments"] == ["use the can", "and the hose", "before noon"]


def test_an_edit_sent_again_writes_nothing(client, vault):
    first = client.post("/api/changes", json=edit(priority=1)).json()
    note(vault, "[priority:: 1]", "[priority:: 2]")  # put back in Obsidian since
    after = inbox(vault)
    assert client.post("/api/changes", json=edit(priority=1)).json() == first
    assert inbox(vault) == after


def test_an_edit_cut_off_after_writing_adds_no_comment_twice(client, vault):
    note(vault, "  - use the can\n", "  - use the can\n  - and the hose\n")
    change = edit(comments=["use the can", "before noon"])
    client.post("/api/changes", json=change)
    written = inbox(vault)
    with activity_db.get_db() as db:
        db.execute("DELETE FROM applied_changes")  # stopped before the answer was recorded
    assert client.post("/api/changes", json=change).json()["conflicts"] == []
    assert inbox(vault) == written


@pytest.mark.parametrize("completed, state", [(False, "completed"), (True, "reopened")])
def test_a_task_ticked_or_unticked_meanwhile_is_asked_about(client, vault, completed, state):
    if not completed:
        note(vault, "- [ ]", "- [x]")
    before = inbox(vault)
    result = client.post("/api/changes", json=edit(base={"completed": completed}, priority=1))
    assert (result.status_code, result.json()["state"]) == (409, state)
    assert inbox(vault) == before
    # Told to go ahead, the device says what the note says, and the tick stays as it is
    sent = client.post("/api/changes", json=edit("change-0000000002", base={"completed": not completed}, priority=1))
    assert sent.status_code == 200
    assert sent.json()["task"]["completed"] is not completed
    assert "[priority:: 1]" in inbox(vault)


def test_a_past_occurrence_is_not_given_its_rule_again(client, vault):
    note(vault, "- [ ]", "- [x]")
    note(vault, "^plant1", "[repeated:: yes] ^plant1")
    client.post("/api/changes", json=edit(base={"completed": True}, recurring="every day"))
    assert "[repeat::" not in inbox(vault)


@pytest.mark.parametrize("where, reason", [
    ("deleted", "no longer there"), ("archived", "archived"), ("moved", "Work"), ("project", "project")])
def test_a_task_that_is_gone_is_not_made_again(client, vault, where, reason):
    if where == "archived":
        (vault / "Archive").mkdir()
        (vault / "Archive" / "Inbox.md").write_text(f"# Inbox\n\n## Tasks\n{LINE.replace('- [ ]', '- [x]')}\n")
    if where == "moved":
        (vault / "Work.md").write_text(f"# Work\n\n## Tasks\n{LINE}\n")
    if where == "project":
        (vault / "Inbox.md").unlink()
    else:
        note(vault, f"{LINE}\n  - use the can\n", "")
    before = inbox(vault) if (vault / "Inbox.md").exists() else None
    result = client.post("/api/changes", json=edit(priority=1))
    assert (result.status_code, result.json()["state"]) == (409, "gone")
    assert reason in result.json()["detail"]
    assert (inbox(vault) if (vault / "Inbox.md").exists() else None) == before


def test_an_edit_needs_the_copy_it_was_made_on(client, vault):
    assert client.post("/api/changes", json={**edit(priority=1), "base": None}).status_code == 422
    assert inbox(vault) == INBOX


def test_an_edit_of_a_subtask_leaves_it_under_its_parent(client, vault):
    note(vault, "  - use the can\n", "  - use the can\n  - [ ] Fill the can ^sub001\n")
    seen = {"title": "Fill the can", "priority": 4, "due_date": None, "labels": [], "comments": []}
    sent = client.post("/api/changes", json=edit(task_id="sub001", base=seen, title="Fill both cans"))
    assert sent.status_code == 200
    assert "  - use the can\n  - [ ] Fill both cans ^sub001\n" in inbox(vault)


def test_a_label_added_on_the_device_leaves_the_notes_labels_in_their_order(client, vault):
    note(vault, "#home", "#zebra #home")
    client.post("/api/changes", json=edit(labels=["home", "weekly"]))
    assert "Water the plants #zebra #home #weekly [" in inbox(vault)
