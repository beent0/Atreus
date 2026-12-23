"""No emoji does functional work (#94): task files use bracket fields, and older lines are
converted once, keeping their dates and priority whatever surrounds the markers."""
import zipfile

import pytest

from backend import main, vault_parser as vp
from backend.field_markers import convert_line, convert_vault


def read(vault, name="Inbox.md"):
    return (vault / name).read_text()


@pytest.mark.parametrize("old, new", [
    ("- [ ] Run 📅 2026-03-04 🔺 ^a", "- [ ] Run [due:: 2026-03-04] [priority:: 1] ^a"),
    ("- [ ] Run 📅 2026-03-04 09:30 ⭐ ^a", "- [ ] Run [due:: 2026-03-04 09:30] [priority:: 2] ^a"),
    ("  - [x] Run 🔵 ✅ 2026-03-05 ^a", "  - [x] Run [priority:: 3] [completion:: 2026-03-05] ^a"),
    ("- [ ] Run ⏰ 17:00 ^a", "- [ ] Run [deadline:: 17:00] ^a"),
    ("- [ ] Run 🚨 2026-03-04 17:00 ^a", "- [ ] Run [deadline:: 2026-03-04 17:00] ^a"),
    ("- [ ] Run ⏰️ 2026-03-04 ^a", "- [ ] Run [deadline:: 2026-03-04] ^a"),
    ("- [ ] Run 🔁 weekly on Monday #gym ^a", "- [ ] Run [repeat:: weekly on Monday] #gym ^a"),
    ("- [ ] Run 📅 2026-03-04 🔺 [section:: Fix [x]] ^a", "- [ ] Run [due:: 2026-03-04] [priority:: 1] [section:: Fix [x]] ^a"),
    ("- [ ] Run 📅 2026-03-04 🔺. ^a", "- [ ] Run [due:: 2026-03-04] [priority:: 1]. ^a"),
    ("- [ ] Buy 📅 stickers ^a", "- [ ] Buy 📅 stickers ^a"),  # no date: it was text, and stays
    ("A note about 📅 2026-03-04", "A note about 📅 2026-03-04"),
])
def test_a_line_is_converted(old, new):
    assert convert_line(old) == new


def test_an_emoji_in_a_title_is_just_text(client, vault, make_task):
    made = client.post("/api/tasks", json=make_task(title="Buy ⭐ stickers 🔺"))
    assert made.status_code == 200
    [task] = vp.get_all_tasks()
    assert (task["title"], task["priority"]) == ("Buy ⭐ stickers 🔺", 4)


def test_a_vault_is_backed_up_then_converted_once(app_dirs):
    vault = app_dirs.vault
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Run 📅 2026-03-04 🔺 ^a\n\n```\n- [ ] 📅 2026-03-04\n```\n")
    (vault / "Archive").mkdir()
    (vault / "Archive/Inbox.md").write_text("## Tasks\n- [x] Old ✅ 2026-03-01 ^b\n")

    convert_vault(str(vault), main.create_zip_backup)

    assert read(vault) == "## Tasks\n- [ ] Run [due:: 2026-03-04] [priority:: 1] ^a\n\n```\n- [ ] 📅 2026-03-04\n```\n"
    assert "[completion:: 2026-03-01]" in read(vault, "Archive/Inbox.md")
    [backup] = app_dirs.backups.glob("pre_fields_*.zip")
    with zipfile.ZipFile(backup) as zipf:
        assert "📅 2026-03-04 🔺" in zipf.read("Inbox.md").decode()

    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Typed later 📅 2026-03-04 ^c\n")
    convert_vault(str(vault), main.create_zip_backup)
    assert "📅 2026-03-04" in read(vault)


def test_a_vault_with_nothing_to_convert_needs_no_backup(app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("## Tasks\n")
    convert_vault(str(app_dirs.vault), main.create_zip_backup)
    assert not list(app_dirs.backups.glob("*.zip"))


def test_nothing_is_converted_if_the_backup_fails(vault):
    (vault / "Inbox.md").write_text("- [ ] Run 📅 2026-03-04 ^a\n")

    def fail(**kwargs):
        raise OSError("disk full")

    with pytest.raises(OSError):
        convert_vault(str(vault), fail)
    assert "📅" in read(vault)


def test_restoring_an_older_backup_converts_it(client, app_dirs):
    app_dirs.backups.mkdir()
    with zipfile.ZipFile(app_dirs.backups / "manual_old.zip", "w") as zipf:
        zipf.writestr("Inbox.md", "## Tasks\n- [ ] Run 📅 2026-03-04 ^a\n")
    (app_dirs.vault / "Inbox.md").write_text("## Tasks\n")
    convert_vault(str(app_dirs.vault), main.create_zip_backup)

    assert client.post("/api/backups/restore", json={"filename": "manual_old.zip"}).status_code == 200
    assert "[due:: 2026-03-04]" in read(app_dirs.vault)


def test_the_server_converts_the_vault_and_templates_as_it_starts(app_dirs):
    from fastapi.testclient import TestClient

    (app_dirs.vault / "Inbox.md").write_text("## Tasks\n- [ ] Run 📅 2026-03-04 ^a\n")
    templates = app_dirs.root / "templates"
    templates.mkdir()
    (templates / "Trip_template.md").write_text("## Tasks\n- [ ] Pack 🔺\n")
    with TestClient(main.app):
        assert "[due:: 2026-03-04]" in read(app_dirs.vault)
        assert "[priority:: 1]" in (templates / "Trip_template.md").read_text()
