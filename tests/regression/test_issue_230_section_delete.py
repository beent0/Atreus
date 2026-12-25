"""Deleting a section removes what the app shows in it, and nothing past a `#` heading (#230)."""
import pytest

from backend import vault_parser as vp


def delete(vault, text, name="Gym"):
    """Deletes a section, and checks that it took exactly the tasks the app listed in it."""
    path = vault / "Inbox.md"
    path.write_text(text)
    before = vp.get_all_tasks()
    assert vp.delete_section("Inbox", name)
    left = [t["id"] for t in vp.get_all_tasks()]
    assert left == [t["id"] for t in before if t["section"] != name]
    return path.read_text()


@pytest.mark.parametrize("level", ["##", "###"])
@pytest.mark.parametrize("heading", ["# Reference", "#", "#\tReference"])
def test_an_h1_ends_the_section(vault, level, heading):
    rest = f"{heading}\nLocker code: 4417\n- [ ] Renew the card ^card01\n\n## Later\n- [ ] Read ^read01\n"
    text = f"# Inbox\n\n{level} Gym\nprose\n- [ ] Lift ^lift01\n  - note\n\n{rest}"
    assert delete(vault, text) == f"# Inbox\n\n{rest}"


def test_a_tag_or_a_fenced_line_is_not_an_h1(vault):
    text = "## Gym\n#fitness\n```\n# comment\n```\n- [ ] Lift ^lift01\n## Later\n"
    assert delete(vault, text) == "## Later\n"


def test_an_h2_leaves_its_h3_sections(vault):
    rest = "### Legs\n- [ ] Squat ^squat1\n"
    assert delete(vault, f"## Gym\n- [ ] Lift ^lift01\n#### Warm up\n- [ ] Row ^row001\n{rest}") == rest


def test_tasks_under_an_h1_are_in_default(vault):
    path = vault / "Inbox.md"
    text = "## Gym\n- [ ] Lift ^lift01\n\n# Reference\n- [ ] Renew ^card01\n"
    path.write_text(text)
    task = next(t for t in vp.get_all_tasks() if t["id"] == "card01")
    assert task["section"] == "Default"

    vp.save_task({**task, "title": "Renew it"})
    assert path.read_text() == text.replace("Renew", "Renew it")

    vp.save_task({**task, "section": "Gym"})
    gym, reference = path.read_text().split("# Reference")
    assert "^card01" in gym and "^card01" not in reference


def test_a_new_task_goes_above_an_h1(vault):
    (vault / "Inbox.md").write_text("## Gym\n# Reference\ntext\n")
    vp.add_task_to_file({"id": "new001", "title": "New", "project": "Inbox", "section": "Gym"})
    gym, reference = (vault / "Inbox.md").read_text().split("# Reference")
    assert "^new001" in gym and reference == "\ntext\n"


def test_a_task_shown_in_another_section_is_kept(vault):
    text = ("## Tasks\n- [ ] Run ^run001\n## Gym\n  - [ ] Read [section:: Later] ^read01\n"
            "    - note\n    - [ ] Chapter 1 ^chap01\n- [ ] Lift ^lift01\nprose\n## Later\n")
    # Unindented, or it would become a subtask of Run
    assert delete(vault, text) == ("## Tasks\n- [ ] Run ^run001\n- [ ] Read [section:: Later] ^read01\n"
                                   "  - note\n  - [ ] Chapter 1 ^chap01\n## Later\n")


def test_a_task_shown_in_the_section_from_elsewhere_goes_too(vault):
    text = ("## Tasks\n- [ ] Lift [section:: Gym] ^lift01\n  - note\n- [ ] Run ^run001\n"
            "  - [ ] Shoes [section:: Gym] ^shoe01\n## Gym\n")
    assert delete(vault, text) == "## Tasks\n- [ ] Run ^run001\n  - [ ] Shoes [section:: Gym] ^shoe01\n"


def test_text_under_a_later_heading_of_the_name_stays(vault):
    text = ("# Monday\n## Notes\nMonday prose\n- [ ] A ^aaa001\n"
            "# Tuesday\n## Notes\nTuesday prose, door code 4417\n- [ ] B ^bbb001\n  - note\n")
    assert delete(vault, text, "Notes") == "# Monday\n# Tuesday\n## Notes\nTuesday prose, door code 4417\n"


def test_a_later_heading_left_empty_goes(vault):
    text = ("## Gym\n- [ ] Lift ^lift01\n# Reference\ntext\n- [ ] Run ^run001\n### Gym\n\n"
            "  - [ ] Read [section:: Later] ^read01\n- [ ] Row ^row001\n\n## Later\n")
    assert delete(vault, text) == ("# Reference\ntext\n- [ ] Run ^run001\n"
                                   "- [ ] Read [section:: Later] ^read01\n## Later\n")


def test_a_kept_task_keeps_its_line_endings(vault):
    path = vault / "Inbox.md"
    path.write_bytes(b"# Inbox\n## Gym\n  - [ ] Read [section:: Later] ^read01\r\n    - note\r\n## Later\n")
    vp.delete_section("Inbox", "Gym")
    assert path.read_bytes() == b"# Inbox\n- [ ] Read [section:: Later] ^read01\r\n  - note\r\n## Later\n"


@pytest.mark.parametrize("heading", ["##\tLater", "###\tLater", "##", "###"])
def test_a_tab_or_nothing_after_the_marks_is_a_heading_too(vault, heading):
    rest = f"{heading}\ntext\n- [ ] Read ^read01\n"
    assert delete(vault, f"## Gym\n- [ ] Lift ^lift01\n{rest}") == rest


def test_a_heading_written_with_a_tab_is_found_by_every_operation(vault):
    path = vault / "Inbox.md"
    path.write_text("###\tGym\n- [ ] Lift ^lift01\n")
    assert vp.get_project_sections("Inbox") == ["Gym"]
    assert not vp.create_section("Inbox", "gym")
    vp.add_task_to_file({"id": "new001", "title": "New", "project": "Inbox", "section": "Gym"})
    assert path.read_text().count("Gym\n") == 1
    assert vp.rename_section("Inbox", "Gym", "Strength")
    assert path.read_text().startswith("### Strength\n")


def test_default_leaves_tasks_without_a_heading(vault):
    path = vault / "Inbox.md"
    path.write_text("- [ ] Run ^run001\n## Default\n- [ ] Lift ^lift01\n# Reference\n- [ ] Renew ^card01\n")
    vp.delete_section("Inbox", "Default")
    assert path.read_text() == "- [ ] Run ^run001\n# Reference\n- [ ] Renew ^card01\n"


def test_renaming_moving_and_archiving_leave_an_h1_alone(vault):
    path = vault / "Inbox.md"
    rest = "# Reference\ntext\n- [ ] Renew ^card01\n"
    path.write_text(f"## Gym\n- [ ] Lift ^lift01\n  - note\n{rest}")

    vp.rename_section("Inbox", "Gym", "Strength")
    assert path.read_text() == f"## Strength\n- [ ] Lift ^lift01\n  - note\n{rest}"

    task = next(t for t in vp.get_all_tasks() if t["id"] == "lift01")
    vp.save_task({**task, "project": "Work"}, old_project="Inbox")
    assert path.read_text() == f"## Strength\n{rest}"

    vp.archive_task("Inbox", "card01")
    assert path.read_text() == "## Strength\n# Reference\ntext\n"


def test_a_kept_task_under_a_heading_that_stays_keeps_its_indentation(vault):
    rest = "## Gym\nprose\n  - [ ] Read [section:: Later] ^read01\n    - note\n"
    assert delete(vault, f"## Gym\n- [ ] Lift ^lift01\n# Reference\n{rest}") == f"# Reference\n{rest}"


@pytest.mark.parametrize("name", ["", "%20"])
def test_a_blank_section_cannot_be_deleted(client, vault, name):
    text = "##\ntext\n- [ ] Run ^run001\n"
    (vault / "Inbox.md").write_text(text)
    assert client.delete(f"/api/projects/Inbox/sections/{name}").status_code == 400
    assert (vault / "Inbox.md").read_text() == text


@pytest.mark.parametrize("old, new", [("", "Gym"), (" ", "Gym"), ("Later", ""), ("Later", " \n")])
def test_a_section_is_not_renamed_from_or_to_blank(client, vault, old, new):
    text = "##\ntext\n## Later\n- [ ] Run ^run001\n"
    (vault / "Inbox.md").write_text(text)
    answer = client.put("/api/projects/Inbox/sections", json={"old_name": old, "new_name": new})
    assert answer.status_code == 400
    assert (vault / "Inbox.md").read_text() == text
