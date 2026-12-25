"""A task the assistant moves to another project is not given a section there (#324)."""
from backend.routes import assistant


def test_a_move_makes_no_section(client, vault):
    (vault / "Personal.md").write_text("## Health\n- [ ] Swim ^swim01\n  - laps\n")
    (vault / "Work.md").write_text("## Tasks\n- [ ] Deck ^deck01\n")
    assistant.run_assistant_action("EDIT_TASK", {"id": "swim01", "project": "Work"})
    assert (vault / "Work.md").read_text() == "## Tasks\n\n- [ ] Swim ^swim01\n  - laps\n- [ ] Deck ^deck01\n"


def test_naming_its_own_project_keeps_its_section(client, vault):
    note = "## Health\n- [ ] Swim ^swim01\n"
    (vault / "Personal.md").write_text(note)
    assistant.run_assistant_action("EDIT_TASK", {"id": "swim01", "project": "Personal", "priority": "1"})
    assert (vault / "Personal.md").read_text().startswith("## Health\n- [ ] Swim [priority:: 1]")
