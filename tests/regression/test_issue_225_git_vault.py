"""#225: a vault kept in Git, whose object files are read-only, could not be restored."""


def test_a_file_that_is_as_in_the_backup_is_left_alone(client, app_dirs):
    vault = app_dirs.vault
    (vault / "Inbox.md").write_text("old\n")
    (vault / "Same.md").write_text("same\n")
    blob = vault / ".git" / "objects" / "15" / "bfa2"
    blob.parent.mkdir(parents=True)
    blob.write_bytes(b"blob")
    blob.chmod(0o444)
    name = client.post("/api/backups").json()["filename"]
    (vault / "Inbox.md").write_text("new\n")
    before = blob.stat(), (vault / "Same.md").stat()

    response = client.post("/api/backups/restore", json={"filename": name})

    assert response.status_code == 200, response.text
    assert (vault / "Inbox.md").read_text() == "old\n"
    after = blob.stat(), (vault / "Same.md").stat()
    assert [(s.st_ino, s.st_mtime_ns) for s in after] == [(s.st_ino, s.st_mtime_ns) for s in before]
