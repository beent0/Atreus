"""The app says what an upgrade could not do with older task lines, and asks what it cannot know (#219)."""
import os
import socket
import sqlite3
import subprocess
import sys

import pytest
from playwright.sync_api import expect

from conftest import ROOT


@pytest.fixture
def restart(server):
    """Starts the server again on the same data, at another address."""
    started, sockets = [], []

    def run():
        listening = socket.create_server(("127.0.0.1", 0))  # connections wait until the server takes it
        sockets.append(listening)
        env = {**os.environ, "OBSIDIAN_VAULT_PATH": str(server.vault), "PYTHONPATH": str(ROOT)}
        started.append(subprocess.Popen(
            [sys.executable, str(ROOT / "tests/e2e/serve.py"), str(server.data), str(listening.fileno())],
            env=env, pass_fds=[listening.fileno()]))
        server.url = f"http://127.0.0.1:{listening.getsockname()[1]}"
    yield run
    for process in started:
        process.terminate()
        process.wait(timeout=10)
    for listening in sockets:
        listening.close()


def changed_by_1_2(server):
    inbox = server.vault / "Inbox.md"
    inbox.write_text(inbox.read_text() + "- [ ] Call Ana 📅 2099-05-05 🔺 ^call01\n")
    with sqlite3.connect(server.data / "activity.db") as db:
        db.execute("INSERT INTO activity_log (action, task_id, task_title, project) VALUES ('created', '', '', '')")


@pytest.mark.parametrize("answer, line", [
    ("Dates and priorities", "- [ ] Call Ana [due:: 2099-05-05] [priority:: 1] ^call01"),
    ("Text in the title", "- [ ] Call Ana 📅 2099-05-05 🔺 ^call01"),
])
def test_lines_from_an_older_version_are_asked_about(server, restart, open_page, answer, line):
    changed_by_1_2(server)
    restart()
    page = open_page(viewport={"width": 412, "height": 915})
    box = page.locator("#older-lines")
    expect(box).to_contain_text("Call Ana 📅 2099-05-05 🔺")
    page.get_by_role("button", name=answer).click()
    expect(box).to_be_hidden()
    assert line in (server.vault / "Inbox.md").read_text()
    page.reload()
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    expect(box).to_be_hidden()


def test_a_vault_that_cannot_be_written_says_so_until_it_can(server, restart, open_page):
    changed_by_1_2(server)
    (server.vault / ".atreus-fields").unlink()
    server.vault.chmod(0o555)
    try:
        restart()
        page = open_page()
        box = page.locator("#older-lines")
        expect(box).to_contain_text("read-only")
        expect(box).to_contain_text("Permission denied")
    finally:
        server.vault.chmod(0o755)
    page.get_by_role("button", name="Try again").click()
    expect(box).to_be_hidden()
    assert "[due:: 2099-05-05]" in (server.vault / "Inbox.md").read_text()


def test_a_note_left_behind_is_named_until_dismissed(server, restart, open_page):
    (server.vault / ".atreus-fields").unlink()
    (server.vault / "Latin.md").write_bytes(b"- [ ] Caf\xe9 \xf0 ^z\n")
    restart()
    page = open_page()
    box = page.locator("#older-lines")
    expect(box).to_contain_text("Latin.md cannot be read")
    page.get_by_role("button", name="Dismiss").click()
    expect(box).to_be_hidden()
    page.reload()
    expect(page.get_by_text("Water the plants").first).to_be_visible()
    expect(box).to_be_hidden()


def test_lines_that_changed_since_they_were_shown_are_shown_again(server, restart, open_page):
    changed_by_1_2(server)
    restart()
    page = open_page()
    box = page.locator("#older-lines")
    expect(box).to_contain_text("applies to every line listed")
    inbox = server.vault / "Inbox.md"
    inbox.write_text(inbox.read_text() + "- [ ] Buy ⭐ stickers ^star01\n")
    page.get_by_role("button", name="Dates and priorities").click()
    expect(box).to_contain_text("Buy ⭐ stickers")
    assert "Call Ana 📅 2099-05-05 🔺" in inbox.read_text()
    page.get_by_role("button", name="Dates and priorities").click()
    expect(box).to_be_hidden()
    assert "[priority:: 2]" in inbox.read_text()
