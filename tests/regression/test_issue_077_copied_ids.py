"""#77: copied task lines shared an ID, so only the first could be changed."""
import threading

import pytest

from backend import vault_parser


def test_a_copy_in_the_same_note_gets_its_own_id(vault):
    inbox = vault / "Inbox.md"
    inbox.write_text("## Tasks\n- [ ] Run ^task01\n  - see ^task01\n- [ ] Run ^task01\n", encoding="utf-8")

    first, second = vault_parser.get_all_tasks()

    assert first["id"] == "task01" != second["id"]
    assert inbox.read_text(encoding="utf-8") == (
        f"## Tasks\n- [ ] Run ^task01\n  - see ^task01\n- [ ] Run ^{second['id']}\n")


NOTE = "## Tasks\n- [ ] Run ^review\n\t- [ ] Sub ^2\n"


def shared(client, vault):
    """Two notes using the same IDs, which Obsidian allows, and their tasks."""
    for name in ("Daily", "Project"):
        (vault / f"{name}.md").write_text(NOTE, encoding="utf-8")
    tasks = client.get("/api/tasks").json()
    return {(t["project"], t["title"]): t for t in tasks}


def read(vault, name):
    return (vault / f"{name}.md").read_text(encoding="utf-8")


def test_the_same_id_in_two_notes_is_left_as_written(client, vault):
    tasks = shared(client, vault)

    assert len({t["id"] for t in tasks.values()}) == 4
    assert tasks["Project", "Sub"]["parent_id"] == tasks["Project", "Run"]["id"]
    assert read(vault, "Daily") == read(vault, "Project") == NOTE


@pytest.mark.parametrize("act", ["edit", "toggle", "delete", "archive"])
def test_a_change_reaches_the_task_in_its_own_note(client, vault, act):
    task = shared(client, vault)["Project", "Run"]
    url = f"/api/tasks/Project/{task['id']}"

    response = {
        "edit": lambda: client.post("/api/tasks", json={**task, "title": "Walk"}),
        "toggle": lambda: client.post(f"/api/tasks/{task['id']}/toggle"),
        "delete": lambda: client.delete(url),
        "archive": lambda: client.post(f"{url}/archive"),
    }[act]()

    assert response.status_code == 200, response.text
    assert read(vault, "Daily") == NOTE
    assert read(vault, "Project") != NOTE
    assert "~" not in read(vault, "Project")


def test_an_edit_from_before_the_id_was_shared_stays_in_its_note(client, vault):
    (vault / "Project.md").write_text(NOTE, encoding="utf-8")
    task = client.get("/api/tasks").json()[0]
    (vault / "Daily.md").write_text(NOTE, encoding="utf-8")

    client.post("/api/tasks", json={**task, "title": "Walk"})

    assert read(vault, "Daily") == NOTE
    assert "Walk ^review" in read(vault, "Project")


def test_moving_into_a_note_that_has_the_id_gives_the_moved_task_a_new_one(client, vault):
    task = shared(client, vault)["Project", "Run"]

    client.post("/api/tasks", json={**task, "project": "Daily"})

    ids = [t["id"] for t in client.get("/api/tasks").json()]
    assert len(ids) == len(set(ids)) == 4
    assert "- [ ] Run ^review\n\t- [ ] Sub ^2" in read(vault, "Daily")


def test_a_linked_note_keeps_its_ids(vault):
    note = "## Tasks\n- [ ] Run ^task01\n"
    (vault / "Inbox.md").write_text(note, encoding="utf-8")
    (vault / "Link.md").symlink_to(vault / "Inbox.md")

    assert len(vault_parser.get_all_tasks()) == 2
    assert (vault / "Inbox.md").read_text(encoding="utf-8") == note


def test_a_move_cannot_happen_in_the_middle_of_a_scan(vault, monkeypatch):
    (vault / "A.md").write_text("- [ ] t ^x1\n", encoding="utf-8")
    (vault / "B.md").write_text("## Tasks\n", encoding="utf-8")
    parse = vault_parser.parse_markdown_file
    movers = []

    def move_after_reading_a(path, name, *args):
        tasks = parse(path, name, *args)
        if name == "A" and not movers:
            task = {**tasks[0], "project": "B"}
            movers.append(threading.Thread(target=vault_parser.save_task, args=(task, "A")))
            movers[0].start()
            movers[0].join(0.2)
        return tasks

    monkeypatch.setattr(vault_parser, "parse_markdown_file", move_after_reading_a)
    seen = vault_parser.get_all_tasks()
    movers[0].join()

    assert [t["project"] for t in seen] == ["A"]
    assert "t ^x1" in (vault / "B.md").read_text(encoding="utf-8")


def test_the_log_names_the_task_of_the_right_note(client, vault):
    for name, title in (("Daily", "Run"), ("Project", "Swim")):
        (vault / f"{name}.md").write_text(f"## Tasks\n- [ ] {title} ^review\n", encoding="utf-8")
    task = next(t for t in client.get("/api/tasks").json() if t["project"] == "Project")

    client.post(f"/api/tasks/Project/{task['id']}/archive")
    (vault / "Archive" / "Daily.md").write_text("## Tasks\n- [x] Run ^review\n", encoding="utf-8")
    client.post("/api/tasks/Project/review/unarchive")

    log = client.get("/api/activity").json()
    assert sorted((e["action"], e["task_title"]) for e in log) == [("completed", "Swim"), ("unarchived", "Swim")]


def test_duplicating_a_task_with_a_shared_id_stays_in_its_note(client, vault):
    block = "  ```\n  - [ ] sample ^abc\n  ```\n"
    for name in ("Daily", "Project"):
        (vault / f"{name}.md").write_text(f"- [ ] Run ^review\n{block}", encoding="utf-8")
    task = next(t for t in client.get("/api/tasks").json() if t["project"] == "Project")

    response = client.post(f"/api/tasks/Project/{task['id']}/duplicate")

    assert response.status_code == 200, response.text
    assert read(vault, "Daily") == f"- [ ] Run ^review\n{block}"
    assert read(vault, "Project").count(block) == 2
