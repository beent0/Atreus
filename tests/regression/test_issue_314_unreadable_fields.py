"""A field whose value the app cannot read stays on the line through a save (#314)."""
import pytest

from backend import vault_parser as vp


def edit(vault, line, **changes):
    path = vault / "Inbox.md"
    path.write_text(line + "\n")
    [task] = vp.parse_markdown_file(str(path), "Inbox")
    vp.save_task({**task, **changes})
    return path.read_text(), vp.parse_markdown_file(str(path), "Inbox")[0]


@pytest.mark.parametrize("field", [
    "[priority:: high]", "[priority:: 7]", "[due:: May 5, 2026]", "[due:: [[2026-01-01]]]",
    "[completion:: [[2026-01-01]]]", "[deadline:: [[2026-01-01]]]", "[repeat:: every [x] week]",
])
def test_it_is_written_back(vault, field):
    line, _ = edit(vault, f"- [ ] Pay {field} ^a1")
    assert line == f"- [ ] Pay {field} ^a1\n"


def test_a_value_set_in_the_app_is_read_beside_it(vault):
    line, task = edit(vault, "- [ ] Pay [priority:: high] [due:: May 5, 2026] ^a1",
                      priority=2, due_date="2026-06-01")
    assert (task["priority"], task["due_date"]) == (2, "2026-06-01")
    assert "[priority:: high]" in line and "[due:: May 5, 2026]" in line

