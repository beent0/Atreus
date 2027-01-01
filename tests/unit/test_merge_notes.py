"""Joining the phone's and the server's notes (backend/merge_notes.py)."""
import pytest

from backend import merge_notes
from backend.merge_notes import merge
from backend.note import Note

BASE = """# Inbox

## Tasks
- [ ] Buy milk [due:: 2027-01-05] ^milk01
  - Two litres
- [ ] Call Ana [priority:: 2] ^ana001
    - [ ] Find the number ^numb01

## Home

Some prose.
- [ ] Paint ^paint1
"""


@pytest.fixture(autouse=True)
def joined_line_by_line(monkeypatch):
    """The way out for what cannot be joined would hide a mistake in the joining."""
    def refused(*_):
        raise AssertionError("joined side by side")
    monkeypatch.setattr(merge_notes, "_side_by_side", refused)


def joined(mine, theirs, base=BASE):
    return merge({"Inbox.md": base} if base else {}, {"Inbox.md": mine}, {"Inbox.md": theirs})


def tasks(merged, path="Inbox.md"):
    return {task["id"]: task for task in Note(merged.notes[path]).tasks("x")}


def test_what_one_side_changed_is_taken_to_the_byte():
    for changed in (BASE.replace("Buy milk", "Buy oat milk"), BASE.replace("- [ ] Paint ^paint1\n", ""),
                    BASE.replace("\n", "\r\n"), BASE + "\n\nMore.\n", BASE.replace("## Home\n\n", "## Home\n"),
                    BASE.replace("  - Two litres\n", "  - Three\n  - Or four\n")):
        assert joined(BASE, changed).notes == {"Inbox.md": changed}
        assert joined(changed, BASE).notes == {"Inbox.md": changed}


def test_each_side_adds_edits_and_deletes():
    mine = BASE.replace("## Tasks\n", "## Tasks\n\n- [ ] Mine ^mine01\n").replace("Call Ana", "Call Ana Maria")
    theirs = BASE.replace("## Tasks\n", "## Tasks\n\n- [ ] Theirs ^their1\n").replace("[priority:: 2]", "[priority:: 1]") \
        .replace("- [ ] Paint ^paint1\n", "")
    merged = joined(mine, theirs)
    found = tasks(merged)
    assert set(found) == {"mine01", "their1", "milk01", "ana001", "numb01"}
    assert (found["ana001"]["title"], found["ana001"]["priority"]) == ("Call Ana Maria", 1)
    assert found["numb01"]["parent_id"] == "ana001" and "Some prose." in merged.notes["Inbox.md"]
    assert merged.conflicts == [] and merged.removed_here == ["Paint"] and merged.removed_there == []


def test_a_field_both_changed_stays_mine_and_is_told():
    merged = joined(BASE.replace("2027-01-05", "2027-01-06"), BASE.replace("2027-01-05", "2027-01-07"))
    assert tasks(merged)["milk01"]["due_date"] == "2027-01-06"
    [conflict] = merged.conflicts
    assert conflict["id"] == "milk01" and conflict["fields"][0]["theirs"]["due_date"] == "2027-01-07"


def test_a_change_wins_over_a_delete_and_keeps_what_was_with_it():
    gone = BASE.replace("- [ ] Buy milk [due:: 2027-01-05] ^milk01\n  - Two litres\n", "")
    for mine, theirs in ((gone, BASE.replace("Buy milk", "Buy oat milk")), (BASE.replace("Buy milk", "Buy oat milk"), gone)):
        task = tasks(joined(mine, theirs))["milk01"]
        assert task["title"] == "Buy oat milk" and task["comments"] == ["Two litres"]


def test_a_subtask_added_to_a_deleted_task_brings_it_back():
    gone = BASE.replace("- [ ] Call Ana [priority:: 2] ^ana001\n    - [ ] Find the number ^numb01\n", "")
    added = BASE.replace("^numb01\n", "^numb01\n    - [ ] Write it down ^write1\n")
    found = tasks(joined(gone, added))
    assert found["write1"]["parent_id"] == "ana001" and "numb01" not in found


def test_comments_of_both_sides_are_kept():
    task = tasks(joined(BASE.replace("Two litres", "Two litres\n  - Mine"), BASE.replace("Two litres", "Three litres")))["milk01"]
    assert set(task["comments"]) == {"Mine", "Three litres"}


def archived(line):
    return f"# Archive - Inbox\n\n## Tasks\n\n{line}\n"


def test_a_task_completed_here_and_edited_there_is_both():
    mine = {"Inbox.md": BASE.replace("- [ ] Buy milk [due:: 2027-01-05] ^milk01\n  - Two litres\n", ""),
            "Archive/Inbox.md": archived("- [x] Buy milk [due:: 2027-01-05] [completion:: 2027-01-04] ^milk01\n  - Two litres")}
    theirs = {"Inbox.md": BASE.replace("Buy milk", "Buy oat milk")}
    for merged in (merge({"Inbox.md": BASE}, mine, theirs), merge({"Inbox.md": BASE}, theirs, mine)):
        assert "milk01" not in tasks(merged)
        task = tasks(merged, "Archive/Inbox.md")["milk01"]
        assert task["title"] == "Buy oat milk" and task["completed"] and task["comments"] == ["Two litres"]


def test_a_subtask_added_to_a_task_completed_elsewhere_is_still_to_be_done():
    block = "- [ ] Call Ana [priority:: 2] ^ana001\n    - [ ] Find the number ^numb01\n"
    done = {"Inbox.md": BASE.replace(block, ""), "Archive/Inbox.md": archived(
        "- [x] Call Ana [priority:: 2] [completion:: 2027-01-04] ^ana001\n    - [ ] Find the number ^numb01")}
    added = {"Inbox.md": BASE.replace(block, block + "    - [ ] Write it down ^write1\n")}
    for merged in (merge({"Inbox.md": BASE}, done, added), merge({"Inbox.md": BASE}, added, done)):
        assert tasks(merged)["write1"]["parent_id"] is None and "ana001" not in tasks(merged)


REPEATS = "# Inbox\n\n## Tasks\n- [ ] Run [due:: 2027-01-01] [repeat:: every day] ^run001\n    - [ ] Stretch ^stre01\n"


def ran(due, new, extra=""):
    return {"Inbox.md": f"# Inbox\n\n## Tasks\n- [ ] Run [due:: {due}] [repeat:: every day]{extra} ^{new}\n    - [ ] Stretch ^s{new[1:]}\n",
            "Archive/Inbox.md": archived("- [x] Run [due:: 2027-01-01] [completion:: 2027-01-01] [repeated:: yes] ^run001\n"
                                         "    - [ ] Stretch ^stre01")}


def test_a_repeating_task_completed_on_both_sides_comes_round_once():
    merged = merge({"Inbox.md": REPEATS}, ran("2027-01-02", "aaaaaa"), ran("2027-01-03", "bbbbbb", " [priority:: 1]"))
    found = tasks(merged)
    assert set(found) == {"aaaaaa", "saaaaa"} and merged.conflicts == []
    assert found["aaaaaa"]["due_date"] == "2027-01-03"
    assert found["saaaaa"]["parent_id"] == "aaaaaa"


def test_an_edit_of_a_repeating_task_completed_elsewhere_reaches_the_next_one():
    edited = {"Inbox.md": REPEATS.replace("Run", "Run 5 km").replace("^stre01\n", "^stre01\n    - [ ] Shoes ^shoes1\n")}
    for mine, theirs in ((ran("2027-01-02", "aaaaaa"), edited), (edited, ran("2027-01-02", "aaaaaa"))):
        found = tasks(merge({"Inbox.md": REPEATS}, mine, theirs))
        assert found["aaaaaa"]["title"] == "Run 5 km" and found["shoes1"]["parent_id"] == "aaaaaa"


def test_moved_by_one_and_edited_by_the_other():
    moved = {"Inbox.md": BASE.replace("- [ ] Call Ana [priority:: 2] ^ana001\n    - [ ] Find the number ^numb01\n", ""),
             "Work.md": "# Work\n\n## Tasks\n\n- [ ] Call Ana [priority:: 2] ^ana001\n    - [ ] Find the number ^numb01\n"}
    merged = merge({"Inbox.md": BASE}, {"Inbox.md": BASE.replace("Find the number", "Ask for the number")}, moved)
    found = tasks(merged, "Work.md")
    assert found["numb01"]["title"] == "Ask for the number" and found["numb01"]["parent_id"] == "ana001"
    assert "ana001" not in tasks(merged)


def test_copies_that_never_met_are_joined_without_deleting():
    mine = "# Inbox\n\n## Tasks\n- [ ] Same ^aaaaaa\n- [ ] Mine ^mine01\n- [ ] Known [priority:: 1] ^known1\n"
    theirs = "# Inbox\n\n## Tasks\n- [ ] Same ^bbbbbb\n- [ ] Theirs ^their1\n- [ ] Known [priority:: 2] ^known1\n"
    merged = joined(mine, theirs, base=None)
    assert set(tasks(merged)) == {"aaaaaa", "mine01", "their1", "known1"}
    assert tasks(merged)["known1"]["priority"] == 1 and len(merged.conflicts) == 1


def test_the_same_id_in_two_notes_names_two_tasks():
    base = {"A.md": "- [ ] One ^same01\n", "B.md": "- [ ] Two ^same01\n"}
    merged = merge(base, {**base, "A.md": "- [ ] One more ^same01\n"}, {"A.md": base["A.md"]})
    assert merged.notes == {"A.md": "- [ ] One more ^same01\n"} and merged.removed_here == ["Two"]


def test_a_deleted_project_keeps_only_what_was_changed_in_it():
    merged = merge({"Inbox.md": BASE}, {"Inbox.md": BASE.replace("Paint", "Paint it blue")}, {})
    assert set(tasks(merged)) == {"paint1"} and len(merged.removed_here) == 3


def test_the_logbook_and_the_year():
    log = "# 2027\n\n## 2027-01-01\nRested.\n\n## 2027-01-03\nRan.\n"
    year = "# 2027\n\n## Spans\n- 2027-02-12 → 2027-02-18 Ski trip ^span01\n"
    merged = merge({"Logbook/2027.md": log, "Year/2027.md": year},
                   {"Logbook/2027.md": log.replace("Rested.", "Rested well."), "Year/2027.md": year.replace("Ski trip", "Ski")},
                   {"Logbook/2027.md": log.replace("## 2027-01-03", "## 2027-01-02\nRead.\n\n## 2027-01-03"),
                    "Year/2027.md": year.replace("02-18", "02-19")})
    assert merged.notes["Logbook/2027.md"] == "# 2027\n\n## 2027-01-01\nRested well.\n\n## 2027-01-02\nRead.\n\n## 2027-01-03\nRan.\n"
    assert merged.notes["Year/2027.md"].count("^span01") == 1 and "Ski ^span01" in merged.notes["Year/2027.md"]
    assert merged.conflicts[0]["fields"][0]["theirs"].endswith("02-19 Ski trip ^span01")


def test_a_task_outdented_here_and_edited_there():
    mine = BASE.replace("    - [ ] Find the number ^numb01", "- [ ] Find the number ^numb01")
    task = tasks(joined(mine, BASE.replace("Find the number", "Ask for it")))["numb01"]
    assert task["title"] == "Ask for it" and task["parent_id"] is None


def test_a_comment_and_a_subtask_added_to_one_task():
    sub = BASE.replace("  - Two litres\n", "  - Two litres\n  - [ ] Bring a bag ^bag001\n")
    for mine, theirs in ((sub, BASE.replace("Two litres", "Two litres\n  - Oat")), (BASE.replace("Two litres", "Two litres\n  - Oat"), sub)):
        found = tasks(joined(mine, theirs))
        assert found["milk01"]["comments"] == ["Two litres", "Oat"] and found["bag001"]["parent_id"] == "milk01"


def test_a_task_that_was_in_two_notes_and_left_a_different_one_on_each_side_is_kept():
    base = {"Inbox.md": "- [ ] Twice ^twice1\n", "Work.md": "- [ ] Twice ^twice1\n"}
    merged = merge(base, {"Inbox.md": base["Inbox.md"], "Work.md": "# Work\n"}, {"Inbox.md": "# Inbox\n", "Work.md": base["Work.md"]})
    assert "".join(merged.notes.values()).count("^twice1") == 1


def test_subtasks_indented_in_two_ways_stay_side_by_side():
    base = "- [ ] Top ^top001\n"
    for mine, theirs in ((f"{base}  - [ ] Two ^two001\n", f"{base}    - [ ] Four ^four01\n\t\t- Said\n"),
                         (f"{base}    - [ ] Four ^four01\n\t\t- Said\n", f"{base}  - [ ] Two ^two001\n")):
        found = tasks(joined(mine, theirs, base))
        assert found["two001"]["parent_id"] == found["four01"]["parent_id"] == "top001"
        assert found["four01"]["comments"] == ["Said"]
