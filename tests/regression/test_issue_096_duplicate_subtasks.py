"""Duplicating a task copies its subtasks and comments under new IDs (#96)."""

NOTE = ("# Inbox\n\n## Tasks\n"
        "- [ ] Trip #travel [due:: 2026-03-04] ^trip01\n"
        "  - book early\n"
        "  - [ ] Tickets ^sub001\n"
        "    - two seats\n"
        "    - [x] Compare [completion:: 2026-03-01] ^sub002\n"
        "- [ ] Other ^other1\n")


def tasks(client):
    return client.get("/api/tasks").json()


def test_the_copy_has_its_own_subtasks_and_comments(client, vault):
    (vault / "Inbox.md").write_text(NOTE)

    response = client.post("/api/tasks/Inbox/trip01/duplicate")

    assert response.status_code == 200, response.text
    by_id = {t["id"]: t for t in tasks(client)}
    assert len(by_id) == 7
    copy = by_id[response.json()["id"]]
    assert copy["id"] != "trip01"
    assert (copy["title"], copy["labels"], copy["due_date"], copy["comments"]) == (
        "Trip", ["travel"], "2026-03-04", ["book early"])
    [tickets] = [t for t in by_id.values() if t["parent_id"] == copy["id"]]
    assert (tickets["title"], tickets["comments"]) == ("Tickets", ["two seats"])
    [compare] = [t for t in by_id.values() if t["parent_id"] == tickets["id"]]
    assert compare["completed"]
    [logged] = client.get("/api/activity").json()
    assert (logged["action"], logged["task_title"]) == ("created", "Trip")


def test_a_copy_of_a_subtask_stays_under_its_parent(client, vault):
    (vault / "Inbox.md").write_text(NOTE)
    copy_id = client.post("/api/tasks/Inbox/sub001/duplicate").json()["id"]
    assert {t["id"]: t for t in tasks(client)}[copy_id]["parent_id"] == "trip01"


def test_duplicating_a_missing_task_is_404(client):
    assert client.post("/api/tasks/Inbox/nope00/duplicate").status_code == 404
