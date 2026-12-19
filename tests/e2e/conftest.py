import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]

SEED = {
    "Inbox.md": "# Inbox\n\n## Tasks\n- [ ] Water the plants ^plant1\n",
    "Areas/Health.md": "# Health\n\n## Tasks\n- [ ] Run 5k ^run001\n",
}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def server(tmp_path):
    vault = tmp_path / "vault"
    for name, text in SEED.items():
        (vault / name).parent.mkdir(parents=True, exist_ok=True)
        (vault / name).write_text(text)
    port = free_port()
    env = {**os.environ, "OBSIDIAN_VAULT_PATH": str(vault), "PYTHONPATH": str(ROOT)}
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "tests/e2e/serve.py"), str(tmp_path), str(port)], env=env)
    try:
        deadline = time.monotonic() + 15
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                assert process.poll() is None and time.monotonic() < deadline, "server did not start"
                time.sleep(0.05)
        yield SimpleNamespace(url=f"http://127.0.0.1:{port}", vault=vault, data=tmp_path)
    finally:
        process.terminate()
        process.wait(timeout=10)


def open_app(browser, server, **options):
    context = browser.new_context(service_workers="block", timezone_id="UTC", **options)  # see #4
    # Fonts and icons come from CDNs; the tests must not depend on the network.
    context.route(lambda url: not url.startswith(server.url), lambda route: route.abort())
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.goto(server.url)
    expect(page.get_by_text("Water the plants")).to_be_visible()
    yield page
    context.close()
    assert errors == []


@pytest.fixture
def page(browser, server):
    yield from open_app(browser, server)


@pytest.fixture
def phone(browser, server):
    yield from open_app(browser, server, viewport={"width": 412, "height": 915},
                        is_mobile=True, has_touch=True)
