"""A server address typed without http://, or one that answers nothing, must not be silent."""
from playwright.sync_api import expect


def address(page):
    return page.url.split("/")[2]


def test_an_address_saved_without_a_scheme_still_saves_tasks(phone):
    host = address(phone)
    phone.evaluate("h => localStorage.setItem('atreus_server_url', h)", host)
    with phone.expect_websocket(lambda ws: ws.url == f"ws://{host}/ws"):
        phone.reload()
    phone.evaluate("openAddTaskModal()")
    phone.fill("#task-input-title", "Buy oats")
    phone.click("#btn-task-modal-save")
    expect(phone.locator("#task-form")).to_be_hidden()


def test_a_failed_save_says_so_and_keeps_the_form(phone):
    phone.route("**/api/tasks", lambda route: route.abort()
                if route.request.method == "POST" else route.continue_())
    phone.evaluate("openAddTaskModal()")
    phone.fill("#task-input-title", "Buy oats")
    with phone.expect_event("dialog") as dialog:
        phone.click("#btn-task-modal-save", no_wait_after=True)
    assert "not saved" in dialog.value.message
    expect(phone.locator("#task-input-title")).to_have_value("Buy oats")


def test_settings_refuses_an_address_that_does_not_answer(phone):
    messages = []
    phone.on("dialog", lambda d: messages.append(d.message))
    phone.evaluate("""() => {
        document.getElementById('setting-server-url').value = '127.0.0.1:1';
        document.getElementById('settings-form').requestSubmit();
    }""")
    phone.wait_for_timeout(1500)
    assert any("Cannot reach http://127.0.0.1:1" in m for m in messages)
    assert phone.evaluate("localStorage.getItem('atreus_server_url')") is None
