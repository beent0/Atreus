"""Changes kept on a device while the server was away, sent later (#333, slice 2: add)."""
import pytest

from backend import activity_db

INBOX = "# Inbox\n\n## Tasks\n- [ ] Water the plants ^plant1\n"


@pytest.fixture(autouse=True)
def notes(vault):
    (vault / "Inbox.md").write_text(INBOX)
    (vault / "Health.md").write_text("# Health\n\n## Tasks\n\n## Running\n")


def add(change_id="change-0000000001", task_id="k3j9x0qz7mfa", project="Inbox", **values):
    return {"change_id": change_id, "kind": "add", "task": {"id": task_id, "project": project},
            "base": None, "day": "2026-03-04", "values": {"title": "Buy wax", "priority": 4, **values}}


def inbox(vault):
    return (vault / "Inbox.md").read_text()


def test_the_server_says_which_changes_it_takes(client):
    assert client.get("/api/changes").json() == {"version": 1, "kinds": ["add", "edit", "complete", "reopen", "subtask", "move"]}


def test_an_add_writes_the_task_and_answers_with_it(client, vault):
    result = client.post("/api/changes", json=add(due_date="2026-03-05", labels=["shed"], comments=["from the list"]))
    assert result.status_code == 200
    assert result.json()["status"] == "success"
    assert result.json()["task"]["id"] == "k3j9x0qz7mfa"
    assert "- [ ] Buy wax #shed [due:: 2026-03-05] ^k3j9x0qz7mfa\n  - from the list\n" in inbox(vault)
    assert [a["action"] for a in activity_db.get_activity_log()] == ["created"]


def test_the_same_change_sent_again_writes_nothing(client, vault):
    first = client.post("/api/changes", json=add()).json()
    after = inbox(vault).replace("Buy wax", "Buy wax at the shop")  # edited in Obsidian since
    (vault / "Inbox.md").write_text(after)
    assert client.post("/api/changes", json=add()).json() == first
    assert inbox(vault) == after
    (vault / "Inbox.md").write_text(INBOX)  # deleted there: it does not come back
    assert client.post("/api/changes", json=add()).json() == first
    assert inbox(vault) == INBOX


def test_add_never_updates_a_task_that_has_the_id(client, vault):
    result = client.post("/api/changes", json=add(task_id="plant1", title="Something else"))
    new_id = result.json()["task"]["id"]
    assert new_id != "plant1"
    assert "- [ ] Water the plants ^plant1\n" in inbox(vault)
    assert f"- [ ] Something else ^{new_id}\n" in inbox(vault)


def test_an_add_whose_task_already_arrived_by_the_form_is_not_made_twice(client, vault):
    """The online save was not answered, and the form was then kept on the device."""
    client.post("/api/tasks", json={"id": "k3j9x0qz7mfa", "title": "Buy wax", "completed": False,
                                    "priority": 4, "project": "Inbox"})
    before = inbox(vault)
    assert client.post("/api/changes", json=add()).json()["task"]["id"] == "k3j9x0qz7mfa"
    assert inbox(vault) == before


@pytest.mark.parametrize("written", [True, False])
def test_a_change_cut_off_halfway_is_made_once(client, vault, written):
    """The server stopped after noting that it had started, before or after writing the note."""
    client.post("/api/changes", json=add())
    if not written:
        (vault / "Inbox.md").write_text(INBOX)
    with activity_db.get_db() as db:
        db.execute("UPDATE applied_changes SET state = 'started'")
    assert client.post("/api/changes", json=add()).status_code == 200
    assert inbox(vault).count("Buy wax") == 1


def test_a_note_that_cannot_be_written_leaves_the_change_to_be_sent_again(client, vault):
    (vault / "Inbox.md").chmod(0o444)
    assert client.post("/api/changes", json=add()).status_code == 500
    (vault / "Inbox.md").chmod(0o644)
    assert client.post("/api/changes", json=add()).status_code == 200
    assert inbox(vault).count("Buy wax") == 1


@pytest.mark.parametrize("project, section, reason", [
    ("Gone", "Default", "project"), ("Health", "Cycling", "section")])
def test_what_is_gone_is_not_made_again(client, vault, project, section, reason):
    result = client.post("/api/changes", json=add(project=project, section=section))
    assert result.status_code == 409
    assert reason in result.json()["detail"]
    assert not (vault / "Gone.md").exists()
    assert "Cycling" not in (vault / "Health.md").read_text()


def test_an_add_goes_under_its_section(client, vault):
    client.post("/api/changes", json=add(project="Health", section="Running"))
    assert "## Running\n\n- [ ] Buy wax [section:: Running] ^k3j9x0qz7mfa" in (vault / "Health.md").read_text()


@pytest.mark.parametrize("change", [
    add(change_id="short"), add(task_id="no spaces here"), add(title="  "), add(project="../Out"),
    {**add(), "kind": "delete"}])
def test_what_cannot_be_applied_is_refused(client, vault, change):
    assert client.post("/api/changes", json=change).status_code in (400, 422)
    assert inbox(vault) == INBOX
