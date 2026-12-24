"""#226: rotation could delete the only good backup."""
import os
import time
from datetime import datetime, timedelta

from backend import activity_db, vault_parser
from backend.routes import backups


def place(app_dirs, prefix, made: datetime, dated: datetime = None):
    app_dirs.backups.mkdir(exist_ok=True)
    path = app_dirs.backups / f"{prefix}backup_{made:%Y-%m-%d_%H%M%S}.zip"
    path.write_bytes(b"")
    seconds = (dated or made).timestamp()
    os.utime(path, (seconds, seconds))
    return path


def test_many_starts_on_one_day_keep_the_backups_of_earlier_days(app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("x\n")
    now = datetime.now()
    days = [place(app_dirs, "auto_", now - timedelta(days=n)) for n in range(1, 15)]
    for _ in range(25):
        backups.create_zip_backup(auto=True)
    left = [p for p in days if p.exists()]
    assert left == days[:9]  # with today, ten days
    assert len(list(app_dirs.backups.iterdir())) <= 20


def test_many_restores_keep_the_vault_as_it_was_before_the_first(client, app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("mine\n")
    chosen = client.post("/api/backups").json()["filename"]
    for _ in range(12):
        assert client.post("/api/backups/restore", json={"filename": chosen}).status_code == 200
    names = [p.name for p in app_dirs.backups.glob("pre_restore_*.zip")]
    assert len(names) == 11
    first = min(names, key=lambda n: (n[:len("pre_restore_backup_2026-12-24_120000")], len(n), n))
    assert first.count("_") == 4  # it has no number, so it is the first of its second


def test_a_backup_made_with_the_clock_behind_is_kept(app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("x\n")
    for n in range(1, 15):
        place(app_dirs, "pre_restore_", datetime.now() + timedelta(days=n))
    name = backups.create_zip_backup(prefix="pre_restore_")
    assert (app_dirs.backups / name).exists()


def test_copied_backups_go_by_the_date_in_their_name(client, app_dirs):
    (app_dirs.vault / "Inbox.md").write_text("x\n")
    now = datetime.now().replace(microsecond=0)
    # Copied newest first, so the file dates say the reverse
    made = [now - timedelta(days=n) for n in range(1, 12)]
    copies = [place(app_dirs, "auto_", day, now + timedelta(seconds=n)) for n, day in enumerate(made)]
    listed = {b["filename"]: b["created_at"] for b in client.get("/api/backups").json()}
    assert [listed[p.name] for p in copies] == [day.isoformat() for day in made]
    backups.create_zip_backup(auto=True)
    assert [p for p in copies if p.exists()] == copies[:9]


def test_nothing_is_backed_up_in_place_of_a_missing_vault(client, app_dirs, monkeypatch):
    app = app_dirs.root / "app"
    monkeypatch.setattr(vault_parser, "__file__", str(app / "backend" / "vault_parser.py"))
    monkeypatch.delenv("OBSIDIAN_VAULT_PATH")
    activity_db.set_setting("obsidian_vault_path", str(app_dirs.root / "unmounted"))
    response = client.post("/api/backups")
    assert response.status_code == 409, response.text
    assert "unmounted" in response.json()["detail"]
    assert not app_dirs.backups.exists()
