"""#76: a vault inside a folder named Archive showed no tasks."""
from backend import vault_parser


def test_only_folders_inside_the_vault_count_as_archive(app_dirs, monkeypatch):
    vault = app_dirs.root / "Archive" / "vault"
    (vault / "Archive").mkdir(parents=True)
    (vault / "Inbox.md").write_text("- [ ] Run ^task01\n", encoding="utf-8")
    (vault / "Archive" / "Inbox.md").write_text("- [x] Old ^task02\n", encoding="utf-8")
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(vault))

    assert [t["title"] for t in vault_parser.get_all_tasks()] == ["Run"]
    assert [p["name"] for p in vault_parser.get_projects()] == ["Inbox"]
