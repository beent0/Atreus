"""#106: a deadline task's own due time was not written."""
import pytest

from backend import vault_parser


@pytest.mark.parametrize("marker", [
    "[due:: 2026-12-20 10:00] [deadline:: 2026-12-25 14:00]",
    "[due:: 2026-12-20 14:00] [deadline:: 2026-12-25 14:00]",
    "[due:: 2026-12-20 10:00] [deadline:: 2026-12-25]",
    "[due:: 2026-12-20 10:00] [deadline:: 14:00]",
])
def test_saving_keeps_the_due_time_of_a_deadline_task(vault, marker):
    inbox = vault / "Inbox.md"
    inbox.write_text(f"## Tasks\n- [ ] Ship {marker} ^ship01\n", encoding="utf-8")

    vault_parser.save_task(vault_parser.get_all_tasks()[0])

    assert inbox.read_text(encoding="utf-8") == f"## Tasks\n- [ ] Ship {marker} ^ship01\n"


@pytest.mark.parametrize("deadline", ["2026-12-20 14:00", "14:00"])
def test_a_time_the_deadline_already_gives_is_written_once(make_task, deadline):
    line = vault_parser.build_markdown_line(make_task(
        due_date="2026-12-20", due_time="14:00", deadline=deadline, is_deadline=True))

    assert line == f"- [ ] Run [due:: 2026-12-20] [deadline:: {deadline}] ^task01"
