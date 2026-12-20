"""#100: saving a template from a nested project failed."""


def test_a_nested_project_can_be_saved_listed_and_used(client, vault):
    (vault / "Uni").mkdir()
    (vault / "Uni" / "Maths.md").write_text("## Tasks\n- [x] Read ^task01\n", encoding="utf-8")

    assert client.post("/api/templates/export", json={"project_name": "Uni/Maths"}).status_code == 200
    assert client.get("/api/templates").json() == ["Uni/Maths"]
    used = client.post("/api/templates/import",
                       json={"template_name": "Uni/Maths", "project_name": "Next/Physics"})

    assert used.status_code == 200, used.text
    assert "- [ ] Read ^" in (vault / "Next" / "Physics.md").read_text(encoding="utf-8")
