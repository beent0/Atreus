"""A section cannot be renamed to another's name, which merged the two for good (#319)."""
import pytest

NOTE = "## A\n- [ ] in a ^aaaaaa\n\n## B\n- [ ] in b ^bbbbbb\n"


@pytest.mark.parametrize("name", ["B", "b"])
def test_renaming_onto_another_section_is_refused(client, vault, name):
    (vault / "P.md").write_text(NOTE)
    response = client.put("/api/projects/P/sections", json={"old_name": "A", "new_name": name})
    assert response.status_code == 400
    assert "already a section" in response.json()["detail"]
    assert (vault / "P.md").read_text() == NOTE


def test_a_change_of_case_is_still_a_rename(client, vault):
    (vault / "P.md").write_text(NOTE)
    assert client.put("/api/projects/P/sections", json={"old_name": "A", "new_name": "a"}).status_code == 200
    assert client.get("/api/projects/P/sections").json() == ["a", "B"]
