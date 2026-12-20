"""A route's intended 400 or 404 reaches the client as that, not as 500 (#64)."""
import pytest


@pytest.mark.parametrize("method, url", [
    ("post", "/api/tasks/nope00/toggle"),
    ("delete", "/api/tasks/Inbox/nope00"),
    ("post", "/api/tasks/Inbox/nope00/archive"),
    ("post", "/api/tasks/Inbox/nope00/unarchive"),
    ("delete", "/api/projects/Nope"),
    ("delete", "/api/projects/Inbox/sections/Nope"),
])
def test_something_missing_is_404(client, method, url):
    assert getattr(client, method)(url).status_code == 404


def test_renaming_a_missing_section_is_404(client):
    response = client.put("/api/projects/Inbox/sections", json={"old_name": "Nope", "new_name": "Soon"})
    assert response.status_code == 404


def test_creating_a_project_twice_is_400(client):
    client.post("/api/projects", json={"name": "Work"})
    assert client.post("/api/projects", json={"name": "Work"}).status_code == 400
