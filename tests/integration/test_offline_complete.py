"""A tick kept on a device counts on the day it was made, once (#333, slice 4)."""
from datetime import date, timedelta

import pytest

from backend import activity_db

BASE = {"title": "Water the plants", "priority": 4, "due_date": None, "due_time": None, "deadline": None,
        "is_deadline": False, "recurring": None, "duration": None, "labels": [], "comments": [], "completed": False}
DAILY = "[repeat:: every day] [due:: 2026-03-01]"
DAILY_BASE = {"recurring": "every day", "due_date": "2026-03-01"}


def write(vault, *lines):
    (vault / "Inbox.md").write_text("# Inbox\n\n## Tasks\n" + "".join(f"{line}\n" for line in lines))


@pytest.fixture(autouse=True)
def notes(vault):
    write(vault, "- [ ] Water the plants ^plant1", "- [ ] Sweep ^sweep1")


@pytest.fixture
def in_place(app_dirs):
    activity_db.set_setting("auto_archive_completed", "false")


def change(kind="complete", change_id="change-0000000001", day="2026-03-03", task_id="plant1", **base):
    return {"change_id": change_id, "kind": kind, "task": {"id": task_id, "project": "Inbox"},
            "base": {**BASE, **base}, "day": day}


def send(client, **fields):
    return client.post("/api/changes", json=change(**fields))


def inbox(vault):
    return (vault / "Inbox.md").read_text()


def archive(vault):
    path = vault / "Archive/Inbox.md"
    return path.read_text() if path.exists() else ""


def actions():
    return [a["action"] for a in activity_db.get_activity_log()]


def test_a_tick_archives_the_task_with_the_day_it_was_made(client, vault):
    result = send(client).json()
    assert (result["status"], result["archived"], result["next_due"]) == ("success", True, None)
    assert "plant1" not in inbox(vault) and "Sweep" in inbox(vault)
    assert "- [x] Water the plants [completion:: 2026-03-03]" in archive(vault)
    assert actions() == ["completed"]


def test_a_tick_stays_in_the_note_where_completed_tasks_do(client, vault, in_place):
    result = send(client).json()
    assert (result["archived"], result["task"]["completed"]) == (False, True)
    assert "- [x] Water the plants [completion:: 2026-03-03] ^plant1" in inbox(vault)
    assert archive(vault) == ""


@pytest.mark.parametrize("archived", [True, False])
def test_the_next_occurrence_is_counted_from_the_day_of_the_tick(client, vault, archived):
    activity_db.set_setting("auto_archive_completed", str(archived).lower())
    write(vault, f"- [ ] Water the plants {DAILY} ^plant1")
    assert send(client, **DAILY_BASE).json()["next_due"] == "2026-03-04"
    assert inbox(vault).count("- [ ] Water the plants") == 1
    assert "[due:: 2026-03-04]" in inbox(vault)
    assert "[completion:: 2026-03-03]" in (archive(vault) if archived else inbox(vault))


@pytest.mark.parametrize("archived", [True, False])
@pytest.mark.parametrize("change_id", ["change-0000000001", "change-0000000002"])
def test_sent_again_or_ticked_elsewhere_it_repeats_once(client, vault, archived, change_id):
    """The second ID is as after an answer lost before it was recorded, or a tick on another device."""
    activity_db.set_setting("auto_archive_completed", str(archived).lower())
    write(vault, f"- [ ] Water the plants {DAILY} ^plant1")
    send(client, **DAILY_BASE)
    before = inbox(vault), archive(vault)
    result = send(client, change_id=change_id, **DAILY_BASE)
    assert result.status_code == 200 and result.json()["archived"] is archived
    assert (inbox(vault), archive(vault)) == before
    assert actions() == ["completed"]


def test_a_repeating_task_whose_date_moved_is_asked_about(client, vault):
    write(vault, "- [ ] Water the plants [repeat:: every day] [due:: 2026-03-09] ^plant1")
    before = inbox(vault)
    answer = send(client, **DAILY_BASE)
    assert (answer.status_code, answer.json()["state"]) == (409, "moved")
    assert "2026-03-09" in answer.json()["detail"]
    assert inbox(vault) == before and actions() == []
    # Asked for all the same, on what the note says now
    again = send(client, change_id="change-0000000002", **{**DAILY_BASE, **answer.json()["theirs"]})
    assert again.json()["next_due"] == "2026-03-10"


def test_a_task_that_does_not_repeat_is_ticked_whatever_its_date(client, vault):
    write(vault, "- [ ] Water all the plants [due:: 2026-03-09] ^plant1")
    assert send(client).status_code == 200
    assert "- [x] Water all the plants" in archive(vault)


@pytest.mark.parametrize("kind", ["complete", "reopen"])
def test_a_task_that_is_gone_is_asked_about(client, vault, kind):
    write(vault, "- [ ] Sweep ^sweep1")
    before = inbox(vault)
    answer = send(client, kind=kind)
    assert (answer.status_code, answer.json()["state"]) == (409, "gone")
    assert (inbox(vault), archive(vault)) == (before, "")


def test_reopening_unticks_the_task_once(client, vault, in_place):
    write(vault, "- [x] Water the plants [completion:: 2026-03-01] ^plant1")
    result = send(client, kind="reopen", completed=True).json()
    assert result["task"]["completed"] is False
    assert "- [ ] Water the plants ^plant1" in inbox(vault)
    send(client, kind="reopen", completed=True, change_id="change-0000000002")
    assert actions() == ["uncompleted"]


def test_a_subtask_of_a_repeating_task_is_only_ticked(client, vault):
    write(vault, f"- [ ] Garden {DAILY} ^garden", "    - [ ] Water the plants ^plant1")
    result = send(client).json()
    assert result["archived"] is False
    assert "    - [x] Water the plants [completion:: 2026-03-03] ^plant1" in inbox(vault)


@pytest.mark.parametrize("day", [None, "2199-01-01"])
def test_with_no_day_or_one_not_yet_come_it_counts_today(client, vault, day):
    send(client, day=day)
    assert f"[completion:: {date.today()}]" in archive(vault)


def test_the_day_may_be_tomorrow_as_the_device_may_be_east_of_the_server(client, vault):
    tomorrow = str(date.today() + timedelta(days=1))
    send(client, day=tomorrow)
    assert f"[completion:: {tomorrow}]" in archive(vault)


@pytest.mark.parametrize("fields", [{"day": "yesterday"}, {"day": "2026-02-30"}, {"base": None}])
def test_what_cannot_be_applied_is_refused(client, vault, fields):
    before = inbox(vault)
    assert client.post("/api/changes", json={**change(), **fields}).status_code == 422
    assert inbox(vault) == before


@pytest.mark.parametrize("kind", ["add", "edit"])
def test_an_add_and_an_edit_still_need_their_values(client, kind):
    assert client.post("/api/changes", json=change(kind=kind)).status_code == 422
