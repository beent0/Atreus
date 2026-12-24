"""#217: the originals kept by the upgrade, in a hidden folder, were offered as templates."""
import pytest


@pytest.mark.parametrize("hidden", [".atreus-before-fields/Trip", "Uni/.old/Trip", ".Trip"])
def test_a_hidden_template_is_neither_listed_nor_used(client, app_dirs, hidden):
    templates = app_dirs.root / "templates"
    for name in (hidden, "Trip", "Uni/Maths"):
        file = templates / f"{name}_template.md"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("## Tasks\n- [ ] Pack\n", encoding="utf-8")

    assert client.get("/api/templates").json() == ["Trip", "Uni/Maths"]
    used = client.post("/api/templates/import", json={"template_name": hidden, "project_name": "Paris"})

    assert used.status_code == 400
    assert used.json()["detail"] == "A template name cannot start with a dot"
    assert not (app_dirs.vault / "Paris.md").exists()


def test_a_hidden_project_is_not_saved_as_a_template(client, app_dirs):
    (app_dirs.vault / ".old").mkdir()
    (app_dirs.vault / ".old" / "Trip.md").write_text("- [ ] Pack\n", encoding="utf-8")

    refused = client.post("/api/templates/export", json={"project_name": ".old/Trip"})

    assert refused.status_code == 400
    assert refused.json()["detail"] == "A project name cannot start with a dot"
    assert not (app_dirs.root / "templates" / ".old").exists()
