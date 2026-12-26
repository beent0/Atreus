"""A note saved with a byte order mark is read from its first line, and keeps the mark (#316)."""
from backend import field_markers, vault_parser as vp, year_plan

BOM = "\ufeff"


def write(vault, text):
    path = vault / "Inbox.md"
    path.write_bytes((BOM + text).encode())
    return path


def test_a_task_on_the_first_line_is_listed_and_the_mark_stays(vault):
    path = write(vault, "- [ ] First ^a1\r\n- [ ] Second ^b2\r\n")
    first, _ = vp.parse_markdown_file(str(path), "Inbox")
    assert first["title"] == "First"
    vp.save_task({**first, "priority": 1})
    assert path.read_bytes() == (BOM + "- [ ] First [priority:: 1] ^a1\r\n- [ ] Second ^b2\r\n").encode()


def test_a_moved_first_line_does_not_take_the_mark(vault):
    path = write(vault, "- [ ] First ^a1\nText\n")
    [task] = vp.parse_markdown_file(str(path), "Inbox")
    vp.save_task({**task, "section": "Later"})
    text = path.read_text(encoding="utf-8")
    assert text.startswith(BOM + "Text\n") and text.count(BOM) == 1


def test_a_heading_on_the_first_line_is_a_section(vault):
    write(vault, "## Home\n- [ ] a ^a1\n")
    assert vp.get_project_sections("Inbox") == ["Home"]


def test_no_id_is_written_into_a_code_block_on_the_first_line(vault):
    path = write(vault, "```\n- [ ] in code\n```\n")
    before = path.read_bytes()
    assert vp.parse_markdown_file(str(path), "Inbox") == []
    assert path.read_bytes() == before


def test_an_older_line_on_the_first_line_is_converted():
    assert field_markers.convert_text(BOM + "- [ ] a 📅 2026-01-02 ^a1\n") == BOM + "- [ ] a [due:: 2026-01-02] ^a1\n"


def test_the_year_note_reads_its_first_heading(vault):
    (vault / "Year").mkdir()
    (vault / "Year" / "2027.md").write_bytes((BOM + "## Raids\n- 2027-03-01 Rome ^t1\n").encode())
    assert [item["title"] for item in year_plan.get_year(2027)] == ["Rome"]
