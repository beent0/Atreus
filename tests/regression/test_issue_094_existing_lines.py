"""Lines already in a vault keep their date and priority, whatever surrounds the markers.

A first fix for #94 read markers only from the end of a line and silently dropped these."""
import pytest

from backend import vault_parser as vp


@pytest.mark.parametrize("line", [
    "- [ ] Run 📅 2026-03-04 🔺 🔁 weekly on Monday",
    "- [ ] Run 📅 2026-03-04 🔺 (see notes)",
    "- [ ] Run 📅 2026-03-04 🔺 [[Note]]",
    "- [ ] Run 📅 2026-03-04 🔺.",
    "- [ ] Run 📅 2026-03-04 🔺 [section:: Fix [x]]",
])
@pytest.mark.parametrize("name", ["Inbox.md", "Archive/Inbox.md"])
def test_the_date_and_priority_are_kept(vault, line, name):
    (vault / name).parent.mkdir(exist_ok=True)
    (vault / name).write_text(f"## Tasks\n{line} ^task01\n")
    [task] = vp.get_archived_tasks() if name.startswith("Archive") else vp.get_all_tasks()
    assert (task["due_date"], task["priority"]) == ("2026-03-04", 1)
