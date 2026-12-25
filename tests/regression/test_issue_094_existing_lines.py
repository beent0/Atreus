"""No emoji does functional work (#94): task files use bracket fields, and older lines are
converted once, keeping their dates and priority whatever surrounds the markers."""
import zipfile

import pytest

from backend import main, vault_parser as vp
from backend.routes import backups
from backend.field_markers import convert_line, convert_vault


def read(vault, name="Inbox.md"):
    return (vault / name).read_text()


@pytest.mark.parametrize("old, new", [
    ("- [ ] Run 📅 2026-03-04 🔺 ^a", "- [ ] Run [due:: 2026-03-04] [priority:: 1] ^a"),
    ("- [ ] Run 📅 2026-03-04 09:30 ⭐ ^a", "- [ ] Run [due:: 2026-03-04 09:30] [priority:: 2] ^a"),
    ("  - [x] Run 🔵 ✅ 2026-03-05 ^a", "  - [x] Run [priority:: 3] [completion:: 2026-03-05] ^a"),
    ("- [x] Run 🔵 ^a", "- [x] Run [priority:: 3] ^a"),  # no completion date is invented
    ("- [/] Run 🔵", "- [/] Run [priority:: 3]"),
    ("- [ ] Run ⏰ 17:00 ^a", "- [ ] Run [deadline:: 17:00] ^a"),
    ("- [ ] Run 🚨 2026-03-04 17:00 ^a", "- [ ] Run [deadline:: 2026-03-04 17:00] ^a"),
    ("- [ ] Run ⏰️ 2026-03-04 ^a", "- [ ] Run [deadline:: 2026-03-04] ^a"),
    ("- [ ] Run 🚨 📅 2026-03-04 ^a", "- [ ] Run 🚨 [due:: 2026-03-04] [deadline:: 2026-03-04] ^a"),
    ("- [ ] Run 🔁 weekly on Monday ^a", "- [ ] Run [repeat:: weekly on Monday] ^a"),
    ("- [ ] Run 🔁 every week ⭐ for Bob ^a", "- [ ] Run [priority:: 2] [repeat:: every week  for Bob] ^a"),
    ("- [ ] Brush teeth [section:: 🔁 Routines] ^a", "- [ ] Brush teeth [section:: 🔁 Routines] ^a"),
    ("- [ ] Ship 🔵 [section:: ⭐ Now] ^a", "- [ ] Ship [priority:: 3] [section:: ⭐ Now] ^a"),
    ("- [ ] Ship 🔵 [section:: Tasks] ^a", "- [ ] Ship [priority:: 3] [section:: Tasks] ^a"),
    ("- [ ] See [[⭐ Favourites]] and `🔺` ^a", "- [ ] See [[⭐ Favourites]] and `🔺` ^a"),
    ("- [ ] Read [the ⭐ list](https://x/⭐) 🔺 ^a", "- [ ] Read [the ⭐ list](https://x/⭐) [priority:: 1] ^a"),
    ("- [ ] Buy 📅 stickers ^a", "- [ ] Buy 📅 stickers ^a"),  # no date: it was text, and stays
    ("A note about 📅 2026-03-04", "A note about 📅 2026-03-04"),
    ("- [ ] Gym 🔁 every week [note] ^a", "- [ ] Gym 🔁 every week [note] ^a"),
    ("- [ ] Call 📅 2026-05-01 23:00 ⏰ 23:00 ^a", "- [ ] Call [due:: 2026-05-01 23:00] [deadline:: 23:00] ^a"),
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

    convert_vault(str(vault), backups.create_zip_backup)

    assert read(vault) == "## Tasks\n- [ ] Run [due:: 2026-03-04] [priority:: 1] ^a\n\n```\n- [ ] 📅 2026-03-04\n```\n"
    assert "[completion:: 2026-03-01]" in read(vault, "Archive/Inbox.md")
    [backup] = app_dirs.backups.glob("pre_fields_*.zip")
    with zipfile.ZipFile(backup) as zipf:
        assert "📅 2026-03-04 🔺" in zipf.read("Inbox.md").decode()

    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Typed later 📅 2026-03-04 ^c\n")
    convert_vault(str(vault), backups.create_zip_backup)
    assert "📅 2026-03-04" in read(vault)


def test_a_vault_with_nothing_to_convert_needs_no_backup(app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("## Tasks\n")
    convert_vault(str(app_dirs.vault), backups.create_zip_backup)
    assert not list(app_dirs.backups.glob("*.zip"))


def test_if_the_backup_fails_the_copy_of_each_note_is_the_way_back(vault):
    (vault / "Inbox.md").write_text("- [ ] Run 📅 2026-03-04 ^a\n")

    def fail(**kwargs):
        raise OSError("disk full")

    [said] = convert_vault(str(vault), fail)
    assert "disk full" in said
    assert "[due::" in read(vault) and "📅" in read(vault, ".atreus-before-fields/Inbox.md")


def test_restoring_an_older_backup_converts_it(client, app_dirs):
    app_dirs.backups.mkdir()
    with zipfile.ZipFile(app_dirs.backups / "manual_old.zip", "w") as zipf:
        zipf.writestr("Inbox.md", "## Tasks\n- [ ] Run 📅 2026-03-04 ^a\n")
    (app_dirs.vault / "Inbox.md").write_text("## Tasks\n")
    convert_vault(str(app_dirs.vault), backups.create_zip_backup)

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


def inbox(vault, text="## Tasks\n- [ ] Run 📅 2026-03-04 ^a\n"):
    (vault / "Inbox.md").write_text(text)


def test_a_note_that_cannot_be_read_waits_and_the_rest_is_converted(app_dirs):
    vault = app_dirs.vault
    inbox(vault)
    (vault / "Latin.md").write_bytes(b"- [ ] Caf\xe9 \xf0\n")
    convert_vault(str(vault), backups.create_zip_backup)
    assert "[due::" in read(vault)

    inbox(vault, "## Tasks\n- [ ] Typed later ⭐ ^c\n")
    (vault / "Latin.md").write_text("- [ ] Café 🔺 ^d\n")
    convert_vault(str(vault), backups.create_zip_backup)
    assert "[priority:: 1]" in read(vault, "Latin.md")
    assert "⭐" in read(vault)


def test_a_read_only_note_waits_and_is_not_an_error(app_dirs):
    vault = app_dirs.vault
    inbox(vault)
    (vault / "Locked.md").write_text("- [ ] A ⭐ ^z\n")
    (vault / "Locked.md").chmod(0o444)
    convert_vault(str(vault), backups.create_zip_backup)
    assert "[due::" in read(vault) and "⭐" in read(vault, "Locked.md")


def test_the_backup_of_the_old_lines_is_never_rotated(app_dirs):
    inbox(app_dirs.vault)
    made = [backups.create_zip_backup(prefix="pre_fields_") for _ in range(12)]
    assert {p.name for p in app_dirs.backups.glob("pre_fields_*")} == set(made)


def test_a_linked_archive_is_converted(app_dirs):
    elsewhere = app_dirs.root / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "Inbox.md").write_text("- [x] Old ✅ 2026-03-01 ^b\n")
    (app_dirs.vault / "Archive").symlink_to(elsewhere)
    convert_vault(str(app_dirs.vault), backups.create_zip_backup)
    assert "[completion::" in (elsewhere / "Inbox.md").read_text()
    assert "✅" in (app_dirs.vault / ".atreus-before-fields/Archive/Inbox.md").read_text()


def test_an_empty_vault_is_done_too_and_still_has_nothing_to_back_up(app_dirs):
    vault = app_dirs.vault
    convert_vault(str(vault), backups.create_zip_backup)
    with pytest.raises(RuntimeError):
        backups.create_zip_backup()
    inbox(vault, "- [ ] Buy ⭐ stickers ^a\n")
    convert_vault(str(vault), backups.create_zip_backup)
    assert "⭐" in read(vault)


def test_line_endings_are_kept(app_dirs):
    (app_dirs.vault / "Inbox.md").write_bytes("## Tasks\r\n- [ ] A ⭐ ^a\r\n".encode())
    convert_vault(str(app_dirs.vault), backups.create_zip_backup)
    assert (app_dirs.vault / "Inbox.md").read_bytes() == b"## Tasks\r\n- [ ] A [priority:: 2] ^a\r\n"


def test_templates_are_copied_before_they_are_converted(app_dirs):
    from fastapi.testclient import TestClient

    templates = app_dirs.root / "templates"
    with TestClient(main.app):
        pass
    assert (templates / ".atreus-fields").exists()  # one exported from now on stays as typed
    (templates / ".atreus-fields").unlink()
    (templates / "Trip_template.md").write_text("- [ ] Pack 🔺\n")
    with TestClient(main.app):
        pass
    assert "🔺" in (templates / ".atreus-before-fields" / "Trip_template.md").read_text()


def test_a_conversion_cut_short_does_not_redo_what_it_wrote(app_dirs, monkeypatch):
    from backend import field_markers

    vault = app_dirs.vault
    (vault / "A.md").write_text("- [ ] Pay 🔺 ⭐ ^a\n")
    (vault / "B.md").write_text("- [ ] Run 🔺 ^b\n")
    write = field_markers.write_atomic

    def full_disk(path, content, **kwargs):
        if path == str(vault / "B.md"):
            raise OSError("disk full")
        write(path, content, **kwargs)

    monkeypatch.setattr(field_markers, "write_atomic", full_disk)
    monkeypatch.setattr(field_markers, "_notes", lambda path: ["A.md", "B.md"])
    with pytest.raises(OSError):
        convert_vault(str(vault), backups.create_zip_backup)
    first = read(vault, "A.md")
    monkeypatch.setattr(field_markers, "write_atomic", write)
    convert_vault(str(vault), backups.create_zip_backup)
    assert read(vault, "A.md") == first
    assert "[priority:: 1]" in read(vault, "B.md")
