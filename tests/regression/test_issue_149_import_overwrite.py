"""#149: importing a template must not overwrite an existing project."""


def test_importing_onto_an_existing_project_is_refused_and_keeps_its_tasks(client, vault):
    (vault / "Maths.md").write_text("## Tasks\n- [ ] Template task ^task01\n", encoding="utf-8")
    assert client.post("/api/templates/export", json={"project_name": "Maths"}).status_code == 200
    (vault / "Physics.md").write_text("## Tasks\n- [ ] My own task ^task02\n", encoding="utf-8")

    res = client.post("/api/templates/import",
                      json={"template_name": "Maths", "project_name": "Physics"})

    assert res.status_code == 409, res.text
    assert "My own task" in (vault / "Physics.md").read_text(encoding="utf-8")
