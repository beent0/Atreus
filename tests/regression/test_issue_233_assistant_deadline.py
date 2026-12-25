"""The assistant's new due date leaves the deadline where it was, as Reschedule does (#233)."""
import pytest

from backend.routes import assistant


@pytest.mark.parametrize("fields, due, expected", [
    ("[due:: 2026-12-30 09:00] [deadline:: 09:00]", "2027-05-05",
     "[due:: 2027-05-05 09:00] [deadline:: 2026-12-30 09:00]"),
    ("[due:: 2026-12-30] [deadline:: 18:00]", "None", "[deadline:: 2026-12-30 18:00]"),
    ("[due:: 2026-12-30] [deadline:: 2026-12-31]", "2027-05-05", "[due:: 2027-05-05] [deadline:: 2026-12-31]"),
    # A repeating task's time-only deadline belongs to whichever day it is due.
    ("[due:: 2026-12-30] [deadline:: 18:00] [repeat:: every week]", "2027-05-05",
     "[due:: 2027-05-05] [deadline:: 18:00] [repeat:: every week]"),
])
def test_the_deadline_stays(client, vault, fields, due, expected):
    (vault / "Inbox.md").write_text(f"## Tasks\n- [ ] Ship {fields} ^ship01\n")
    assistant.run_assistant_action("EDIT_TASK", {"id": "ship01", "due_date": due})
    assert (vault / "Inbox.md").read_text() == f"## Tasks\n- [ ] Ship {expected} ^ship01\n"
