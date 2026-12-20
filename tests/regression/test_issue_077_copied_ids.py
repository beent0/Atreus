"""#77: copied task lines shared an ID, so only the first could be changed."""
from backend import vault_parser


def test_a_copy_in_the_same_note_gets_its_own_id(vault):
    inbox = vault / "Inbox.md"
    inbox.write_text("## Tasks\n- [ ] Run ^task01\n  - see ^task01\n- [ ] Run ^task01\n", encoding="utf-8")

    first, second = vault_parser.get_all_tasks()

    assert first["id"] == "task01" != second["id"]
    assert inbox.read_text(encoding="utf-8") == (
        f"## Tasks\n- [ ] Run ^task01\n  - see ^task01\n- [ ] Run ^{second['id']}\n")


def test_editing_a_copy_in_another_note_leaves_the_original(client, vault):
    for name in ("Inbox", "Inbox (conflicted copy)"):
        (vault / f"{name}.md").write_text("## Tasks\n- [ ] Run ^task01\n", encoding="utf-8")
    original, copy = sorted(client.get("/api/tasks").json(), key=lambda t: len(t["project"]))

    assert original["id"] == "task01" != copy["id"]
    client.post("/api/tasks", json={**copy, "title": "Walk"})

    assert (vault / "Inbox.md").read_text(encoding="utf-8") == "## Tasks\n- [ ] Run ^task01\n"
    assert "Walk" in (vault / "Inbox (conflicted copy).md").read_text(encoding="utf-8")


def test_a_linked_note_keeps_its_ids(vault):
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Run ^task01\n", encoding="utf-8")
    (vault / "Link.md").symlink_to(vault / "Inbox.md")

    ids = [t["id"] for t in vault_parser.get_all_tasks()]

    assert ids == ["task01", "task01"]
