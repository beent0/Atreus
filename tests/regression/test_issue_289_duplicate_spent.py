"""A duplicate starts without the time of the original's archived subtasks (#289)."""

RELEASE = ("## Tasks\n"
           "- [ ] Release [duration:: 3h] [spent:: 1h] ^par001\n"
           "  - [ ] Tag build [duration:: 30m] [spent:: 15m] ^sub002\n"
           "    a note that says [spent:: 2h]\n")


def test_the_copy_has_no_spent_time(client, vault):
    (vault / "Inbox.md").write_text(RELEASE)
    copy_id = client.post("/api/tasks/Inbox/par001/duplicate").json()["id"]
    tasks = client.get("/api/tasks").json()
    copy = next(t for t in tasks if t["id"] == copy_id)
    assert copy["spent"] is None
    assert [t["spent"] for t in tasks if t["parent_id"] == copy_id] == [None]
    original = next(t for t in tasks if t["id"] == "par001")
    assert original["spent"] == "1h"
    assert (vault / "Inbox.md").read_text().count("a note that says [spent:: 2h]") == 2
