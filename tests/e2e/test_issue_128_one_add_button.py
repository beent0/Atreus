"""A desktop has one Add Task button, and the AI button stays quiet (#128)."""
from playwright.sync_api import expect


def add_buttons(page):
    # The sidebar's and the header's; a closed drawer's is not visible
    return page.locator("#sidebar-quick-add-btn, #header-quick-add-btn, #fab-add").filter(visible=True)


def test_a_desktop_has_one(page):
    expect(add_buttons(page)).to_have_count(1)


def test_a_tablet_still_has_one(open_page):
    expect(add_buttons(open_page(viewport={"width": 800, "height": 900}))).to_have_count(1)


def test_the_ai_button_is_not_filled_with_the_accent(page):
    fill, accent = page.evaluate("""() => {
        const probe = document.body.appendChild(document.createElement('i'));
        probe.style.backgroundColor = 'var(--accent)';
        return [getComputedStyle(document.getElementById('ai-chat-toggle')).backgroundColor,
                getComputedStyle(probe).backgroundColor];
    }""")
    assert fill != accent
