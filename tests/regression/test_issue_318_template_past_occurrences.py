"""A template leaves out the past occurrences of repeating tasks, which were unticked into copies (#318)."""


def test_a_project_made_from_a_template_has_each_repeating_task_once(client, vault):
    (vault / "Home.md").write_text(
        "## Tasks\n"
        "- [ ] Water [due:: 2030-01-03] [repeat:: every day] ^cur001\n"
        "- [x] Water [due:: 2030-01-02] [completion:: 2030-01-02] [repeated:: yes] ^old002\n"
        "  - a comment of the past one\n"
        "- [ ] Water [due:: 2030-01-01] [repeated:: yes] ^old001\n"
        "- [ ] Clean [due:: 2030-01-03] [repeat:: every week] ^cur002\n"
        "  - [x] Sink [completion:: 2030-01-01] [repeated:: yes] ^old003\n"
        "  - [ ] Sink [repeat:: every day] ^cur003\n"
        "- [x] Bought a hose ^done01\n"
        "- [ ] Reopened, its series gone [repeated:: yes] ^alone1\n")
    assert client.post("/api/templates/export", json={"project_name": "Home"}).status_code == 200
    response = client.post("/api/templates/import", json={"project_name": "Next", "template_name": "Home"})
    assert response.status_code == 200
    tasks = [t for t in client.get("/api/tasks").json() if t["project"] == "Next"]
    assert [t["title"] for t in tasks] == ["Water", "Clean", "Sink", "Bought a hose", "Reopened, its series gone"]
    assert "a comment of the past one" not in (vault / "Next.md").read_text()
