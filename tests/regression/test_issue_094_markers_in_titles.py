"""Markers are read from the metadata at the end of a line, not from the title (#94)."""
import pytest

from backend import vault_parser as vp

PLAIN = {"priority": 4, "due_date": None, "deadline": None, "is_deadline": False,
         "recurring": None, "completion_date": None}


def read(vault, line):
    (vault / "Inbox.md").write_text(f"{line} ^task01\n")
    [task] = vp.get_all_tasks()
    return task


@pytest.mark.parametrize("title", [
    "Buy ⭐ stickers", "Paint the 🔺 sign", "Press 🔁 button now", "Ship the ✅ 2026-01-01 report",
    "Test the 🚨 alarm", "Read 📅 2026-01-01 entry", "Explain [due:: x] syntax",
])
@pytest.mark.parametrize("fields", [{}, {"due_date": "2026-06-01", "priority": 1, "recurring": "every week"}])
def test_a_marker_in_the_title_stays_there(vault, make_task, title, fields):
    vp.save_task(make_task(title=title, **fields))
    [task] = vp.get_all_tasks()
    expected = {**PLAIN, **fields, "title": title}
    assert {key: task[key] for key in expected} == expected


@pytest.mark.parametrize("line, fields", [
    ("- [ ] Run ⭐ #gym 📅 2026-03-04", {"title": "Run", "priority": 2, "due_date": "2026-03-04"}),
    ("- [ ] Run 📅 2026-03-04 #gym 🔺", {"title": "Run", "priority": 1, "due_date": "2026-03-04"}),
    ("- [ ] Run ⭐️", {"priority": 2}),
    ("- [ ] Run 🚨", {"is_deadline": True}),
    ("- [ ] Run 🔁 daily", {"title": "Run", "recurring": "daily"}),
    # Markers of the Obsidian Tasks plugin that the app keeps as text must not hide those before them.
    ("- [ ] Run 📅 2026-03-04 ➕ 2026-03-01 ⏫", {"due_date": "2026-03-04", "title": "Run ➕ 2026-03-01 ⏫"}),
    ("- [ ] Run 📅 2026-03-04 [scheduled:: 2026-03-02]", {"due_date": "2026-03-04"}),
])
def test_metadata_at_the_end_is_still_read(vault, line, fields):
    task = read(vault, line)
    assert {key: task[key] for key in fields} == fields


def test_issue_number_in_a_title_is_left_alone(vault):
    assert read(vault, "- [ ] Fix issue#5")["title"] == "Fix issue#5"


def test_completing_a_recurring_parent_leaves_a_marker_in_a_subtask_title(vault):
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Clean 📅 2026-03-04 🔁 every week ^parent\n"
                                    "  - [ ] Press 🔁 button 📅 2026-03-04 ^child1\n")
    vp.set_completed("parent", True)
    assert (vault / "Inbox.md").read_text().count("Press 🔁 button") == 2
