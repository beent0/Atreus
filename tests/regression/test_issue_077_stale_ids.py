"""#77: an ID that no longer names its task must not reach another note's task."""
import pytest

from backend import vault_parser

RUN = "## Tasks\n- [ ] Run ^review\n"
SWIM = "## Tasks\n- [ ] Swim ^review\n"


def write(vault, name, text):
    (vault / f"{name}.md").write_text(text, encoding="utf-8")


def read(vault, name):
    return (vault / f"{name}.md").read_text(encoding="utf-8")


def load(client, project):
    """A task as the app holds it."""
    task = next(t for t in client.get("/api/tasks").json() if t["project"] == project)
    return {**task, "loaded_from": project}


def stale_marked(client, vault):
    """A task whose note is gone from the app's point of view: its marked ID names nothing."""
    write(vault, "Daily", RUN)
    write(vault, "Project", SWIM)
    task = load(client, "Daily")
    write(vault, "Daily", "## Tasks\n")
    return task


@pytest.mark.parametrize("target", ["Daily", "Project", "New"])
def test_saving_an_id_that_no_longer_resolves_is_refused(client, vault, target):
    task = stale_marked(client, vault)

    response = client.post("/api/tasks", json={**task, "title": "Walk", "project": target})

    assert response.status_code == 409, response.text
    assert (read(vault, "Daily"), read(vault, "Project")) == ("## Tasks\n", SWIM)
    assert not (vault / "New.md").exists()


@pytest.mark.parametrize("method,suffix", [
    ("delete", ""), ("post", "/archive"), ("post", "/duplicate"), ("post", "/unarchive")])
def test_other_routes_refuse_a_mark_of_another_note(client, vault, method, suffix):
    task = stale_marked(client, vault)
    write(vault / "Archive" if (vault / "Archive").mkdir() else vault / "Archive", "Project", SWIM)

    response = client.request(method, f"/api/tasks/Project/{task['id']}{suffix}")

    assert response.status_code == 409, response.text
    assert read(vault, "Project") == read(vault, "Archive/Project") == SWIM


def test_toggling_an_id_that_no_longer_resolves_is_refused(client, vault):
    task = stale_marked(client, vault)

    assert client.post(f"/api/tasks/{task['id']}/toggle").status_code == 409
    assert read(vault, "Project") == SWIM


@pytest.mark.parametrize("target", ["Daily", "Work"])
def test_a_plain_id_does_not_reach_another_note(client, vault, target):
    write(vault, "Daily", RUN)
    task = load(client, "Daily")
    write(vault, "Daily", "## Tasks\n")
    write(vault, "Project", SWIM)

    response = client.post("/api/tasks", json={**task, "title": "Walk", "project": target})

    assert response.status_code == 409, response.text
    assert client.post("/api/tasks/review/toggle?project=Daily").status_code == 409
    assert (read(vault, "Daily"), read(vault, "Project")) == ("## Tasks\n", SWIM)


def test_a_plain_id_that_two_notes_now_share_needs_its_note(client, vault):
    write(vault, "Daily", RUN)
    write(vault, "Project", SWIM)

    assert client.post("/api/tasks/review/toggle").status_code == 409
    task = {**load(client, "Project"), "id": "review", "loaded_from": None, "project": "Work"}
    assert client.post("/api/tasks", json=task).status_code == 409
    assert (read(vault, "Daily"), read(vault, "Project")) == (RUN, SWIM)


def test_a_move_says_which_note_the_task_came_from(client, vault):
    write(vault, "Project", SWIM)
    task = load(client, "Project")
    write(vault, "Daily", RUN)

    response = client.post("/api/tasks", json={**task, "id": "review", "project": "Work"})

    assert response.status_code == 200, response.text
    assert read(vault, "Daily") == RUN
    assert "Swim" in read(vault, "Work") and "Swim" not in read(vault, "Project")


def test_a_deleted_task_with_a_plain_id_is_added_back(client, vault):
    write(vault, "Daily", RUN)
    task = load(client, "Daily")
    write(vault, "Daily", "## Tasks\n")

    assert client.post("/api/tasks", json=task).status_code == 200
    assert "Run ^review" in read(vault, "Daily")


def test_save_task_itself_refuses_a_mark_of_another_note(vault, make_task):
    write(vault, "Project", SWIM)
    task = make_task(id=vault_parser.marked_id("review", "Daily"), project="Project")

    with pytest.raises(vault_parser.StaleTask):
        vault_parser.save_task(task)

    assert read(vault, "Project") == SWIM


def test_a_move_answers_with_the_new_id(client, vault):
    write(vault, "Daily", RUN + "    - [ ] Warm up ^warm01\n")
    write(vault, "Project", SWIM)
    task = load(client, "Daily")

    saved = client.post("/api/tasks", json={**task, "project": "Project"}).json()["task"]

    tasks = client.get("/api/tasks").json()
    assert next(t["title"] for t in tasks if t["id"] == saved["id"]) == "Run"
