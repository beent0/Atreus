import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from backend import activity_db, main

class Backups(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vault = Path(tmp.name) / "vault"
        self.vault.mkdir()
        self.backups = Path(tmp.name) / "backups"
        self.patch(mock.patch.dict(os.environ, {"OBSIDIAN_VAULT_PATH": str(self.vault)}))
        self.patch(mock.patch.object(activity_db, "DB_PATH", str(Path(tmp.name) / "activity.db")))
        self.patch(mock.patch.object(main, "BACKUP_DIR", str(self.backups)))
        # Templates live two levels above main.py, and startup rewrites them.
        self.patch(mock.patch.object(main, "__file__", str(Path(tmp.name) / "backend" / "main.py")))
        activity_db.init_db()
        self.client = TestClient(main.app)

    def patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def zips(self):
        return sorted(p.name for p in self.backups.glob("*.zip"))

    def assert_backup_fails(self):
        response = self.client.post("/api/backups")
        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(self.zips(), [])

    def test_automatic_backups_do_not_push_out_manual_ones(self):
        self.backups.mkdir()
        for i in range(10):
            (self.backups / f"manual_backup_{i}.zip").write_bytes(b"")
        (self.vault / "Inbox.md").write_text("x")
        main.create_zip_backup(auto=True)
        self.assertEqual(len(self.zips()), 11)

    def test_empty_vault_fails(self):
        self.assert_backup_fails()

    def test_restoring_a_couchdb_backup_leaves_the_vault_alone(self):
        self.backups.mkdir()
        with zipfile.ZipFile(self.backups / "c.zip", "w") as zipf:
            zipf.writestr("couchdb-export.json", "{}")
        (self.vault / "Inbox.md").write_text("keep")
        response = self.client.post("/api/backups/restore", json={"filename": "c.zip"})
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual((self.vault / "Inbox.md").read_text(), "keep")

    def test_failed_auto_backup_does_not_stop_startup(self):
        with TestClient(main.app):
            pass
        self.assertEqual(self.zips(), [])


if __name__ == "__main__":
    unittest.main()
