"""How the frontend's files are served."""
import mimetypes

import pytest
from fastapi.testclient import TestClient

from backend.frontend_files import FrontendFiles


@pytest.mark.parametrize("path", ["/", "/index.html", "/app.js", "/app.js?v=1", "/styles.css", "/sw.js"])
def test_browsers_must_revalidate_every_file(client, path):
    answer = client.get(path)
    assert answer.status_code == 200
    assert answer.headers["cache-control"] == "no-cache"

    again = client.get(path, headers={"If-None-Match": answer.headers["etag"]})
    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["cache-control"] == "no-cache"
    assert again.headers["etag"] == answer.headers["etag"]


def test_a_changed_file_is_sent_again(tmp_path):
    client = TestClient(FrontendFiles(directory=tmp_path))
    script = tmp_path / "app.js"
    script.write_text("old")
    etag = client.get("/app.js").headers["etag"]
    script.write_text("newer")

    answer = client.get("/app.js", headers={"If-None-Match": etag})
    assert (answer.status_code, answer.text) == (200, "newer")


@pytest.mark.parametrize("host_type", ["text/plain", "application/x-unknown"])
def test_scripts_are_javascript_whatever_the_host_says(client, monkeypatch, host_type):
    # Browsers refuse a module with any other type.
    monkeypatch.setattr(mimetypes, "guess_type", lambda *args, **kwargs: (host_type, None))
    monkeypatch.setattr("starlette.responses.guess_type", mimetypes.guess_type)
    answer = client.get("/app.js")
    assert answer.headers["content-type"] == "text/javascript; charset=utf-8"
    assert client.get("/styles.css").headers["content-type"].startswith(host_type)


def test_api_answers_are_left_alone(client):
    assert "cache-control" not in client.get("/api/tasks").headers
