"""What is deleted can be brought back: backend/deleted.py."""
import pytest
from two_places import Place, Sync

from backend import activity_db, deleted, vault_parser

INBOX = """# Inbox

## Tasks
- [ ] Milk [due:: 2027-01-05] ^milk01
  - two litres
  - [ ] Oat ^oat001
- [ ] Ana ^ana001

## Shop
Opens at nine.

- [ ] Wax ^wax001
- [ ] Skis ^skis01
"""


@pytest.fixture
def note(vault):
    (vault / "Inbox.md").write_text(INBOX)
    return vault / "Inbox.md"


def tasks(note):
    return {line.strip() for line in note.read_text().splitlines() if line.strip()}


def only(client):
    listed = client.get("/api/deleted").json()
    assert len(listed) == 1, listed
    return listed[0]


def bring_back(client, number=None):
    number = number or only(client)["number"]
    return client.post(f"/api/deleted/{number}/bring-back")


def test_a_task_comes_back_with_all_that_was_under_it(client, note):
    client.delete("/api/tasks/Inbox/milk01")
    assert "milk01" not in note.read_text()
    entry = only(client)
    assert (entry["kind"], entry["title"], entry["project"], entry["count"]) == ("task", "Milk", "Inbox", 2)
    assert bring_back(client).status_code == 200
    assert tasks(note) == tasks_of(INBOX)
    assert "- [ ] Milk [due:: 2027-01-05] ^milk01\n  - two litres\n  - [ ] Oat ^oat001\n" in note.read_text()
    assert client.get("/api/deleted").json() == []
    assert client.get("/api/activity").json()[0]["action"] == "brought_back"


def tasks_of(text):
    return {line.strip() for line in text.splitlines() if line.strip()}


def test_a_subtask_comes_back_under_its_task(client, note):
    client.delete("/api/tasks/Inbox/oat001")
    bring_back(client)
    assert note.read_text() == INBOX


def test_a_subtask_whose_task_is_gone_comes_back_by_itself(client, note):
    client.delete("/api/tasks/Inbox/oat001")
    client.delete("/api/tasks/Inbox/milk01")
    milk, oat = client.get("/api/deleted").json()
    bring_back(client, oat["number"])
    assert "\n- [ ] Oat ^oat001\n" in note.read_text()
    bring_back(client, milk["number"])
    assert note.read_text().count("^oat001") == 1 and "^milk01" in note.read_text()


def test_a_section_comes_back_with_its_text(client, note):
    client.delete("/api/projects/Inbox/sections/Shop")
    assert "Opens" not in note.read_text()
    assert (only(client)["kind"], only(client)["count"]) == ("section", 2)
    bring_back(client)
    assert note.read_text().split() == INBOX.split()


def test_a_project_comes_back_as_it_was(client, vault):
    text = INBOX.replace("# Inbox", "# Trip") + "- [ ] typed by hand\n"
    (vault / "Home").mkdir()
    (vault / "Home/Trip.md").write_text(text)
    client.delete("/api/projects", params={"name": "Home/Trip"})
    assert not (vault / "Home/Trip.md").exists()
    assert only(client)["count"] == 6
    bring_back(client)
    assert (vault / "Home/Trip.md").read_text().startswith(text.rstrip())


def test_a_project_made_again_meanwhile_gets_its_tasks(client, vault):
    (vault / "Trip.md").write_text(INBOX)
    client.delete("/api/projects", params={"name": "Trip"})
    (vault / "Trip.md").write_text("## Tasks\n- [ ] New ^milk01\n")
    bring_back(client)
    text = (vault / "Trip.md").read_text()
    assert "- [ ] New ^milk01" in text and "## Shop" in text
    assert [text.count(title) for title in ("Milk", "Oat", "Ana", "Wax", "Skis")] == [1] * 5


def test_an_empty_project_is_not_listed(client, vault):
    client.post("/api/projects", json={"name": "Trip"})
    client.delete("/api/projects", params={"name": "Trip"})
    assert client.get("/api/deleted").json() == []


def test_a_delete_that_was_not_written_is_not_listed(client, note, monkeypatch):
    def full(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(vault_parser, "write_note", full)
    assert client.delete("/api/tasks/Inbox/ana001").status_code == 500
    assert client.get("/api/deleted").json() == []


def test_completing_and_moving_are_no_deletes(client, note):
    client.post("/api/tasks/Inbox/ana001/archive")
    task = next(t for t in client.get("/api/tasks").json() if t["id"] == "wax001")
    client.post("/api/tasks", json={**task, "project": "Work", "loaded_from": "Inbox"})
    assert client.get("/api/deleted").json() == []


def test_it_is_kept_for_thirty_days(client, note):
    client.delete("/api/tasks/Inbox/ana001")
    with activity_db.get_db() as db:
        db.execute("UPDATE deleted SET at = datetime('now', '-29 days')")
    number = only(client)["number"]
    with activity_db.get_db() as db:
        db.execute("UPDATE deleted SET at = datetime('now', '-31 days')")
    assert client.get("/api/deleted").json() == []
    client.delete("/api/tasks/Inbox/wax001")
    assert bring_back(client, number).status_code == 404


def test_the_list_can_be_emptied(client, note):
    client.delete("/api/tasks/Inbox/ana001")
    client.delete("/api/deleted")
    assert client.get("/api/deleted").json() == []


def test_another_vault_has_its_own_list(client, note, tmp_path, monkeypatch):
    client.delete("/api/tasks/Inbox/ana001")
    (tmp_path / "other").mkdir()
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(tmp_path / "other"))
    assert client.get("/api/deleted").json() == []


# ----------------- Between a phone and its server -----------------

@pytest.fixture
def both(tmp_path):
    phone, server = Place(tmp_path / "phone"), Place(tmp_path / "server")
    phone.write("Inbox.md", INBOX)
    sync = Sync(phone, server)
    sync.until_same()
    return phone, server, sync


def listed(place):
    with place:
        return deleted.listed()


@pytest.mark.parametrize("where", ["phone", "server"])
@pytest.mark.parametrize("back", ["phone", "server"])
def test_a_delete_can_be_undone_on_either_side_after_it_reached_the_other(both, where, back):
    phone, server, sync = both
    places = {"phone": phone, "server": server}
    with places[where]:
        vault_parser.delete_task("Inbox", "milk01")
    sync.until_same()
    assert "milk01" not in server.notes()["Inbox.md"] + phone.notes()["Inbox.md"]
    for place in (phone, server):
        assert [(entry["title"], entry["count"]) for entry in listed(place)] == [("Milk", 2)]
    with places[back]:
        deleted.bring_back(deleted.listed()[0]["number"])
    sync.until_same()
    assert tasks_of(phone.notes()["Inbox.md"]) == tasks_of(INBOX)
    assert listed(phone) == listed(server) == []


def test_what_was_deleted_in_obsidian_is_kept_on_the_phone(both):
    phone, server, sync = both
    server.write("Inbox.md", INBOX.replace("- [ ] Ana ^ana001\n", ""))
    sync.until_same()
    assert [entry["title"] for entry in listed(phone)] == ["Ana"]


def test_a_task_that_the_other_side_moved_is_not_listed(both):
    phone, server, sync = both
    with phone:
        vault_parser.archive_task("Inbox", "milk01")
    server.write("Inbox.md", INBOX.replace("- [ ] Wax ^wax001\n", ""))
    server.write("Work.md", "## Tasks\n- [ ] Wax ^wax001\n")
    sync.until_same()
    assert listed(phone) == listed(server) == []


def test_a_subtask_moved_out_before_its_task_was_deleted_is_not_doubled(both):
    phone, server, sync = both
    server.write("Inbox.md", INBOX.replace("- [ ] Milk [due:: 2027-01-05] ^milk01\n  - two litres\n  - [ ] Oat ^oat001\n",
                                           "- [ ] Oat ^oat001\n"))
    sync.until_same()
    with phone:
        entry, = deleted.listed()
        assert entry["count"] == 1
        deleted.bring_back(entry["number"])
    sync.until_same()
    notes = server.notes()["Inbox.md"]
    assert notes.count("^oat001") == notes.count("^milk01") == notes.count("two litres") == 1
