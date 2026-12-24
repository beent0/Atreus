"""A subtask is indented under its parent, whatever the sort order (#213)."""
import pytest

NOTE = """## Tasks
- [ ] Alpha ^alpha1
    - [ ] Alpha late ^alph02
    - [ ] Alpha first [priority:: 1] ^alph03
        - [ ] Alpha deep ^alph04
- [ ] Beta [priority:: 1] ^beta01
\t- [ ] Beta child ^beta02
- [x] Gone ^gone01
    - [ ] Orphan ^orph01
"""
SHOWN = [("Beta", 0), ("Beta child", 1), ("Alpha", 0), ("Alpha first", 1), ("Alpha deep", 2), ("Alpha late", 1),
         ("Orphan", 0)]


def shown(page):
    rows = page.locator(".task-item:not(.completed)")
    left = rows.evaluate_all("rows => rows.map(r => [r.querySelector('.task-title').textContent,"
                             " Math.round(parseFloat(getComputedStyle(r).marginLeft) / 28)])")
    return [tuple(pair) for pair in left]


@pytest.mark.parametrize("note, view", [("Work", "switchView('project', 'Work')"), ("Inbox", "switchView('inbox')")])
def test_subtasks_follow_their_parent(server, open_page, note, view):
    (server.vault / f"{note}.md").write_text(NOTE)
    page = open_page(ready="Alpha" if note == "Inbox" else "Water the plants")
    page.evaluate(view)
    page.get_by_text("Alpha deep").wait_for()
    assert shown(page) == SHOWN


def test_a_subtask_listed_without_its_parent_is_not_indented(server, open_page):
    (server.vault / "Inbox.md").write_text(NOTE)
    page = open_page(ready="Alpha")
    page.evaluate("openSavedFilter('deep')")
    page.wait_for_timeout(300)
    assert shown(page) == [("Alpha deep", 0)]


def test_every_level_is_indented_more_than_the_one_above(server, open_page):
    (server.vault / "Inbox.md").write_text(
        "## Tasks\n" + "".join(f"{'    ' * n}- [ ] Level {n} ^level{n}\n" for n in range(7)))
    page = open_page(ready="Level 6")
    lefts = page.locator(".task-item").evaluate_all("rows => rows.map(r => parseFloat(getComputedStyle(r).marginLeft))")
    assert lefts == sorted(set(lefts)) and len(lefts) == 7
