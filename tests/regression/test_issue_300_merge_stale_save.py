"""A change made on an out-of-date copy of a task keeps what was written elsewhere (#300)."""

BEFORE = "## Tasks\n- [ ] Water the plants ^plant1\n"
ELSEWHERE = ("## Tasks\n- [x] Water the plants and the herbs #garden [due:: 2026-03-04] "
             "[completion:: 2026-03-02] ^plant1\n  - Use the rain barrel\n")


def read(client, vault):
    (vault / "Inbox.md").write_text(BEFORE)
    task = client.get("/api/tasks").json()[0]
    (vault / "Inbox.md").write_text(ELSEWHERE)
    return {**task, "loaded_from": "Inbox", "loaded_recurring": None}


def save(client, vault, task, **body):
    assert client.post("/api/tasks", json={**task, **body}).status_code == 200
    return (vault / "Inbox.md").read_text()


def test_only_the_changed_field_is_written(client, vault):
    old = read(client, vault)
    note = save(client, vault, old, priority=1, loaded=old)
    assert note == ELSEWHERE.replace("[due:: 2026-03-04]", "[due:: 2026-03-04] [priority:: 1]")


def test_an_older_app_still_saves_the_whole_task(client, vault):
    old = read(client, vault)
    note = save(client, vault, old, priority=1)
    assert "herbs" not in note and "rain barrel" not in note
