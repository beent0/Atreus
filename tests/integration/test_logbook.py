"""The logbook (#169): an entry for each day, kept in Logbook/YYYY.md."""
from datetime import date, timedelta

import pytest

DAY = "2025-12-22"


def read(client, day=DAY):
    response = client.get(f"/api/logbook/{day}")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def write(client):
    def send(text, day=DAY, was="", expect=200):
        response = client.put(f"/api/logbook/{day}", json={"text": text, "was": was})
        assert response.status_code == expect, response.text
        return response.json()
    return send


@pytest.fixture
def note(vault):
    path = vault / "Logbook/2025.md"
    path.parent.mkdir()
    return path


def test_reading_an_empty_day_writes_nothing(client, vault):
    assert read(client) == {"day": DAY, "text": "", "done": []}
    assert not (vault / "Logbook").exists()


def test_an_entry_is_plain_text_under_its_day(client, vault, write):
    write("Built the Year.\n\nLesson:: Name the big thing first.\n")
    assert (vault / "Logbook/2025.md").read_text() == (
        "# 2025\n\n## 2025-12-22\nBuilt the Year.\n\nLesson:: Name the big thing first.\n")
    assert read(client)["text"] == "Built the Year.\n\nLesson:: Name the big thing first."


def test_an_earlier_day_goes_in_its_place(client, vault, write):
    write("Third", "2025-12-23")
    write("First", "2025-12-21")
    write("Second", "2025-12-22")
    assert (vault / "Logbook/2025.md").read_text() == (
        "# 2025\n\n## 2025-12-21\nFirst\n\n## 2025-12-22\nSecond\n\n## 2025-12-23\nThird\n")
    write("Second, again", "2025-12-22", was="Second")
    assert [read(client, f"2025-12-{d}")["text"] for d in (21, 22, 23)] == ["First", "Second, again", "Third"]


def test_each_year_has_its_own_note(vault, write):
    write("Snow", "2025-12-31")
    write("More snow", "2026-01-01")
    assert sorted(p.name for p in (vault / "Logbook").iterdir()) == ["2025.md", "2026.md"]


HAND = ("---\ntags: [diary]\n---\nMy own words.\n\n## 2025-12-20\n  indented\n\n\n### Snow\n- [ ] not a task 📅 2025-01-01\n"
        "```\n## 2025-12-22\n```\n\n## Ideas\nmine\n\n## 2025-12-24\nLast  \n\n\n## 2025-02-30\nno such day\n")


def test_what_was_written_by_hand_is_kept(client, note, write):
    note.write_text(HAND)
    assert read(client)["text"] == ""  # its heading above is inside a code block
    snow = read(client, "2025-12-20")["text"]
    assert snow.startswith("  indented\n\n\n### Snow") and snow.endswith("```")
    assert read(client, "2025-12-24")["text"] == "Last"
    write("New")
    head, tail = HAND.split("## Ideas")
    assert note.read_text() == head + "## 2025-12-22\nNew\n\n## Ideas" + tail
    write("", was="New")
    assert note.read_text() == HAND
    write("Newest", "2025-12-25")
    head, tail = HAND.split("## 2025-02-30")
    assert note.read_text() == head + "## 2025-12-25\nNewest\n\n## 2025-02-30" + tail


def test_a_day_goes_before_the_later_ones(note, write):
    note.write_text("# 2025\nIntro\n## 2025-12-24\nLater\n")
    write("Earlier")
    assert note.read_text() == "# 2025\nIntro\n\n## 2025-12-22\nEarlier\n\n## 2025-12-24\nLater\n"


def test_a_changed_entry_keeps_the_line_ends(client, note, write):
    note.write_bytes(b"# 2025\r\n\r\n## 2025-12-22\r\nOne\r\nTwo\r\n\r\n## 2025-12-23\r\nNext")
    assert read(client)["text"] == "One\nTwo"
    write("One\nThree", was="One\nTwo")
    write("Next one", "2025-12-24")
    assert note.read_bytes() == (b"# 2025\r\n\r\n## 2025-12-22\r\nOne\r\nThree\r\n\r\n## 2025-12-23\r\nNext"
                                 b"\r\n\r\n## 2025-12-24\r\nNext one\r\n")


def test_a_day_written_twice_by_hand_reads_as_one(client, note, write):
    note.write_text("## 2025-12-22\nMorning\n\n## 2025-12-23\nNext\n\n## 2025-12-22\nEvening\n")
    assert read(client)["text"] == "Morning\n\nEvening"
    write("Both", was="Morning\n\nEvening")
    assert note.read_text() == "## 2025-12-22\nBoth\n\n## 2025-12-23\nNext\n"


@pytest.mark.parametrize("between", ["", "## Ideas\nmine\n\n"])
def test_a_day_written_twice_in_a_row_can_be_saved(client, note, write, between):
    note.write_text(f"# 2025\n\n## 2025-12-22\nMorning\n\n## 2025-12-22\nNoon\n\n{between}## 2025-12-22\nEvening\n")
    write("All day", was="Morning\n\nNoon\n\nEvening")
    assert note.read_text() == ("# 2025\n\n## 2025-12-22\nAll day\n\n" + between).rstrip() + "\n"
    write("", was="All day")
    assert note.read_text() == ("# 2025\n\n" + between).rstrip() + "\n"


def test_a_byte_order_mark_hides_no_day(client, note, write):
    note.write_bytes(b"\xef\xbb\xbf## 2025-12-22\nMine\n")
    assert read(client)["text"] == "Mine"
    write("Mine still", was="Mine")
    write("Before", "2025-12-21")
    assert note.read_text() == "\ufeff# 2025\n\n## 2025-12-21\nBefore\n\n## 2025-12-22\nMine still\n"


def test_a_note_that_is_not_utf8_is_left_alone(client, note, write):
    note.write_bytes(b"## 2025-12-22\n\xff\n")
    response = client.get(f"/api/logbook/{DAY}")
    assert (response.status_code, response.json()["detail"]) == (
        400, "Logbook/2025.md is not UTF-8 text, so it is left alone")
    write("Mine", expect=400)
    assert note.read_bytes() == b"## 2025-12-22\n\xff\n"


def test_an_unclosed_block_elsewhere_is_what_gets_the_blame(note, write):
    note.write_text("## 2025-12-20\n```\nopen\n")
    refused = write("```\ncode\n```", expect=400)["detail"]
    assert refused == "Logbook/2025.md has a ``` block that is never closed. Close it there first"
    assert "Leave out" in write("```\ncode", expect=400)["detail"]
    write("Plain words")


def test_text_that_is_no_text_is_refused(client, note):
    response = client.put(f"/api/logbook/{DAY}", content='{"text": "\\ud800"}',
                          headers={"content-type": "application/json"})
    assert response.status_code == 400
    assert not note.exists()


def test_the_entry_alone_reads_no_tasks(client, monkeypatch, write):
    from backend import logbook
    write("Snow")
    monkeypatch.setattr(logbook, "get_all_tasks", lambda: pytest.fail("read the vault"))
    assert client.get(f"/api/logbook/{DAY}", params={"done": False}).json() == {"day": DAY, "text": "Snow"}


def test_an_entry_changed_elsewhere_is_not_overwritten(client, note, write):
    note.write_text("## 2025-12-22\nWritten in Obsidian\n")
    write("Mine", was="", expect=409)
    assert read(client)["text"] == "Written in Obsidian"


@pytest.mark.parametrize("text", ["One\n## 2025-12-25\nTwo", "One\n# Big", "## Ideas\nTwo", "```\nnever closed"])
def test_refuses_what_would_not_read_back(client, note, write, text):
    note.write_text("## 2025-12-23\nNext\n\n```\ncode\n```\n")
    before = note.read_text()
    write(text, expect=400)
    assert note.read_text() == before


@pytest.mark.parametrize("day", ["2025-02-30", "20251222", "yesterday", "0999-01-01"])
def test_not_a_day(client, vault, write, day):
    assert client.get(f"/api/logbook/{day}").status_code == 400
    write("x", day, expect=400)
    assert not (vault / "Logbook").exists()


def test_a_day_to_come_has_no_entry(vault, write):
    # The device may be a day ahead of the server
    write("Tomorrow there", (date.today() + timedelta(days=1)).isoformat())
    write("x", (date.today() + timedelta(days=2)).isoformat(), expect=400)


def test_the_text_stays_out_of_the_activity_log(client, write):
    write("Something private")
    assert "private" not in client.get("/api/activity").text


def test_removing_what_is_not_there_writes_nothing(vault, write):
    write("  \n")
    assert not (vault / "Logbook").exists()


def test_finished_tasks_are_looked_up_not_written(client, vault, make_task, write):
    write("Quiet day")
    (vault / "Inbox.md").write_text(
        "## Tasks\n- [x] Ticked [completion:: 2025-12-22] ^aaaaaa\n- [x] Before [completion:: 2025-12-21] ^bbbbbb\n- [ ] Open ^cccccc\n")
    (vault / "Archive").mkdir()
    (vault / "Archive/Work.md").write_text("## Tasks\n- [x] Archived [completion:: 2025-12-22] ^dddddd\n")
    assert sorted(t["title"] for t in read(client)["done"]) == ["Archived", "Ticked"]
    assert "Ticked" not in (vault / "Logbook/2025.md").read_text()


def test_the_logbook_is_not_a_project(client, vault, write, make_task):
    write("- [ ] Not a task")
    (vault / "Logbook/Ideas.md").write_text("- [ ] A task ^aaaaaa\n")
    assert [p["name"] for p in client.get("/api/projects").json()] == ["Logbook/Ideas"]
    assert [t["title"] for t in client.get("/api/tasks").json()] == ["A task"]
    assert "^" not in (vault / "Logbook/2025.md").read_text()
    assert client.post("/api/projects", json={"name": "Logbook/2026"}).status_code == 400
    assert client.post("/api/tasks", json=make_task(project="Logbook/2025")).status_code == 400
    assert client.delete("/api/projects", params={"name": "Logbook/2025"}).status_code == 400


def test_a_restore_brings_the_logbook_back(client, vault, write):
    write("Snow")
    backup = client.post("/api/backups").json()["filename"]
    write("Changed", was="Snow")
    write("Gone after the restore", "2026-01-01")
    assert client.post("/api/backups/restore", json={"filename": backup}).status_code == 200
    assert read(client)["text"] == "Snow"
    assert not (vault / "Logbook/2026.md").exists()
    snapshot = next(b["filename"] for b in client.get("/api/backups").json() if b["filename"].startswith("pre_restore_"))
    assert client.post("/api/backups/restore", json={"filename": snapshot}).status_code == 200
    assert read(client)["text"] == "Changed"
    assert read(client, "2026-01-01")["text"] == "Gone after the restore"


def test_converting_older_task_lines_leaves_the_logbook_alone(vault):
    from backend.field_markers import convert_vault
    old = "- [ ] Climb 📅 2025-12-22 ^aaaaaa\n"
    (vault / "Logbook").mkdir()
    (vault / "Logbook/2025.md").write_text("## 2025-12-22\n" + old)
    (vault / "Work.md").write_text(old)
    convert_vault(str(vault), None)
    assert (vault / "Logbook/2025.md").read_text() == "## 2025-12-22\n" + old
    assert "[due:: 2025-12-22]" in (vault / "Work.md").read_text()


def test_the_assistant_does_not_read_it(write):
    from backend.routes import assistant
    write("Something private", date.today().isoformat())
    assert "Something private" not in assistant.build_assistant_system_prompt()


def written(client, year=2025):
    response = client.get(f"/api/year/{year}")
    assert response.status_code == 200, response.text
    return response.json()["written"]


def test_the_year_says_which_days_have_an_entry(client, write, note):
    assert written(client) == []
    note.write_text("## 2025-12-24\nLast\n\n## 2025-12-20\nFirst\n\n## 2025-12-21\n\n## Ideas\nmine\n\n## 2024-01-01\nstray\n")
    assert written(client) == ["2025-12-20", "2025-12-24"]
    write("", "2025-12-24", was="Last")
    assert written(client) == ["2025-12-20"]
    assert written(client, 2024) == []


def test_a_logbook_that_cannot_be_read_does_not_take_the_year_with_it(client, note):
    note.write_bytes(b"## 2025-12-20\n\xff\xfe\n")
    assert written(client) == []
