"""The server code answering inside the Android app, with no network (backend/on_device.py).

It runs once in a process and settles where the data is from the environment, so each test
has a process of its own."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def on_device(folder, *calls, hide=()):
    """Starts the app in `folder`, makes the calls, and gives the answers. `hide` names the
    packages that the phone does not have."""
    script = ("import json, sys\n"
              "folder, calls, hide = json.loads(sys.argv[1])\n"
              "for name in hide: sys.modules[name] = None\n"
              "from backend import on_device\n"
              "out = []\n"
              "for method, path, body in calls:\n"
              "    out.append(json.loads(on_device.request(folder, method, path, body)))\n"
              "print('ANSWERS' + json.dumps(out))\n")
    env = {name: value for name, value in os.environ.items()
           if not name.startswith(("ATREUS_", "OLLAMA_", "OBSIDIAN_"))}
    calls = [(method, path, json.dumps(body) if body is not None else None) for method, path, body in calls]
    run = subprocess.run([sys.executable, "-c", script, json.dumps([str(folder), calls, hide])],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    answers = json.loads(run.stdout.split("ANSWERS")[1])
    return [(a["status"], json.loads(a["body"])) for a in answers], run.stdout + run.stderr


TASK = {"id": "task01", "title": "Købe mælk ✓", "completed": False, "priority": 2, "project": "Inbox", "section": "Default",
        "due_date": "2027-01-02", "labels": ["home"], "comments": []}


def test_a_task_is_kept_in_a_note_on_the_phone_and_is_there_after_a_restart(tmp_path):
    [(saved, _), (read, tasks)], _ = on_device(tmp_path, ("POST", "/api/tasks", TASK), ("GET", "/api/tasks", None))
    assert (saved, read) == (200, 200)
    assert [t["title"] for t in tasks] == ["Købe mælk ✓"]
    assert "Købe mælk ✓" in (tmp_path / "vault/Inbox.md").read_text(encoding="utf-8")
    [(_, tasks)], _ = on_device(tmp_path, ("GET", "/api/tasks", None))
    assert [t["id"] for t in tasks] == ["task01"]


def test_it_runs_without_the_packages_that_only_a_server_needs(tmp_path):
    [(status, _)], said = on_device(tmp_path, ("GET", "/api/tasks", None), hide=["uvicorn", "watchfiles"])
    assert status == 200
    assert "Error" not in said


def test_everything_it_writes_is_in_its_folder(tmp_path):
    before = {p for p in ROOT.iterdir()}
    answers, _ = on_device(tmp_path, ("POST", "/api/tasks", TASK), ("POST", "/api/backups", None),
                           ("POST", "/api/templates/export", {"project_name": "Inbox"}), ("GET", "/api/backups", None))
    assert [status for status, _ in answers] == [200] * 4
    assert {p.name for p in tmp_path.iterdir()} == {"vault", "backups", "templates", "activity.db"}
    assert answers[3][1][0]["filename"].startswith("manual_")
    assert {p for p in ROOT.iterdir()} == before


def test_a_phone_that_is_opened_often_makes_one_automatic_backup_a_day(tmp_path):
    def starts():
        on_device(tmp_path, ("POST", "/api/tasks", TASK))
        return [p.name for p in (tmp_path / "backups").glob("auto_*")]
    assert starts() == []  # nothing to save yet
    first = starts()
    assert len(first) == 1
    assert starts() == first
    old = tmp_path / "backups/auto_backup_2026-01-01_080000.zip"
    (tmp_path / "backups" / first[0]).rename(old)
    assert len(starts()) == 2


def test_a_query_and_an_escaped_name_arrive_as_at_a_server(tmp_path):
    answers, _ = on_device(tmp_path, ("POST", "/api/projects", {"name": "Uni/Maths 1"}),
                           ("GET", "/api/projects/Uni%2FMaths%201/sections", None),
                           ("GET", "/api/stats?today=2027-01-01", None), ("GET", "/api/nothing", None))
    assert [status for status, _ in answers] == [200, 200, 200, 404]


def test_the_assistant_has_no_address_until_the_user_gives_one_and_can_lose_it_again(tmp_path):
    def settings(url):
        return "POST", "/api/settings", {"obsidian_vault_path": "", "ollama_url": url}
    read = ("GET", "/api/settings", None)
    answers, _ = on_device(tmp_path, read, settings("http://192.168.1.5:11434"), read, settings(""), read)
    given = [body["ollama_url"] for _, body in answers[::2]]
    assert given == ["", "http://192.168.1.5:11434", ""]
    assert answers[0][1]["ollama_url_locked"] is False


def test_a_start_that_failed_is_tried_again_and_leaves_the_assistant_off(tmp_path):
    script = ("import json, sys, threading\n"
              "from backend import on_device\n"
              "sys.modules['backend.main'] = None\n"
              "try: on_device.request(sys.argv[1], 'GET', '/api/tasks')\n"
              "except ImportError: pass\n"
              "from backend import activity_db\n"
              "del sys.modules['backend.main']\n"
              "from backend import upgrade\n"
              "whole, upgrade.at_start = upgrade.at_start, lambda *a: 1 / 0\n"
              "for _ in range(3):\n"
              "    try: on_device.request(sys.argv[1], 'GET', '/api/tasks')\n"
              "    except RuntimeError: pass\n"
              "upgrade.at_start = whole\n"
              "print(json.loads(json.loads(on_device.request(sys.argv[1], 'GET', '/api/settings'))['body'])['ollama_url'] == '',\n"
              "      sum(t.name == 'atreus' for t in threading.enumerate()))\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ATREUS_", "OLLAMA_", "OBSIDIAN_"))}
    run = subprocess.run([sys.executable, "-c", script, str(tmp_path)], cwd=ROOT, env=env, capture_output=True,
                         text=True, timeout=60)
    assert run.stdout.splitlines()[-1:] == ["True 1"], run.stdout + run.stderr
