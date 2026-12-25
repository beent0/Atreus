"""An archived subtask's time stays counted against its parent, as `[spent::]` on the parent's line (#278)."""
from backend.note import read_task_line, task_line

from test_api import ok, tasks
from test_time_estimates import put

PARENT = ("- [ ] Report [duration:: 4h] ^report\n"
          "    - [ ] Outline [duration:: 1h] ^outline\n"
          "    - [ ] Draft ^draft1")


def archive(client, task_id):
    ok(client.post(f"/api/tasks/Inbox/{task_id}/archive"))


def test_line_round_trip():
    line = "- [ ] Report [duration:: 4h] [spent:: 1h30m] ^report"
    task = read_task_line(line)
    assert (task["title"], task["spent"]) == ("Report", "1h30m")
    assert task_line({**task, "project": "Inbox"}) == line
    assert read_task_line("- [ ] Money [spent:: 40 euros] ^abc123")["title"] == "Money [spent:: 40 euros]"


def test_archiving_subtasks_adds_their_time_to_the_parent(client, vault):
    put(vault, PARENT)
    archive(client, "outline")
    assert tasks(client)["report"]["spent"] == "1h"
    archive(client, "draft1")  # no estimate: counted as 30m
    parent = tasks(client)["report"]
    assert (parent["duration"], parent["spent"]) == ("4h", "1h30m")


def test_a_subtask_with_its_own_subtasks_counts_whole(client, vault):
    put(vault, "- [ ] Report [duration:: 4h] ^report\n"
               "    - [ ] Draft [duration:: 1h] ^draft1\n"
               "        - [ ] Figures [duration:: 2h] ^figure")
    archive(client, "figure")
    assert tasks(client)["draft1"]["spent"] == "2h"
    assert tasks(client)["report"]["spent"] is None
    archive(client, "draft1")
    assert tasks(client)["report"]["spent"] == "2h"


def test_a_recurring_subtask_stays_counted_by_its_next_occurrence(client, vault):
    put(vault, "- [ ] Report [duration:: 4h] ^report\n"
               "    - [ ] Check [due:: 2026-03-04] [duration:: 1h] [repeat:: every day] ^check1")
    archive(client, "check1")
    assert tasks(client)["report"]["spent"] is None


def test_a_save_and_the_next_occurrence_of_the_parent(client, vault, make_task):
    put(vault, "- [ ] Report [due:: 2026-03-04] [duration:: 4h] [spent:: 1h] [repeat:: every day] ^report")
    # An app older than the field, or a stale copy, does not change it
    ok(client.post("/api/tasks", json=make_task(id="report", title="Report", duration="3h", spent=None,
                                                due_date="2026-03-04", recurring="every day")))
    assert tasks(client)["report"]["spent"] == "1h"
    ok(client.post("/api/tasks/report/toggle"))
    spent = sorted((t["completed"], t["spent"] or "") for t in tasks(client).values())
    assert spent == [(False, ""), (True, "1h")]
