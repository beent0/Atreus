"""The hours above neighbouring Workload bars ran into each other (#337)."""
import pytest

TASKS = "".join(f"- [ ] Long [due:: 2026-03-{day:02d}] [duration:: 18h30m] ^long{day:02d}\n"
                for day in (4, 5, 6))


@pytest.mark.parametrize("width", [360, 768])
def test_each_days_hours_fit_its_column(open_page, server, width):
    (server.vault / "Inbox.md").write_text("## Tasks\n" + TASKS)
    page = open_page(viewport={"width": width, "height": 800}, now="2026-03-04T12:00:00Z",
                     ready="Long")
    page.evaluate("switchView('workload')")
    page.locator(".wl-hours").first.wait_for()
    page.evaluate("document.fonts.ready")

    too_wide = page.evaluate("""() => [...document.querySelectorAll('.wl-hours')].filter(label => {
        const text = document.createRange();
        text.selectNodeContents(label);
        return text.getBoundingClientRect().width > label.clientWidth;
    }).map(label => label.textContent)""")
    assert too_wide == []
