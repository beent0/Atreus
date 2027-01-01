"""A phone and its server keeping the same tasks: backend/phone_sync.py with backend/routes/copies.py."""
import contextlib
import json
import random
import re

import pytest
from fastapi import HTTPException
from two_places import CutOff, Place, Sync, cut_off_after

from backend import activity_db, note_copies, phone_sync, task_service, vault_parser
from backend.note_copies import CannotCopy
from backend.routes import backups, copies

INBOX = "# Inbox\n\n## Tasks\n- [ ] Milk [due:: 2027-01-05] ^milk01\n- [ ] Ana ^ana001\n"


@pytest.fixture
def places(tmp_path):
    return Place(tmp_path / "phone"), Place(tmp_path / "server")


@pytest.fixture
def both(places):
    """A phone and a server that have met."""
    phone, server = places
    phone.write("Inbox.md", INBOX)
    sync = Sync(phone, server)
    sync.until_same()
    return phone, server, sync


def test_a_new_server_gets_everything_the_phone_has(places):
    phone, server = places
    for name in ("Inbox.md", "Home/Garden.md", "Archive/Inbox.md", "Year/2027.md", "Logbook/2027.md"):
        phone.write(name, INBOX.replace("01", name[0] + "1"))
    (phone.root / "templates").mkdir()
    (phone.root / "templates" / "Trip_template.md").write_text("- [ ] Pack\n")
    with phone:
        activity_db.set_setting("saved_filters", '[{"name": "Soon", "query": "due < 3d"}]')
    Sync(phone, server).until_same()
    assert server.notes() == phone.notes() and len(server.notes()) == 6
    with server:
        assert json.loads(activity_db.get_setting("saved_filters"))[0]["name"] == "Soon"


def test_a_new_phone_gets_everything_the_server_has(places):
    phone, server = places
    server.write("Inbox.md", INBOX)
    with server:
        activity_db.set_setting("week_start", "sunday")
    Sync(phone, server).until_same()
    with phone:
        assert phone.notes()["Inbox.md"] == INBOX and activity_db.get_setting("week_start") == "sunday"


def test_two_that_both_have_tasks_are_joined_after_a_backup_of_each(places):
    phone, server = places
    phone.write("Inbox.md", INBOX)
    server.write("Inbox.md", INBOX.replace("Ana", "Bruno").replace("ana001", "bruno1"))
    Sync(phone, server).until_same()
    assert {"^milk01", "^ana001", "^bruno1"} <= set(server.notes()["Inbox.md"].split())
    assert len(phone.backups()) == len(server.backups()) == 1


def test_changes_on_both_sides_reach_the_other(both):
    phone, server, sync = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))
    server.write("Inbox.md", INBOX.replace("2027-01-05", "2027-01-08").replace("- [ ] Ana ^ana001\n", ""))
    sync.until_same()
    assert phone.notes()["Inbox.md"] == "# Inbox\n\n## Tasks\n- [ ] Oat milk [due:: 2027-01-08] ^milk01\n"
    assert sync.conflicts == []


@pytest.mark.parametrize("use_server, kept", [(True, "2027-01-08"), (False, "2027-01-07")])
def test_what_both_changed_is_asked_about_and_the_answer_reaches_both(both, use_server, kept):
    phone, server, sync = both
    phone.write("Inbox.md", INBOX.replace("2027-01-05", "2027-01-07"))
    server.write("Inbox.md", INBOX.replace("2027-01-05", "2027-01-08"))
    sync.until_same()
    assert "2027-01-07" in server.notes()["Inbox.md"]
    with phone:
        [conflict] = phone_sync.conflicts()
        assert conflict["title"] == "Milk" and phone_sync.decide(conflict["number"], use_server)
        assert phone_sync.conflicts() == []
    sync.until_same()
    assert kept in server.notes()["Inbox.md"]


def test_a_task_moved_on_both_sides_can_go_where_the_server_had_it(both):
    phone, server, sync = both
    for place, section in ((phone, "Shop"), (server, "Town")):
        place.write("Inbox.md", f"# Inbox\n\n## Tasks\n- [ ] Ana ^ana001\n\n## {section}\n- [ ] Milk [due:: 2027-01-05] ^milk01\n")
    sync.until_same()
    with phone:
        phone_sync.decide(phone_sync.conflicts()[0]["number"], True)
        assert vault_parser.find_task(vault_parser.get_all_tasks(), "milk01")["section"] == "Town"


def test_an_answer_lost_on_the_way_changes_nothing(both):
    phone, server, sync = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))

    def lost(step):
        if step == "sent":
            raise CutOff
    sync.between = lost
    with pytest.raises(CutOff):
        sync.round()
    sync.between = lambda step: None
    with phone:
        vault_parser.delete_task("Inbox", "milk01")
    sync.until_same()
    assert "milk01" not in server.notes()["Inbox.md"]


@pytest.mark.parametrize("writes", range(5))
@pytest.mark.parametrize("side", ["phone", "server"])
def test_a_crash_while_a_moved_task_is_written_leaves_it_once(both, side, writes):
    phone, server, sync = both
    other, here = (server, phone) if side == "phone" else (phone, server)
    with other:
        task = vault_parser.find_task(vault_parser.get_all_tasks(), "ana001")
        vault_parser.save_task({**task, "project": "Work"}, "Inbox")
    with contextlib.suppress(CutOff), cut_off_after(writes):
        sync.round()
    with phone:
        phone_sync.finish()
    with server:
        note_copies.finish_writing()
    for place in (phone, server):
        assert "".join(place.notes().values()).count("^ana001") == 1
    sync.until_same()
    assert "^ana001" in here.notes()["Work.md"]


def many(count):
    return "# Inbox\n\n## Tasks\n" + "".join(f"- [ ] Task {i} ^task{i:02}\n" for i in range(count))


@pytest.mark.parametrize("emptied", ["phone", "server"])
def test_much_deleted_at_once_is_asked_about_and_can_be_kept(places, emptied):
    phone, server = places
    phone.write("Inbox.md", many(12))
    sync = Sync(phone, server)
    sync.until_same()
    (phone if emptied == "phone" else server).write("Inbox.md", "# Inbox\n\n## Tasks\n")
    assert sync.round() == "ask" and sync.asked[0]["count"] == 12
    assert sorted(len(place.notes()["Inbox.md"]) for place in places) == [18, len(many(12))]
    sync.round("keep")
    sync.until_same()
    assert server.notes()["Inbox.md"].count("- [ ]") == 12


def test_much_deleted_at_once_is_deleted_when_that_is_the_answer(places):
    phone, server = places
    phone.write("Inbox.md", many(12))
    sync = Sync(phone, server)
    sync.until_same()
    phone.write("Inbox.md", many(1))
    assert sync.round() == "ask"
    sync.round("delete")
    sync.until_same()
    assert server.notes()["Inbox.md"].count("- [ ]") == 1


def test_an_emptied_folder_is_a_new_server_and_is_filled_again(both):
    phone, server, sync = both
    (server.vault / "Inbox.md").unlink()
    (server.vault / note_copies.IDENTITY).unlink()
    sync.until_same()
    assert server.notes()["Inbox.md"] == INBOX


def test_a_server_put_back_to_an_older_day_gets_the_rest_again(both):
    phone, server, sync = both
    older = {name: (server.vault / name).read_text() for name in ("Inbox.md", note_copies.IDENTITY)}
    phone.write("Inbox.md", INBOX + "- [ ] New ^new001\n")
    sync.until_same()
    for name, text in older.items():
        server.write(name, text)
    sync.until_same()
    assert "^new001" in phone.notes()["Inbox.md"]


@pytest.mark.parametrize("side", ["phone", "server"])
def test_a_backup_restored_on_either_side_deletes_nothing_made_since(both, side, monkeypatch):
    phone, server, sync = both
    here = phone if side == "phone" else server
    monkeypatch.setenv("ATREUS_ON_DEVICE", "1" if side == "phone" else "")
    with here:
        backup = backups.create_zip_backup()
    phone.write("Inbox.md", INBOX + "- [ ] New ^new001\n")
    sync.until_same()
    with here:
        backups.restore_backup({"filename": backup})
    assert "^new001" not in here.notes()["Inbox.md"]
    sync.until_same()
    assert "^new001" in server.notes()["Inbox.md"]


def test_another_server_is_joined_and_nothing_is_deleted_on_it(both, tmp_path):
    phone, _, _ = both
    other = Place(tmp_path / "other")
    other.write("Work.md", "# Work\n\n## Tasks\n- [ ] Report ^rep001\n")
    Sync(phone, other).until_same()
    assert "^rep001" in phone.notes()["Work.md"] and "^milk01" in other.notes()["Inbox.md"]


def test_no_clock_is_compared(both, monkeypatch):
    phone, server, sync = both
    server.write("Inbox.md", INBOX.replace("Milk", "From a server far behind"))
    import os
    os.utime(server.vault / "Inbox.md", (0, 0))
    sync.until_same()
    assert "far behind" in phone.notes()["Inbox.md"]


def test_an_edit_on_the_server_while_a_phone_sends_is_not_written_over(both):
    phone, server, sync = both
    phone.write("Inbox.md", INBOX.replace("Milk", "Oat milk"))
    sync.between = lambda step: step == "send" and server.write("Inbox.md", INBOX.replace("Ana", "Ana Maria"))
    with pytest.raises(HTTPException) as refused:
        sync.round()
    assert refused.value.status_code == 409
    sync.between = lambda step: None
    sync.until_same()
    assert "Oat milk" in server.notes()["Inbox.md"] and "Ana Maria" in phone.notes()["Inbox.md"]


def test_a_task_moved_by_a_phone_and_archived_on_the_server_meanwhile_is_there_once(both):
    phone, server, sync = both
    with phone:
        task = vault_parser.find_task(vault_parser.get_all_tasks(), "ana001")
        vault_parser.save_task({**task, "project": "Work"}, "Inbox")

    def archived(step):
        if step == "send":
            with server:
                vault_parser.archive_task("Inbox", "ana001")
    sync.between = archived
    with contextlib.suppress(HTTPException):
        sync.round()
    sync.between = lambda step: None
    sync.until_same()
    assert "".join(server.notes().values()).count("^ana001") == 1


def test_another_version_is_refused_before_anything_is_written(both):
    phone, server, sync = both
    with server:
        there = copies.describe_copy()
    with phone, pytest.raises(CannotCopy, match="app needs an update"):
        phone_sync.compare({**there, "version": note_copies.VERSION + 1})


def test_a_note_that_is_not_text_stays_where_it_is(both):
    phone, server, sync = both
    (server.vault / "Odd.md").write_bytes(b"- [ ] \xff\xfe\n")
    phone.write("Inbox.md", INBOX + "- [ ] New ^new001\n")
    sync.round()
    assert (server.vault / "Odd.md").read_bytes() == b"- [ ] \xff\xfe\n" and "^new001" in server.notes()["Inbox.md"]


@pytest.mark.parametrize("name", ["../out.md", "/tmp/out.md", "Inbox.txt", ".hidden.md", "Year/../../out.md", "a\\b.md"])
def test_a_name_outside_the_vault_is_refused(places, name):
    _, server = places
    with server:
        there = copies.describe_copy()
        with pytest.raises(HTTPException) as refused:
            copies.take_notes(copies.SentCopy(vault=there["vault"], notes={name: {"was": None, "text": "x"}}))
    assert refused.value.status_code == 422


def test_only_the_phone_answers_for_the_phone(client):
    assert client.get("/api/phone-sync/conflicts").status_code == 404
    assert client.get("/api/copies").json()["version"] == 1


# ----------------- Random days -----------------

class Days:
    """What people do on two phones and the server's own page, with every word typed marked."""

    def __init__(self, seed, places):
        self.random, self.places, self.count = random.Random(seed), places, 0
        self.typed, self.deleted = set(), set()

    def edit(self, times):
        for _ in range(times):
            with self.random.choice(self.places):
                self.count += 1
                self._edit(f"word{self.count}x")

    def _edit(self, word):
        pick, projects = self.random.choice, ["Inbox", "Work", "A/B"]
        tasks = vault_parser.get_all_tasks()
        task = pick(tasks) if tasks else None
        kind = pick(["add", "add", "comment", "comment", "title", "done", "done", "delete", "subtask", "move", "reopen"])
        new = {"id": vault_parser.generate_block_id(), "title": word, "comments": [word], "completed": False, "priority": 4,
               "labels": [], "recurring": pick([None, "every day"])}
        if kind == "add" or not task:
            task_service.save({**new, "project": pick(projects), "section": pick(["Default", "Home"])})
            self.typed.add(word)
        elif kind == "comment":
            task_service.save({**task, "comments": task["comments"] + [word]}, task["project"])
            self.typed.add(word)
        elif kind == "title":
            task_service.save({**task, "title": f"Renamed {self.count}"}, task["project"])
        elif kind == "done":
            task_service.archive(task["project"], task["id"])
        elif kind == "delete":
            note = vault_parser.read_note(vault_parser.project_file(task["project"]))
            self.deleted.update(re.findall(r"word\d+x", "\n".join(note.block(vault_parser.block_id(task["id"])))))
            vault_parser.delete_task(task["project"], task["id"])
        elif kind == "subtask":
            with contextlib.suppress(vault_parser.NoParent):
                task_service.add_subtask(task["project"], task["id"], new)
                self.typed.add(word)
        elif kind == "move":
            task_service.save({**task, "project": pick(projects), "section": pick(["Default", "Shed"])}, task["project"])
        elif done := vault_parser.get_archived_tasks():
            done = pick(done)
            vault_parser.unarchive_task(done["project"], done["id"])


@pytest.mark.parametrize("seed", range(40))
def test_nothing_typed_is_lost_on_random_days(tmp_path, seed, monkeypatch):
    """Edits on two phones and the server, rounds that are cut off anywhere, edits in between."""
    monkeypatch.setattr("os.fsync", lambda fd: None)
    monkeypatch.setattr("backend.merge_notes._side_by_side", None)  # the way out must not be needed
    random.seed(seed)
    phone, server, second = places = [Place(tmp_path / name) for name in ("phone", "server", "second")]
    days, syncs = Days(seed, places), [Sync(phone, server), Sync(second, server)]
    days.edit(5)
    for _ in range(5):
        days.edit(days.random.randrange(5))
        sync, trouble = days.random.choice(syncs), days.random.choice([None, "lost", "edit", "cut"])
        at = days.random.choice(["compare", "read", "join", "send", "sent"])

        def between(step):
            if step == at and trouble == "lost":
                raise CutOff
            if step == at and trouble == "edit":
                days.edit(2)
        sync.between = between
        with contextlib.suppress(CutOff, HTTPException):
            with cut_off_after(days.random.randrange(5) if trouble == "cut" else 1000):
                sync.round("delete")
        sync.between = lambda step: None
        with sync.phone:  # both start again
            phone_sync.finish()
        with server:
            note_copies.finish_writing()
    for _ in range(8):
        if [sync.round("delete") for sync in syncs] == ["same", "same"]:
            break
    assert phone.notes() == server.notes() == second.notes()
    text = "\n".join(phone.notes().values())
    assert {word for word in days.typed - days.deleted if word not in text} == set()
    ids = re.findall(r"- \[.\] .*(\^\w+)", text)
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("writes", range(4))
@pytest.mark.parametrize("act", ["move", "archive", "unarchive"])
def test_a_task_is_in_one_note_after_a_crash_while_it_goes_to_another(places, act, writes, monkeypatch):
    phone, _ = places
    phone.write("Inbox.md", INBOX)
    with phone:
        if act == "unarchive":
            vault_parser.archive_task("Inbox", "ana001")
        left, write = [writes], vault_parser.write_atomic

        def counted(*args, **kwargs):
            if not left[0]:
                raise CutOff
            left[0] -= 1
            return write(*args, **kwargs)
        monkeypatch.setattr(vault_parser, "write_atomic", counted)
        with contextlib.suppress(CutOff):
            if act == "move":
                task = vault_parser.find_task(vault_parser.get_all_tasks(), "ana001")
                vault_parser.save_task({**task, "project": "Work"}, "Inbox")
            else:
                {"archive": vault_parser.archive_task, "unarchive": vault_parser.unarchive_task}[act]("Inbox", "ana001")
        monkeypatch.setattr(vault_parser, "write_atomic", write)
        note_copies.finish_writing()  # as the next start does
    assert "".join(phone.notes().values()).count("^ana001") == 1
