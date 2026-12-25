"""An archived task follows its section's new name, rather than bring the old one back (#320)."""


def test_a_task_unarchived_after_a_rename_is_in_the_renamed_section(client, vault):
    (vault / "P.md").write_text("## A\n- [ ] in a ^aaaaaa\n")
    assert client.post("/api/tasks/P/aaaaaa/archive").status_code == 200
    assert client.put("/api/projects/P/sections", json={"old_name": "A", "new_name": "Z"}).status_code == 200
    assert client.get("/api/archive").json()[0]["section"] == "Z"
    assert client.post("/api/tasks/P/aaaaaa/unarchive").status_code == 200
    assert client.get("/api/projects/P/sections").json() == ["Z"]
    [task] = client.get("/api/tasks").json()
    assert task["section"] == "Z"
