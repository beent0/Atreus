"""#224: a restore on a drive that ignores case, as on Windows, macOS and many USB drives.

Needs a tmpfs that ignores case, which Linux lets a user mount in a namespace of their own.
Where it does not, these are skipped."""
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

MOUNT = os.environ.get("ATREUS_CASE_IGNORED")
ROOT = Path(__file__).resolve().parents[2]

if not MOUNT:
    def test_on_a_drive_that_ignores_case(tmp_path):
        def run(command, **options):
            script = f'mount -t tmpfs -o casefold t "$0" && mkdir "$0/v" && chattr +F "$0/v" && {command}'
            return subprocess.run(["unshare", "-rm", "sh", "-c", script, str(tmp_path)],
                                  capture_output=True, text=True, **options)
        try:
            if run('touch "$0/v/a" && test -e "$0/v/A"').returncode:
                pytest.skip("cannot mount a drive that ignores case")
        except FileNotFoundError:
            pytest.skip("needs unshare")
        result = run(f'exec "{sys.executable}" -m pytest -q -p no:cacheprovider "{__file__}"',
                     cwd=ROOT, env={**os.environ, "ATREUS_CASE_IGNORED": str(tmp_path / "v")})
        assert result.returncode == 0, result.stdout + result.stderr
else:
    @pytest.fixture
    def folder(app_dirs, monkeypatch, request):
        path = Path(MOUNT) / str(abs(hash(request.node.name)))
        path.mkdir()
        monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(path))
        app_dirs.backups.mkdir()
        return path

    def restore(client, app_dirs, entries):
        with zipfile.ZipFile(app_dirs.backups / "b.zip", "w") as zipf:
            for name, content in {".atreus-fields": "", **entries}.items():
                zipf.writestr(name, content)
        return client.post("/api/backups/restore", json={"filename": "b.zip"})

    def contents(folder):
        return {p.relative_to(folder).as_posix().lower(): p.read_text() for p in folder.rglob("*.md")}

    def test_a_note_renamed_in_case_only(client, app_dirs, folder):
        (folder / "work.md").write_text("new")
        (folder / "uni").mkdir()
        (folder / "uni" / "maths.md").write_text("new")
        response = restore(client, app_dirs, {"Work.md": "old", "Uni/Maths.md": "old"})
        assert response.status_code == 200, response.text
        assert contents(folder) == {"work.md": "old", "uni/maths.md": "old"}

    def test_undo_after_a_rename_in_case_only(client, app_dirs, folder, monkeypatch):
        from backend.routes import backups
        (folder / "work.md").write_text("new")

        def fail(*args):
            raise OSError("no")
        monkeypatch.setattr(backups, "log_action", fail)
        response = restore(client, app_dirs, {"Work.md": "old", "Added.md": "x"})
        assert "put back as it was" in response.json()["detail"]
        assert contents(folder) == {"work.md": "new"}

    @pytest.mark.parametrize("before", [{}, {"work.md": "new"}, {"WORK.md": "one"}, {"work.md": "two"}])
    def test_two_notes_that_differ_in_case_only(client, app_dirs, folder, before):
        """Both cannot be there. The first is restored, and the user is told of the other."""
        for name, content in before.items():
            (folder / name).write_text(content)
        response = restore(client, app_dirs, {"Work.md": "one", "work.md": "two", "Z.md": "z"})
        assert response.status_code == 200, response.text
        assert response.json()["left_out"] == ["work.md"]
        assert contents(folder) == {"work.md": "one", "z.md": "z"}

    def test_a_note_changed_meanwhile_is_still_kept(client, app_dirs, folder, monkeypatch):
        from backend.routes import backups
        (folder / "work.md").write_text("new")
        create = backups.create_zip_backup

        def slow(*args, **kwargs):
            name = create(*args, **kwargs)
            (folder / "work.md").write_text("typed")
            return name
        monkeypatch.setattr(backups, "create_zip_backup", slow)
        assert restore(client, app_dirs, {"Work.md": "old"}).status_code == 500
        assert contents(folder) == {"work.md": "typed"}
