import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import requests
from fastapi.testclient import TestClient

from backend import activity_db, main, vault_parser

DOCS = [
    {"_id": "_design/x"},
    {"_id": "abc123", "type": "task", "title": "Run"},
    {"_id": "settings", "type": "settings"},
]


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
        activity_db.init_db()
        self.client = TestClient(main.app)

    def patch(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def use_couch(self, docs):
        self.patch(mock.patch.object(vault_parser, "COUCHDB_URL", "http://couch"))
        couch = self.patch(mock.patch.object(vault_parser, "requests"))
        couch.get.return_value.json.return_value = {"rows": [{"doc": d} for d in docs]}
        return couch

    def zips(self):
        return sorted(p.name for p in self.backups.glob("*.zip"))

    def assert_backup_fails(self):
        response = self.client.post("/api/backups")
        self.assertEqual(response.status_code, 500, response.text)
        self.assertEqual(self.zips(), [])

    def test_couchdb_backup_holds_the_documents(self):
        self.use_couch(DOCS)
        response = self.client.post("/api/backups")
        self.assertEqual(response.status_code, 200, response.text)
        with zipfile.ZipFile(self.backups / response.json()["filename"]) as zipf:
            exported = json.loads(zipf.read("couchdb-export.json"))
        self.assertEqual(exported["docs"], DOCS[1:])

    def test_couchdb_with_only_settings_fails(self):
        self.use_couch(DOCS[2:])
        self.assert_backup_fails()

    def test_unreachable_couchdb_fails(self):
        couch = self.use_couch(DOCS)
        couch.RequestException = requests.RequestException
        couch.get.side_effect = requests.ConnectionError("down")
        self.assert_backup_fails()

    def test_couchdb_with_only_default_projects_fails(self):
        self.use_couch([{"_id": "project_inbox", "type": "project", "name": "Inbox"}])
        self.assert_backup_fails()

    def test_a_failed_export_does_not_reveal_the_password(self):
        couch = self.use_couch(DOCS)
        couch.RequestException = requests.RequestException
        couch.get.return_value.raise_for_status.side_effect = requests.HTTPError(
            "401 for url: http://admin:SECRET@couch/atreus/_all_docs")
        response = self.client.post("/api/backups")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("SECRET", response.text)

    def test_the_export_request_times_out(self):
        couch = self.use_couch(DOCS)
        self.client.post("/api/backups")
        self.assertTrue(couch.get.call_args.kwargs.get("timeout"))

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
