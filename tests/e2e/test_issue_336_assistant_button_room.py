"""The floating AI button covered the last row's buttons above phone width (#336)."""
import pytest

TASKS = "".join(f"- [ ] Task {i} [due:: 2026-03-04] ^task{i:02d}\n" for i in range(25))

# Scrolls to the end, then names the buttons that a floating button is on top of.
COVERED = """() => {
    const viewport = document.querySelector('#view-viewport');
    viewport.scrollTop = viewport.scrollHeight;
    return [...viewport.querySelectorAll('button')].filter(button => {
        const r = button.getBoundingClientRect();
        const top = r.width && document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        return top && top.closest('#ai-chat-toggle, #fab-add');
    }).map(button => button.getAttribute('aria-label') || button.textContent.trim());
}"""


@pytest.mark.parametrize("width,height", [(844, 390), (768, 1024), (1280, 800)])
@pytest.mark.parametrize("view", ["inbox", "upcoming", "workload"])
def test_the_last_row_scrolls_clear_of_the_assistant_button(open_page, server, view, width, height):
    (server.vault / "Inbox.md").write_text("## Tasks\n" + TASKS)
    page = open_page(viewport={"width": width, "height": height}, now="2026-03-04T12:00:00Z",
                     ready="Task 0")
    page.evaluate("view => switchView(view)", view)
    page.get_by_text("Task 24").filter(visible=True).first.wait_for()

    assert page.evaluate(COVERED) == []
