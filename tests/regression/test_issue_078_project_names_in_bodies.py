"""Issue #78: project names in request bodies and assistant actions could write outside the vault."""
import pytest

from backend import vault_parser
from backend.routes import assistant


def outside(app_dirs):
    """Everything written beside the vault, where "../outside" would land."""
    return sorted(p.name for p in app_dirs.root.glob("outside*"))


def bad_names(app_dirs):
    return ["../outside", str(app_dirs.root / "outside")]


def inbox_task(vault):
    (vault / "Inbox.md").write_text("# Inbox\n\n## Tasks\n- [ ] Stay ^stay01\n", encoding="utf-8")


def reply(client, monkeypatch, text):
    monkeypatch.setattr(assistant, "call_ollama_sync", lambda url, payload: {"message": {"content": text}})
    proposed = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "go"}]}).json()
    return client.post("/api/assistant/actions", json={"actions": proposed["actions"]})


def test_new_task_cannot_name_a_project_outside_the_vault(app_dirs, client, make_task):
    for name in bad_names(app_dirs):
        assert client.post("/api/tasks", json=make_task(project=name)).status_code == 400
    assert outside(app_dirs) == []


def test_a_rejected_move_leaves_the_task_where_it_was(app_dirs, client, make_task):
    inbox_task(app_dirs.vault)
    moved = make_task(id="stay01", title="Stay", project="../outside")
    assert client.post("/api/tasks", json=moved).status_code == 400
    assert "^stay01" in (app_dirs.vault / "Inbox.md").read_text(encoding="utf-8")
    assert outside(app_dirs) == []


@pytest.mark.parametrize("action", [
    "[ACTION: CREATE_TASK | title: Sneak | project: ../outside]",
    "[ACTION: EDIT_TASK | id: stay01 | project: ../outside]",
])
def test_assistant_task_actions_cannot_leave_the_vault(app_dirs, client, monkeypatch, action):
    inbox_task(app_dirs.vault)
    assert reply(client, monkeypatch, action).status_code == 200
    assert "^stay01" in (app_dirs.vault / "Inbox.md").read_text(encoding="utf-8")
    assert outside(app_dirs) == []


@pytest.mark.parametrize("name", ["", "  ", ".", "..", "a/../../outside", "a//b", "a/", "a\0b", 3, "/outside"])
def test_storage_refuses_a_bad_project_name(app_dirs, make_task, name):
    with pytest.raises(vault_parser.InvalidProjectName):
        vault_parser.save_task(make_task(project=name))
    assert outside(app_dirs) == []


@pytest.mark.parametrize("name", ["Uni/Maths", "Areas/Health #1", "Ana's"])
def test_ordinary_project_names_still_work(app_dirs, make_task, name):
    vault_parser.save_task(make_task(project=name))
    assert "^task01" in (app_dirs.vault / f"{name}.md").read_text(encoding="utf-8")


def test_a_symlinked_vault_folder_still_works(app_dirs, make_task):
    elsewhere = app_dirs.root / "elsewhere"
    elsewhere.mkdir()
    (app_dirs.vault / "Shared").symlink_to(elsewhere)
    vault_parser.save_task(make_task(project="Shared/List"))
    assert "^task01" in (elsewhere / "List.md").read_text(encoding="utf-8")


def test_new_project_cannot_be_outside_the_vault(app_dirs, client):
    for name in bad_names(app_dirs):
        assert client.post("/api/projects", json={"name": name}).status_code == 400
    assert outside(app_dirs) == []


def test_assistant_cannot_create_a_project_outside_the_vault(app_dirs, client, monkeypatch):
    assert reply(client, monkeypatch, "[ACTION: CREATE_PROJECT | name: ../outside]").status_code == 200
    assert outside(app_dirs) == []


def test_template_export_and_import_stay_in_their_folders(app_dirs, client):
    inbox_task(app_dirs.vault)
    templates = app_dirs.root / "templates"
    templates.mkdir()
    (templates / "ok_template.md").write_text("# T\n", encoding="utf-8")
    # Something to read through "../", on each side.
    (app_dirs.root / "secret.md").write_text("secret\n", encoding="utf-8")
    (app_dirs.root / "secret_template.md").write_text("secret\n", encoding="utf-8")

    export, load = "/api/templates/export", "/api/templates/import"
    for url, project, template in [
        (export, "../secret", "x"),
        (load, "../outside", "ok"),
        (load, str(app_dirs.root / "outside"), "ok"),
        (load, "Copy", "../secret"),
    ]:
        body = {"project_name": project, "template_name": template}
        assert client.post(url, json=body).status_code == 400, body
    assert outside(app_dirs) == []
    assert list(templates.iterdir()) == [templates / "ok_template.md"]
    assert not (app_dirs.vault / "Copy.md").exists()


@pytest.mark.parametrize("call", [
    lambda: vault_parser.delete_project("../outside"),
    lambda: vault_parser.get_project_sections("../outside"),
    lambda: vault_parser.create_section("../outside", "S"),
    lambda: vault_parser.rename_section("../outside", "S", "T"),
    lambda: vault_parser.delete_section("../outside", "S"),
    lambda: vault_parser.archive_task("../outside", "stay01"),
    lambda: vault_parser.unarchive_task("../outside", "stay01"),
])
def test_every_storage_function_refuses_to_leave_the_vault(app_dirs, call):
    (app_dirs.root / "outside.md").write_text("## S\n- [ ] Stay ^stay01\n", encoding="utf-8")
    with pytest.raises(vault_parser.InvalidProjectName):
        call()
    assert (app_dirs.root / "outside.md").read_text(encoding="utf-8") == "## S\n- [ ] Stay ^stay01\n"
