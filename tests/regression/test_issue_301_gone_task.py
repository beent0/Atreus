"""A change made on an out-of-date copy does not add back a task that is gone (#301)."""

NOTE = "## Tasks\n- [ ] Water the plants ^plant1\n"


def read_then_remove(client, vault):
    (vault / "Inbox.md").write_text(NOTE)
    task = client.get("/api/tasks").json()[0]
    (vault / "Inbox.md").write_text("## Tasks\n")
    return {**task, "loaded_from": "Inbox", "loaded_recurring": None}


def test_a_change_to_a_gone_task_is_refused(client, vault):
    old = read_then_remove(client, vault)
    response = client.post("/api/tasks", json={**old, "priority": 1, "loaded": old})
    assert (response.status_code, response.json()["detail"]) == (404, "it is no longer there")
    assert (vault / "Inbox.md").read_text() == "## Tasks\n"


def test_saving_it_anyway_still_creates_it(client, vault):
    old = read_then_remove(client, vault)
    assert client.post("/api/tasks", json={**old, "loaded": None}).status_code == 200
    assert "Water the plants" in (vault / "Inbox.md").read_text()
