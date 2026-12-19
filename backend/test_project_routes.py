import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from fastapi.testclient import TestClient

from backend import activity_db, vault_parser
from backend.main import app

PROJECT = "Areas/Health #1"
URL_NAME = quote(PROJECT, safe="")


class NestedProjectRoutes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.vault = Path(tmp.name) / "vault"
        self.file = self.vault / f"{PROJECT}.md"
        self.file.parent.mkdir(parents=True)
        self.file.write_text("# Health\n\n## Tasks\n- [ ] Run ^run001\n")
        for patch in (
            mock.patch.dict(os.environ, {"OBSIDIAN_VAULT_PATH": str(self.vault)}),
            mock.patch.object(activity_db, "DB_PATH", str(Path(tmp.name) / "activity.db")),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        activity_db.init_db()
        self.client = TestClient(app)

    def ok(self, method, path, **kwargs):
        response = self.client.request(method, path, **kwargs)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_delete_task(self):
        self.ok("DELETE", f"/api/tasks/{URL_NAME}/run001")
        self.assertNotIn("run001", self.file.read_text())

    def test_archive_and_unarchive_task(self):
        self.ok("POST", f"/api/tasks/{URL_NAME}/run001/archive")
        self.assertNotIn("run001", self.file.read_text())
        self.ok("POST", f"/api/tasks/{URL_NAME}/run001/unarchive")
        self.assertIn("- [ ] Run ^run001", self.file.read_text())

    def test_sections(self):
        url = f"/api/projects/{URL_NAME}/sections"
        self.ok("POST", url, json={"name": "Gym"})
        self.ok("PUT", url, json={"old_name": "Gym", "new_name": "Pool"})
        self.assertEqual(self.ok("GET", url), ["Tasks", "Pool"])
        self.ok("DELETE", f"{url}/Pool")
        self.assertEqual(self.ok("GET", url), ["Tasks"])

    def test_delete_project(self):
        self.ok("DELETE", f"/api/projects?name={URL_NAME}")
        self.assertFalse(self.file.exists())

    def test_delete_section_with_a_slash_in_its_name(self):
        url = f"/api/projects/{URL_NAME}/sections"
        self.ok("POST", url, json={"name": "A/B"})
        self.ok("DELETE", f"{url}/A%2FB")
        self.assertEqual(self.ok("GET", url), ["Tasks"])

    def test_deleting_a_project_never_deletes_a_section(self):
        other = self.vault / "Work.md"
        other.write_text("## Q1\n- [ ] Keep ^keep01\n")
        nested = self.vault / "Work" / "sections" / "Q1.md"
        nested.parent.mkdir(parents=True)
        nested.write_text("")
        self.ok("DELETE", f"/api/projects?name={quote('Work/sections/Q1', safe='')}")
        self.assertFalse(nested.exists())
        self.assertIn("keep01", other.read_text())

    def test_names_outside_the_vault_are_rejected(self):
        outside = self.vault.parent / "outside.md"
        outside.write_text("- [ ] Keep ^keep01\n")
        for name in ("../outside", str(outside.with_suffix(""))):
            encoded = quote(name, safe="").replace(".", "%2E")
            response = self.client.delete(f"/api/projects?name={encoded}")
            self.assertEqual(response.status_code, 400, name)
            response = self.client.delete(f"/api/tasks/{encoded}/keep01")
            self.assertEqual(response.status_code, 400, name)
        self.assertIn("keep01", outside.read_text())


class NestedProjectCouchUrls(unittest.TestCase):
    def test_slashes_in_document_ids_are_escaped(self):
        with mock.patch.object(vault_parser, "COUCHDB_URL", "http://couch"), \
             mock.patch.object(vault_parser, "requests") as couch:
            couch.get.return_value.status_code = 404
            vault_parser.couchdb_create_project("Areas/Health")
            vault_parser.couchdb_create_section("Areas/Health", "A/B")
        self.assertEqual(
            [call.args[0] for call in couch.put.call_args_list],
            [
                "http://couch/atreus/project_areas%2Fhealth",
                "http://couch/atreus/section_areas%2Fhealth_a%2Fb",
            ],
        )


if __name__ == "__main__":
    unittest.main()
