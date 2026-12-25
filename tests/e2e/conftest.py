import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import Locator, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]

SEED = {
    "Inbox.md": "# Inbox\n\n## Tasks\n- [ ] Water the plants ^plant1\n",
    "Areas/Health.md": "# Health\n\n## Tasks\n- [ ] Run 5k ^run001\n",
}


_measure = Locator.bounding_box


def _measure_once_drawn(self, **options):
    """A live sync redraws the view, and an element replaced mid-measurement has no box."""
    for _ in range(40):
        box = _measure(self, **options)
        if box:
            break
        self.page.wait_for_timeout(50)
    return box


Locator.bounding_box = _measure_once_drawn


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def server_socket():
    """Bound here and handed to the server, so no test running in parallel can take its port."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        yield s


@pytest.fixture
def server(tmp_path, server_socket):
    vault = tmp_path / "vault"
    for name, text in SEED.items():
        (vault / name).parent.mkdir(parents=True, exist_ok=True)
        (vault / name).write_text(text)
    port = server_socket.getsockname()[1]
    env = {**os.environ, "OBSIDIAN_VAULT_PATH": str(vault), "PYTHONPATH": str(ROOT)}
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "tests/e2e/serve.py"), str(tmp_path),
         str(server_socket.fileno())], env=env, pass_fds=[server_socket.fileno()])
    try:
        deadline = time.monotonic() + 15
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                assert process.poll() is None and time.monotonic() < deadline, "server did not start"
                time.sleep(0.05)
        yield SimpleNamespace(url=f"http://127.0.0.1:{port}", vault=vault, data=tmp_path,
                              process=process)
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.fixture
def open_page(browser, server):
    """Opens the app in a new context. `now` freezes the browser's clock, `install_clock`
    lets the test move it, and `ready` is the text that shows the app has loaded."""
    contexts, errors = [], []

    def open_in(timezone_id="UTC", now=None, install_clock=False, ready="Water the plants", **options):
        context = browser.new_context(service_workers="block", timezone_id=timezone_id, **options)
        contexts.append(context)
        # Fonts and icons come from CDNs; the tests must not depend on the network.
        context.route(lambda url: not url.startswith(server.url), lambda route: route.abort())
        page = context.new_page()
        if now:
            page.clock.set_fixed_time(now)
        if install_clock:
            page.clock.install()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("dialog", lambda dialog: dialog.accept())
        page.goto(server.url)
        expect(page.get_by_text(ready).filter(visible=True).first).to_be_visible()
        return page

    yield open_in
    for context in contexts:
        context.close()
    assert errors == []


@pytest.fixture
def page(open_page):
    return open_page()


@pytest.fixture
def phone(open_page):
    return open_page(viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True)
