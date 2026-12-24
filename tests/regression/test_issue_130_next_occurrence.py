"""Completing a recurring task creates the next occurrence (#130, #5)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest

from backend import vault_parser
from backend.routes import assistant


class Today(date):
    @classmethod
    def today(cls):
        return cls(2026, 3, 4)  # a Wednesday


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(vault_parser, "date", Today)
    monkeypatch.setattr(assistant, "date", Today)


def assistant_completes(client, monkeypatch, task_id):
    text = f"Done [ACTION: COMPLETE_TASK | id: {task_id}]"
    monkeypatch.setattr(assistant, "call_ollama_sync", lambda url, payload: {"message": {"content": text}})
    proposed = client.post("/api/assistant/chat", json={"messages": []}).json()
    return client.post("/api/assistant/actions", json={"actions": proposed["actions"]})


def complete(how, client, monkeypatch, task_id="water1"):
    if how == "assistant":
        return assistant_completes(client, monkeypatch, task_id)
    path = f"{task_id}/toggle" if how == "toggle" else f"Inbox/{task_id}/archive"
    return client.post(f"/api/tasks/{path}")


def write(vault, text):
    (vault / "Inbox.md").write_text(text)


def open_tasks(client):
    return [t for t in client.get("/api/tasks").json() if not t["completed"]]


HOWS = ["toggle", "archive", "assistant"]


@pytest.mark.parametrize("how", HOWS)
def test_completing_creates_the_next(client, vault, monkeypatch, how):
    write(vault, "## Home\n- [ ] Before ^before\n"
                 "- [ ] Water #plants [due:: 2026-03-04 09:30] [priority:: 1] [repeat:: every week] [section:: Home] ^water1\n"
                 "  - both pots\n- [ ] After ^after1\n")
    assert complete(how, client, monkeypatch).status_code == 200
    [before, new, after] = open_tasks(client)
    assert (before["id"], after["id"]) == ("before", "after1")  # it took the old one's place
    assert new["id"] != "water1"
    assert new == {**new, "title": "Water", "labels": ["plants"], "priority": 1, "section": "Home",
                   "project": "Inbox", "due_date": "2026-03-11", "due_time": "09:30",
                   "recurring": "every week", "completion_date": None, "comments": ["both pots"]}


@pytest.mark.parametrize("rule, due, following", [
    ("every day", "2026-03-04", "2026-03-05"),
    ("every day", "2026-02-01", "2026-03-05"),     # overdue: the first date after today
    ("every week", "2026-02-16", "2026-03-09"),    # and on the scheduled weekday
    ("every week", "2026-03-20", "2026-03-27"),    # done early
    ("every month", "2026-03-04", "2026-04-04"),
    ("every month", "2025-01-31", "2026-03-31"),   # counted from the schedule, so no drift
    ("every monday", "2026-03-02", "2026-03-09"),
    ("every wednesday", "2026-03-04", "2026-03-11"),
    ("Every Friday", "2026-03-04", "2026-03-06"),
    ("every day", None, "2026-03-05"),
    ("every saturday", None, "2026-03-07"),
])
def test_the_next_date(client, vault, monkeypatch, rule, due, following):
    due = f"[due:: {due}] " if due else ""
    write(vault, f"## Tasks\n- [ ] Water {due}[repeat:: {rule}] ^water1\n")
    complete("toggle", client, monkeypatch)
    [new] = open_tasks(client)
    assert new["due_date"] == following


def test_a_month_end_is_clamped(client, vault, monkeypatch):
    monkeypatch.setattr(Today, "today", classmethod(lambda cls: cls(2026, 1, 31)))
    write(vault, "## Tasks\n- [ ] Rent [due:: 2026-01-31] [repeat:: every month] ^water1\n")
    complete("toggle", client, monkeypatch)
    assert open_tasks(client)[0]["due_date"] == "2026-02-28"


@pytest.mark.parametrize("marks, rule, due, deadline", [
    ("[due:: 2026-03-04] [deadline:: 2026-03-04 17:00]", "every week", "2026-03-11", "2026-03-11 17:00"),
    ("[due:: 2026-03-04] [deadline:: 2026-03-06]", "every monday", "2026-03-09", "2026-03-11"),
    ("[due:: 2026-03-04] [deadline:: 17:00]", "every day", "2026-03-05", "17:00"),
    ("[deadline:: 2026-03-04]", "every day", None, "2026-03-05"),
])
def test_the_deadline_moves_too(client, vault, monkeypatch, marks, rule, due, deadline):
    write(vault, f"## Tasks\n- [ ] Report {marks} [repeat:: {rule}] ^water1\n")
    complete("toggle", client, monkeypatch)
    [new] = open_tasks(client)
    assert (new["due_date"], new["deadline"]) == (due, deadline)


@pytest.mark.parametrize("how", HOWS)
@pytest.mark.parametrize("line", [
    "- [ ] Water [repeat:: every other day] ^water1",
    "- [ ] Water [repeat:: every week when done] ^water1",
    "- [ ] Water [due:: 2026-13-40] [repeat:: every week] ^water1",
    "- [ ] Water ^water1",
])
def test_an_unknown_rule_or_date_creates_nothing(client, vault, monkeypatch, how, line):
    write(vault, f"## Tasks\n{line}\n")
    assert complete(how, client, monkeypatch).status_code == 200
    assert open_tasks(client) == []
    [task] = client.get("/api/tasks").json() or client.get("/api/archive").json()
    assert task["completed"] and task["recurring"] == (line.split("[repeat:: ")[1].split("]")[0]
                                                       if "[repeat::" in line else None)


@pytest.mark.parametrize("first", HOWS)
@pytest.mark.parametrize("second", HOWS)
def test_completing_twice_creates_one(client, vault, monkeypatch, first, second):
    write(vault, "## Tasks\n- [ ] Water [due:: 2026-03-04] [repeat:: every day] ^water1\n")
    complete(first, client, monkeypatch)
    complete(second, client, monkeypatch)
    assert len(open_tasks(client)) == (2 if second == "toggle" and first != "archive" else 1)
    assert [t["recurring"] for t in open_tasks(client)].count("every day") == 1


def test_unticking_and_ticking_again_creates_no_more(client, vault, monkeypatch):
    write(vault, "## Tasks\n- [ ] Water [due:: 2026-03-04] [repeat:: every day] ^water1\n")
    for _ in range(3):
        complete("toggle", client, monkeypatch)
    complete("archive", client, monkeypatch)
    [new] = open_tasks(client)
    assert new["due_date"] == "2026-03-05"


def test_two_archives_at_once_create_one(vault):
    write(vault, "## Tasks\n- [ ] Water [repeat:: every day] ^water1\n")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: vault_parser.archive_task("Inbox", "water1"), range(2)))
    assert (vault / "Inbox.md").read_text().count("[repeat::") == 1


@pytest.mark.parametrize("how", ["toggle", "archive"])
def test_subtasks_are_copied_unchecked(client, vault, monkeypatch, how):
    write(vault, "## Tasks\n- [ ] Clean [due:: 2026-03-04] [repeat:: every week] ^water1\n"
                 "  - [x] Floor [due:: 2026-03-03] [completion:: 2026-03-04] ^floor1\n"
                 "    - mop\n"
                 "  - [ ] Windows ^wind01\n")
    complete(how, client, monkeypatch)
    tasks = {t["title"]: t for t in open_tasks(client) if t["id"] not in ("water1", "wind01")}
    assert set(tasks) == {"Clean", "Floor", "Windows"}
    assert not {t["id"] for t in tasks.values()} & {"water1", "floor1", "wind01"}
    assert tasks["Floor"]["parent_id"] == tasks["Windows"]["parent_id"] == tasks["Clean"]["id"]
    assert tasks["Floor"]["due_date"] == "2026-03-10"
    assert tasks["Floor"]["comments"] == ["mop"]


@pytest.mark.parametrize("how", ["toggle", "archive"])
def test_a_recurring_subtask_stays_under_its_parent(client, vault, monkeypatch, how):
    write(vault, "## Home\n- [ ] Parent [section:: Home] ^parent\n"
                 "  - [ ] Water [repeat:: every day] ^water1\n")
    complete(how, client, monkeypatch)
    [new] = [t for t in open_tasks(client) if t["recurring"]]
    assert (new["parent_id"], new["section"]) == ("parent", "Home")


@pytest.mark.parametrize("path", ["water1/toggle", "Inbox/water1/archive"])
def test_the_answer_names_the_next_date(client, vault, path):
    write(vault, "## Tasks\n- [ ] Water [due:: 2026-03-04] [repeat:: every day] ^water1\n")
    assert client.post(f"/api/tasks/{path}").json()["next_due"] == "2026-03-05"


@pytest.mark.parametrize("how", HOWS)
def test_the_completion_is_logged_once(client, vault, monkeypatch, how):
    write(vault, "## Tasks\n- [ ] Water [priority:: 2] [repeat:: every day] ^water1\n")
    complete(how, client, monkeypatch)
    [logged] = client.get("/api/activity").json()
    assert {**logged, "id": None, "timestamp": None} == {
        "id": None, "timestamp": None, "action": "completed", "task_id": "water1", "task_title": "Water",
        "project": "Inbox", "details": {"priority": 2}}


def open_titles(client):
    return sorted(t["title"] for t in open_tasks(client))


def series(vault):
    """Every live recurrence rule in the vault."""
    return sum(path.read_text().count("[repeat::") for path in vault.rglob("*.md"))


@pytest.mark.parametrize("how", ["toggle", "archive"])
def test_a_finished_recurring_subtask_is_not_copied_again(client, vault, monkeypatch, how):
    write(vault, "## Tasks\n- [ ] Clean [due:: 2026-03-04] [repeat:: every week] ^parent\n"
                 "  - [ ] Floor [repeat:: every day] ^water1\n"
                 "    - mop\n")
    complete("toggle", client, monkeypatch)          # the subtask gets its successor
    complete(how, client, monkeypatch, "parent")     # then the parent does
    new = [t for t in open_tasks(client) if t["recurring"] == "every week"]
    children = [t for t in client.get("/api/tasks").json() if t["parent_id"] == new[0]["id"]]
    assert [(t["title"], t["completed"]) for t in children] == [("Floor", False)]
    assert series(vault) == 2  # the new parent's and its one subtask's


def test_history_is_still_known_after_edits_and_moves(client, vault, monkeypatch):
    write(vault, "## Tasks\n- [ ] Clean [repeat:: every week] ^parent\n  - [ ] Floor [repeat:: every day] ^water1\n")
    complete("toggle", client, monkeypatch)
    [old] = [t for t in client.get("/api/tasks").json() if t["id"] == "water1"]
    assert client.post("/api/tasks", json={**old, "title": "Floors"}).status_code == 200
    complete("toggle", client, monkeypatch, "water1")  # unticked, it is still the past one
    complete("toggle", client, monkeypatch, "parent")
    new = [t for t in open_tasks(client) if t["recurring"] == "every week"][0]
    assert [t["title"] for t in client.get("/api/tasks").json() if t["parent_id"] == new["id"]] == ["Floor"]


def test_history_written_elsewhere_is_not_copied(client, vault, monkeypatch):
    """Obsidian's Tasks plugin leaves the rule on the finished one."""
    write(vault, "## Tasks\n- [ ] Clean [repeat:: every week] ^parent\n"
                 "  - [ ] Floor [repeat:: every day] ^floor2\n"
                 "  - [x] Floor [repeat:: every day] [completion:: 2026-03-03] ^floor1\n")
    complete("toggle", client, monkeypatch, "parent")
    assert (vault / "Inbox.md").read_text().count("Floor") == 3


@pytest.mark.parametrize("how", ["toggle", "archive"])
def test_subtasks_of_the_completed_block_stop_repeating(client, vault, monkeypatch, how):
    write(vault, "## Tasks\n- [ ] Clean [repeat:: every week] ^water1\n"
                 "  - [ ] Floor #home [repeat:: every day] ^floor1\n"
                 "    - [ ] Corners [repeat:: every month] ^corner\n")
    complete(how, client, monkeypatch)
    assert series(vault) == 3  # only the next occurrence's three
    old = [t for t in client.get("/api/tasks").json() + client.get("/api/archive").json()
           if t["id"] in ("floor1", "corner")]
    assert [t["recurring"] for t in old] == [None, None]


@pytest.mark.parametrize("how", ["toggle", "archive"])
def test_tab_indented_children_are_copied(client, vault, monkeypatch, how):
    write(vault, "## Tasks\n- [ ] Clean [repeat:: every week] ^water1\n"
                 "\t- both floors\n"
                 "\t- [x] Mop [completion:: 2026-03-03] ^mop001\n"
                 "\t\t- hot water\n"
                 "- [ ] After ^after1\n")
    complete(how, client, monkeypatch)
    text = (vault / "Inbox.md").read_text()
    new = text.split("- [x] Clean")[0].split("- [ ] After")[0]
    assert "\t- both floors\n\t- [ ] Mop ^" in new and "\t\t- hot water\n" in new
    assert "mop001" not in new and "[completion::" not in new
    everything = "".join(p.read_text() for p in vault.rglob("*.md"))
    assert everything.count("both floors") == 2 and everything.count("hot water") == 2


def test_a_template_forgets_the_history(client, app_dirs):
    write(app_dirs.vault, "## Tasks\n- [ ] Water [repeat:: every day] ^water1\n")
    client.post("/api/tasks/water1/toggle")
    client.post("/api/templates/export", json={"project_name": "Inbox"})
    assert "repeated" not in (app_dirs.root / "templates" / "Inbox_template.md").read_text()
