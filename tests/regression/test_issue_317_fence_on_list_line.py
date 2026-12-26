"""A code block that opens on a list item's line holds no tasks (#317)."""
import pytest

from backend import vault_parser as vp


@pytest.mark.parametrize("bullet", ["- ", "* ", "1. "])
def test_its_lines_are_not_tasks_and_are_not_written(vault, bullet):
    text = f"{bullet}```md\n   - [ ] example\n   ```\n- [ ] real ^r1\n"
    path = vault / "Inbox.md"
    path.write_text(text)
    assert [t["title"] for t in vp.parse_markdown_file(str(path), "Inbox")] == ["real"]
    assert path.read_text() == text


def test_one_never_closed_stays_ordinary_text(vault):
    path = vault / "Inbox.md"
    path.write_text("- [ ] a ^a1\n")
    [task] = vp.parse_markdown_file(str(path), "Inbox")
    vp.save_task({**task, "comments": ["```"]})
    assert vp.parse_markdown_file(str(path), "Inbox")[0]["comments"] == ["```"]
