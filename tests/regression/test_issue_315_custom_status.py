"""An open task keeps a checkbox mark of its own, such as [/] or [-] (#315)."""
import pytest

from backend import vault_parser as vp


def load(vault, text):
    path = vault / "Inbox.md"
    path.write_text(text)
    return path, vp.parse_markdown_file(str(path), "Inbox")


@pytest.mark.parametrize("mark", ["/", "-", ">"])
@pytest.mark.parametrize("change", [{"priority": 1}, {"comments": ["why"]}, {"section": "Later"}])
def test_an_edit_keeps_it(vault, mark, change):
    path, [task] = load(vault, f"- [{mark}] Half done ^a1\n")
    vp.save_task({**task, **change})
    assert f"- [{mark}] Half done" in path.read_text()


def test_ticking_still_completes_and_unticking_opens(vault):
    path, _ = load(vault, "- [/] Half done ^a1\n")
    vp.set_completed("a1", True, "Inbox")
    assert path.read_text().startswith("- [x] Half done")
    vp.set_completed("a1", False, "Inbox")
    assert path.read_text().startswith("- [ ] Half done")
