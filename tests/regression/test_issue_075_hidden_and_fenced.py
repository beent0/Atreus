"""#75: hidden folders were read as projects, and lines in code blocks as tasks."""
import pytest

from backend import vault_parser

CODE = "```md\n## Not a section\n- [ ] Sample [repeat:: every day]\n```\n"


def test_hidden_folders_are_not_projects(client, vault):
    for path in (".trash/Old.md", "Uni/.hidden/Note.md", ".draft.md"):
        (vault / path).parent.mkdir(parents=True, exist_ok=True)
        (vault / path).write_text("- [ ] Gone\n", encoding="utf-8")
        (vault / "Archive" / path).parent.mkdir(parents=True, exist_ok=True)
        (vault / "Archive" / path).write_text("- [x] Gone\n", encoding="utf-8")

    assert client.get("/api/tasks").json() == []
    assert client.get("/api/projects").json() == []
    assert client.get("/api/archive").json() == []
    assert (vault / ".trash/Old.md").read_text(encoding="utf-8") == "- [ ] Gone\n"


def test_a_project_cannot_be_made_hidden(client, vault):
    assert client.post("/api/projects", json={"name": "Uni/.notes"}).status_code == 400


@pytest.mark.parametrize("fence", ["```", "~~~~", "  ```"])
def test_a_code_block_is_not_read_or_changed(vault, fence):
    text = f"# Inbox\n\n{fence}\n## Not a section\n- [ ] Sample\n{fence}\n"
    (vault / "Inbox.md").write_text(text, encoding="utf-8")

    assert vault_parser.get_all_tasks() == []
    assert vault_parser.get_project_sections("Inbox") == ["Default"]
    assert (vault / "Inbox.md").read_text(encoding="utf-8") == text


def test_an_unclosed_fence_hides_no_tasks(vault):
    (vault / "Inbox.md").write_text("```\n- [ ] Run ^task01\n", encoding="utf-8")

    assert [t["title"] for t in vault_parser.get_all_tasks()] == ["Run"]


STRAY = "## Tasks\n- [ ] one ^one\n  ```\n  pasted log\n- [ ] two ^two\n- [ ] three ^three\n\n"
SAMPLE = "```\n- [ ] sample\n```\n- [ ] four ^four\n"


def test_a_fence_in_a_list_item_ends_with_the_item(vault):
    (vault / "Inbox.md").write_text(STRAY + SAMPLE, encoding="utf-8")

    assert [t["title"] for t in vault_parser.get_all_tasks()] == ["one", "two", "three", "four"]
    assert (vault / "Inbox.md").read_text(encoding="utf-8") == STRAY + SAMPLE

    vault_parser.delete_task("Inbox", "one")
    assert (vault / "Inbox.md").read_text(encoding="utf-8") == "## Tasks\n" + STRAY.split("pasted log\n")[1] + SAMPLE


def test_section_changes_leave_code_blocks_alone(vault, make_task):
    inbox = vault / "Inbox.md"
    inbox.write_text(f"## Real\n{CODE}- [ ] Run ^task01\n## Next\n", encoding="utf-8")

    vault_parser.create_section("Inbox", "Not a section")
    vault_parser.delete_section("Inbox", "Not a section")
    assert inbox.read_text(encoding="utf-8") == f"## Real\n{CODE}- [ ] Run ^task01\n## Next\n\n"

    vault_parser.delete_section("Inbox", "Real")
    assert inbox.read_text(encoding="utf-8") == "## Next\n\n"


@pytest.mark.parametrize("comments", [[], ["new note"]])
def test_a_code_block_under_a_task_survives_edits_and_moves(vault, comments):
    block = "  ```sh\n  - [ ] sample\n   indented more\n  ```\n"
    (vault / "Inbox.md").write_text(f"## Tasks\n- [ ] Run ^task01\n{block}- [ ] Other ^task02\n", encoding="utf-8")
    task = vault_parser.get_all_tasks()[0]
    assert task["comments"] == []

    vault_parser.save_task({**task, "comments": comments})
    assert block in (vault / "Inbox.md").read_text(encoding="utf-8")

    vault_parser.save_task({**task, "comments": comments, "project": "Work"}, old_project="Inbox")
    assert block in (vault / "Work.md").read_text(encoding="utf-8")
    assert "sample" not in (vault / "Inbox.md").read_text(encoding="utf-8")


def test_the_next_occurrence_copies_a_code_block_as_it_is(vault):
    block = "  ```\n  - [x] sample [repeat:: every day] ^abc\n  ```\n"
    (vault / "Inbox.md").write_text(f"## Tasks\n- [ ] Run [repeat:: every day] ^task01\n{block}", encoding="utf-8")

    vault_parser.set_completed("task01", True)

    assert (vault / "Inbox.md").read_text(encoding="utf-8").count(block) == 2


def test_a_template_keeps_code_blocks(client, app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("```\n- [x] sample ^abc\n```\n", encoding="utf-8")

    client.post("/api/templates/export", json={"project_name": "Inbox"})

    template = app_dirs.root / "templates" / "Inbox_template.md"
    assert template.read_text(encoding="utf-8") == "```\n- [x] sample ^abc\n```\n"
