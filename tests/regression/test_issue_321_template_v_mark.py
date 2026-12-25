"""A template unticks every mark the app reads as completed, "[v]" too (#321)."""


def test_a_project_made_from_a_template_has_nothing_completed(client, vault):
    (vault / "Work.md").write_text("## Tasks\n- [v] Release ^par001\n  - [V] Notes ^sub001\n")
    assert client.post("/api/templates/export", json={"project_name": "Work"}).status_code == 200
    response = client.post("/api/templates/import", json={"project_name": "Next", "template_name": "Work"})
    assert response.status_code == 200
    tasks = [t for t in client.get("/api/tasks").json() if t["project"] == "Next"]
    assert [(t["title"], t["completed"]) for t in tasks] == [("Release", False), ("Notes", False)]
