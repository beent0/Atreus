"""#70: an empty section wrote an empty "## " heading and filed the task under it."""
import pytest

from backend import vault_parser
from backend.routes import assistant


def lines(vault, project):
    return (vault / f"{project}.md").read_text(encoding="utf-8").splitlines()


def blank_headings(vault, project):
    return [line for line in lines(vault, project) if line.startswith("##") and not line.strip("# ")]


def heading_of(vault, project, task_id):
    heading = None
    for line in lines(vault, project):
        if line.startswith("## "):
            heading = line
        elif line.endswith(f"^{task_id}"):
            return heading


def test_moving_to_another_project_with_an_empty_section_writes_no_blank_heading(vault, make_task):
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Run ^task01\n")
    (vault / "Work.md").write_text("## Later\n")

    vault_parser.save_task(make_task(project="Work", section=""), old_project="Inbox")

    assert blank_headings(vault, "Work") == []
    assert heading_of(vault, "Work", "task01") == "## Tasks"


def test_posting_an_empty_section_files_the_task_under_tasks(client, vault, make_task):
    (vault / "Inbox.md").write_text("## Tasks\n\n## Later\n- [ ] Run ^task01\n")

    response = client.post("/api/tasks", json=make_task(section=""))

    assert response.status_code == 200, response.text
    assert blank_headings(vault, "Inbox") == []
    assert heading_of(vault, "Inbox", "task01") == "## Tasks"


def test_the_assistant_creating_a_task_with_an_empty_section_writes_no_blank_heading(vault):
    assistant.run_assistant_action("CREATE_TASK", {"title": "Stretch", "section": ""})

    assert blank_headings(vault, "Inbox") == []
    assert "[section::" not in (vault / "Inbox.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("section", ["Default", "", "  "])
def test_saving_a_task_under_tasks_as_default_keeps_its_place(vault, make_task, section):
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] A ^aaaaaa\n- [ ] B ^task01\n")

    vault_parser.save_task(make_task(title="B", section=section))

    assert lines(vault, "Inbox") == ["## Tasks", "- [ ] A ^aaaaaa", "- [ ] B ^task01"]


def test_a_blank_heading_reads_as_default_and_is_not_a_section(client, vault):
    text = "## \n- [ ] Run ^task01\n\n## Later\n"
    (vault / "Inbox.md").write_text(text)

    assert [t["section"] for t in client.get("/api/tasks").json()] == ["Default"]
    assert client.get("/api/projects/Inbox/sections").json() == ["Later"]
    assert (vault / "Inbox.md").read_text() == text


def test_a_task_above_any_heading_can_be_moved_into_tasks(vault, make_task):
    (vault / "Inbox.md").write_text("- [ ] Run ^task01\n")

    vault_parser.save_task(make_task(section="Tasks"))

    assert heading_of(vault, "Inbox", "task01") == "## Tasks"
