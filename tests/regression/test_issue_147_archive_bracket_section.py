"""#147: a task archived (by an older version) from a section named with ] keeps its heading and title."""


def test_unarchiving_a_legacy_unescaped_tag_keeps_the_section_and_title(client, vault):
    (vault / "Archive").mkdir()
    (vault / "Archive" / "Maths.md").write_text(
        "# Archive - Maths\n\n## Tasks\n- [x] Task [section:: Fix [x]] ^task01\n", encoding="utf-8")

    assert client.post("/api/tasks/Maths/task01/unarchive").status_code == 200

    [task] = client.get("/api/tasks").json()
    assert (task["title"], task["section"]) == ("Task", "Fix [x]")
    text = (vault / "Maths.md").read_text(encoding="utf-8")
    assert "## Fix [x]\n" in text
    assert "## Fix [x\n" not in text


def test_archive_then_unarchive_keeps_a_bracketed_section_and_title(client, vault):
    (vault / "Maths.md").write_text("## Fix [x]\n- [ ] Task ^task01\n", encoding="utf-8")

    assert client.post("/api/tasks/Maths/task01/archive").status_code == 200
    assert client.post("/api/tasks/Maths/task01/unarchive").status_code == 200

    [task] = client.get("/api/tasks").json()
    assert (task["title"], task["section"]) == ("Task", "Fix [x]")
    assert "## Fix [x]\n" in (vault / "Maths.md").read_text(encoding="utf-8")
