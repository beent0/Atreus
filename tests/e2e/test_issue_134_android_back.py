"""Android's Back button leaves the app from the first screen (#134).

With no listener, Capacitor swallows the press when there is nowhere to go back to.
The test stands in for the app plugin of the Android wrapper.
"""
import pytest
from playwright.sync_api import expect

WRAPPER = """
window.minimized = 0;
const listeners = {};
window.Capacitor = { Plugins: { App: {
    addListener: (name, listener) => { listeners[name] = listener; return Promise.resolve(); },
    getInfo: () => Promise.reject(),
    minimizeApp: () => { window.minimized += 1; },
} } };
window.pressBack = canGoBack => listeners.backButton?.({ canGoBack });
"""


@pytest.fixture
def app(open_page):
    page = open_page(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True)
    page.add_init_script(WRAPPER)
    page.reload()
    expect(page.locator("#view-tasks .task-title")).to_have_text(["Water the plants"])
    return page


def test_back_on_the_first_screen_leaves_the_app(app):
    app.evaluate("pressBack(false)")
    assert app.evaluate("minimized") == 1


def test_back_closes_the_drawer_before_it_leaves(app):
    app.locator("#sidebar-toggle").click()
    expect(app.locator("#app-sidebar.active")).to_be_visible()
    app.evaluate("pressBack(true)")
    expect(app.locator("#app-sidebar.active")).to_have_count(0)
    assert app.evaluate("minimized") == 0
