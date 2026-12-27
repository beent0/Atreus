"""A subtask and a move kept on a device, applied to the note once (#333, slice 5)."""
import pytest

from backend import activity_db, task_service, vault_parser

BASE = {"title": "Water the plants", "priority": 4, "due_date": None, "due_time": None, "deadline": None,
        "is_deadline": False, "recurring": None, "duration": None, "labels": [], "comments": [],
        "completed": False, "section": "Default"}
INBOX = "# Inbox\n\n## Tasks\n- [ ] Water the plants ^plant1\n  - use the can\n  - [ ] Fill the can ^can1\n- [ ] Sweep ^sweep1\n"
HEALTH = "# Health\n\n## Tasks\n\n## Garden\n- [ ] Dig ^dig1\n"


@pytest.fixture(autouse=True)
def notes(vault):
    (vault / "Inbox.md").write_text(INBOX)
    (vault / "Health.md").write_text(HEALTH)


def read(vault, name="Inbox"):
    return (vault / f"{name}.md").read_text()


def note(vault, old, new, name="Inbox"):
    """As typed in Obsidian."""
    (vault / f"{name}.md").write_text(read(vault, name).replace(old, new))


def subtask(client, change_id="change-0000000001", parent="plant1", new_id="new1", **values):
    return client.post("/api/changes", json={
        "change_id": change_id, "kind": "subtask", "task": {"id": new_id, "project": "Inbox"}, "parent": parent,
        "base": BASE, "values": {"title": "Buy a hose", **values}, "day": "2026-03-04"})


def move(client, project="Health", section="Garden", change_id="change-0000000001", task_id="plant1",
         source="Inbox", **base):
    return client.post("/api/changes", json={
        "change_id": change_id, "kind": "move", "task": {"id": task_id, "project": source},
        "to": {"project": project, "section": section}, "base": {**BASE, **base}, "day": "2026-03-04"})


def actions():
    return [entry["action"] for entry in activity_db.get_activity_log()]


# ----------------- SUBTASKS -----------------
def test_a_subtask_goes_under_its_task_once(client, vault):
    first = subtask(client, priority=1, comments=["green"]).json()
    assert (first["task"]["id"], first["task"]["parent_id"]) == ("new1", "plant1")
    after = read(vault)
    assert "  - [ ] Fill the can ^can1\n  - [ ] Buy a hose [priority:: 1] ^new1\n" in after
    assert "- green\n" in after
    assert subtask(client, priority=1, comments=["green"]).json() == first
    assert read(vault) == after
    assert actions() == ["created"]


def test_a_subtask_whose_id_is_taken_gets_another(client, vault):
    result = subtask(client, new_id="sweep1").json()
    assert result["task"]["id"] != "sweep1"
    assert read(vault).count("^sweep1") == 1
    assert f"  - [ ] Buy a hose ^{result['task']['id']}\n" in read(vault)


def test_a_subtask_the_form_had_sent_without_an_answer_is_not_made_twice(client, vault):
    client.post("/api/tasks/Inbox/plant1/subtasks", json={
        "id": "new1", "title": "Buy a hose", "completed": False, "priority": 4, "project": "Inbox"})
    before = read(vault)
    assert subtask(client).json()["task"]["id"] == "new1"
    assert read(vault) == before


@pytest.mark.parametrize("old, new, state", [("- [ ] Water", "- [x] Water", "completed"),
                                             (INBOX, "# Inbox\n", "gone")])
def test_a_subtask_of_a_task_completed_or_gone_is_asked_about(client, vault, old, new, state):
    note(vault, old, new)
    before = read(vault)
    answer = subtask(client)
    assert (answer.status_code, answer.json()["state"]) == (409, state)
    assert read(vault) == before


def test_a_subtask_cut_off_after_its_write_is_not_made_twice(client, vault, monkeypatch):
    with monkeypatch.context() as broken:
        broken.setattr(task_service, "_log", lambda *_: 1 / 0)
        assert subtask(client).status_code == 500
    assert read(vault).count("Buy a hose") == 1
    assert subtask(client).json()["task"]["id"] == "new1"
    assert read(vault).count("Buy a hose") == 1


# ----------------- MOVES -----------------
def test_a_move_takes_the_subtasks_and_notes_along_once(client, vault):
    first = move(client).json()
    assert (first["task"]["project"], first["task"]["section"]) == ("Health", "Garden")
    assert first["ids"] == {"plant1": "plant1", "can1": "can1"}
    after = read(vault), read(vault, "Health")
    assert "Water" not in after[0] and "can1" not in after[0]
    assert "- [ ] Water the plants [section:: Garden] ^plant1\n  - use the can\n  - [ ] Fill the can ^can1\n" in after[1]
    assert move(client).json() == first
    assert (read(vault), read(vault, "Health")) == after
    assert actions() == ["edited"]


def test_a_move_keeps_what_the_note_says_of_the_task(client, vault):
    note(vault, "Water the plants", "Water all the plants [priority:: 1]")
    assert move(client).status_code == 200
    assert "- [ ] Water all the plants [priority:: 1] [section:: Garden] ^plant1\n" in read(vault, "Health")


def test_ids_the_other_note_uses_are_renewed_and_the_answer_says_so(client, vault):
    note(vault, "^dig1", "^dig1\n- [ ] Other ^plant1\n- [ ] Third ^can1", "Health")
    result = move(client).json()
    new, child = result["ids"]["plant1"], result["ids"]["can1"]
    assert result["task"]["id"] == new and new != "plant1" and child != "can1"
    assert f"Water the plants [section:: Garden] ^{new}\n" in read(vault, "Health")
    assert f"Fill the can ^{child}\n" in read(vault, "Health")
    assert "- [ ] Other ^plant1\n" in read(vault, "Health")


def test_a_move_to_a_section_of_the_same_note(client, vault):
    result = move(client, project="Health", source="Health", task_id="dig1", section="Default",
                  title="Dig").json()
    # The section it was in on the device is not the note's: asked about
    assert result["state"] == "elsewhere" and result["theirs"] == {"section": "Garden"}
    result = move(client, project="Health", source="Health", task_id="dig1", title="Dig",
                  **{"change_id": "change-0000000002"}).json()
    assert result["status"] == "success"  # there already
    client.post("/api/changes", json={
        "change_id": "change-0000000003", "kind": "move", "task": {"id": "dig1", "project": "Health"},
        "to": {"project": "Health", "section": "Default"}, "base": {**BASE, "title": "Dig", "section": "Garden"}})
    text = read(vault, "Health")
    assert text.index("## Tasks") < text.index("Dig ^dig1") < text.index("## Garden")


def test_a_subtask_that_is_moved_leaves_its_task(client, vault):
    result = move(client, task_id="can1", title="Fill the can").json()
    assert result["task"]["parent_id"] is None
    assert "\n- [ ] Fill the can [section:: Garden] ^can1\n" in read(vault, "Health")
    assert "can1" not in read(vault)


@pytest.mark.parametrize("old, new, state", [("- [ ] Water", "- [x] Water", "completed"),
                                             (INBOX, "# Inbox\n", "gone")])
def test_a_move_of_a_task_completed_or_gone_is_asked_about(client, vault, old, new, state):
    note(vault, old, new)
    before = read(vault)
    answer = move(client)
    assert (answer.status_code, answer.json()["state"]) == (409, state)
    assert (read(vault), read(vault, "Health")) == (before, HEALTH)


def test_a_task_already_moved_there_is_left_alone(client, vault):
    """As after a move by hand, or one whose answer was lost."""
    note(vault, INBOX, "# Inbox\n")
    note(vault, "## Garden\n", "## Garden\n- [ ] Water the plants ^plant1\n  - [ ] Fill the can ^can1\n", "Health")
    before = read(vault, "Health")
    result = move(client).json()
    assert result["task"]["project"] == "Health"
    assert result["ids"] == {"plant1": "plant1", "can1": "can1"}
    assert read(vault, "Health") == before


@pytest.mark.parametrize("project, section", [("Gone", "Default"), ("Health", "Gone")])
def test_where_it_was_to_go_is_not_made_again(client, vault, project, section):
    answer = move(client, project=project, section=section)
    assert answer.status_code == 409 and "state" not in answer.json()
    assert "no longer there" in answer.json()["detail"]
    assert read(vault) == INBOX and not (vault / "Gone.md").exists()


def test_a_move_cut_off_after_its_write_is_not_made_twice(client, vault, monkeypatch):
    note(vault, "^dig1", "^dig1\n- [ ] Other ^plant1", "Health")
    with monkeypatch.context() as broken:
        broken.setattr(task_service, "_log", lambda *_: 1 / 0)
        assert move(client).status_code == 500
    after = read(vault, "Health")
    result = move(client).json()
    assert result["ids"]["plant1"] == result["task"]["id"] != "plant1"
    assert result["ids"]["can1"] == "can1"
    assert read(vault, "Health") == after and after.count("Water the plants") == 1


def test_a_move_that_could_not_be_written_is_made_when_sent_again(client, vault, monkeypatch):
    with monkeypatch.context() as broken:
        broken.setattr(vault_parser, "_write_move", lambda *_: 1 / 0)
        assert move(client).status_code == 500
    assert move(client).status_code == 200
    assert read(vault, "Health").count("Water the plants") == 1


@pytest.mark.parametrize("fields", [{"kind": "subtask", "values": {"title": "x"}}, {"kind": "move"},
                                    {"kind": "subtask", "parent": "plant1"}])
def test_a_change_without_what_it_needs_is_refused(client, vault, fields):
    answer = client.post("/api/changes", json={"change_id": "change-0000000001", "base": BASE,
                                               "task": {"id": "plant1", "project": "Inbox"}, **fields})
    assert answer.status_code == 422
    assert read(vault) == INBOX


def test_an_unsafe_project_is_not_moved_to(client, vault):
    assert move(client, project="../out").status_code == 400
    assert read(vault) == INBOX
