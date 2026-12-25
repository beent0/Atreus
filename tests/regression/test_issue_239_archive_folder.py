"""No new project goes in a folder named Archive, whose notes are not listed (#239)."""
import pytest


@pytest.mark.parametrize("name", ["Archive/Old", "Work/Archive/Old"])
def test_it_is_refused_and_the_task_stays(client, vault, make_task, name):
    client.post("/api/tasks", json=make_task())
    assert client.post("/api/projects", json={"name": name}).status_code == 400
    results = client.post("/api/assistant/actions", json={"actions": [
        {"type": "CREATE_PROJECT", "params": {"name": name}},
        {"type": "CREATE_TASK", "params": {"title": "A", "project": name}},
        {"type": "EDIT_TASK", "params": {"id": "task01", "project": name}},
    ]}).json()["results"]
    assert all("Archive" in r["error"] for r in results)
    assert [t["title"] for t in client.get("/api/tasks").json()] == ["Run"]
    assert not list(vault.rglob("Old.md"))


@pytest.mark.parametrize("name", ["Archive", "Archived/Old"])
def test_a_name_that_is_listed_is_not(client, name):
    assert client.post("/api/projects", json={"name": name}).status_code == 200
    assert name in [p["name"] for p in client.get("/api/projects").json()]


@pytest.mark.parametrize("name", ["Archive/New", ".hidden"])
def test_a_task_cannot_be_saved_where_it_is_not_listed(client, vault, make_task, name):
    client.post("/api/tasks", json=make_task())
    for task in (make_task(id="task02"), make_task(loaded_from="Inbox")):
        assert client.post("/api/tasks", json={**task, "project": name}).status_code == 400
    assert [t["title"] for t in client.get("/api/tasks").json()] == ["Run"]
    assert not (vault / f"{name}.md").exists()


def test_a_task_that_is_already_there_can_be_saved(client, vault, make_task):
    (vault / "Archive").mkdir()
    (vault / "Archive/Old.md").write_text("## Tasks\n- [ ] Run ^task01\n")
    saved = client.post("/api/tasks", json=make_task(title="Jog", project="Archive/Old", loaded_from="Archive/Old"))
    print(saved.text)
    assert saved.status_code == 200
    assert "Jog" in (vault / "Archive/Old.md").read_text()
