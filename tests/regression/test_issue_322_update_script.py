"""update-zimaos.sh stops on a step that fails, and tries a failed build again (#322)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "update-zimaos.sh"


def git(folder, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                   cwd=folder, check=True, capture_output=True)


def release(origin, compose):
    (origin / "docker-compose.yml").write_text(compose)
    git(origin, "add", "-A")
    git(origin, "commit", "-m", "change")


@pytest.fixture
def server(tmp_path):
    """A checkout running the script, its origin, and a `docker` that fails while `broken` exists."""
    origin, checkout, tools = tmp_path / "origin", tmp_path / "checkout", tmp_path / "bin"
    origin.mkdir()
    git(origin, "init", "-b", "main")
    shutil.copy(SCRIPT, origin / "update-zimaos.sh")
    release(origin, "one\n")
    git(tmp_path, "clone", str(origin), str(checkout))

    tools.mkdir()
    (tools / "docker").write_text(
        f'#!/bin/sh\necho "$*" >> "{tmp_path}/docker.log"\n[ ! -e "{tmp_path}/broken" ]\n')
    (tools / "docker").chmod(0o755)

    class Server:
        pass

    server = Server()
    server.origin, server.checkout, server.broken = origin, checkout, tmp_path / "broken"

    def update():
        return subprocess.run(["bash", str(checkout / "update-zimaos.sh")], capture_output=True, text=True,
                              env={**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"})

    def builds():
        log = tmp_path / "docker.log"
        return log.read_text().count("compose up") if log.exists() else 0

    server.update, server.builds = update, builds
    return server


def test_updates_and_then_leaves_it(server):
    release(server.origin, "two\n")
    first, second = server.update(), server.update()
    assert first.returncode == 0 and "Update completed successfully" in first.stdout
    assert second.returncode == 0 and "Already up-to-date" in second.stdout
    assert server.builds() == 1


def test_a_failed_build_is_an_error_and_is_tried_again(server):
    release(server.origin, "two\n")
    server.broken.touch()
    failed = server.update()
    assert failed.returncode != 0 and "successfully" not in failed.stdout

    server.broken.unlink()
    again = server.update()
    assert again.returncode == 0 and "Update completed successfully" in again.stdout
    assert server.builds() == 2
    assert "Already up-to-date" in server.update().stdout


def test_a_failed_pull_is_an_error_and_builds_nothing(server):
    release(server.origin, "two\n")
    (server.checkout / "docker-compose.yml").write_text("edited here\n")
    failed = server.update()
    assert failed.returncode != 0 and "successfully" not in failed.stdout
    assert server.builds() == 0
    assert (server.checkout / "docker-compose.yml").read_text() == "edited here\n"


def test_a_failed_fetch_is_not_called_up_to_date(server):
    server.origin.rename(server.origin.with_name("gone"))
    failed = server.update()
    assert failed.returncode != 0 and "Already up-to-date" not in failed.stdout
