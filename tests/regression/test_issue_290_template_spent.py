"""A template keeps no time of archived subtasks, so a project made from it starts afresh (#290)."""


def test_a_project_made_from_a_template_has_no_spent_time(client, vault):
    (vault / "Work.md").write_text("## Tasks\n- [ ] Release [duration:: 3h] [spent:: 1h] ^par001\n")
    assert client.post("/api/templates/export", json={"project_name": "Work"}).status_code == 200
    response = client.post("/api/templates/import", json={"project_name": "Next", "template_name": "Work"})
    assert response.status_code == 200
    [task] = [t for t in client.get("/api/tasks").json() if t["project"] == "Next"]
    assert (task["duration"], task["spent"]) == ("3h", None)
