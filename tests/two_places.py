"""A phone and its server in one process, each with its own folder, for the tests of the sync.
`Sync.round` does what frontend/server-sync.js does, and can be cut off at any step."""
import os
from contextlib import contextmanager
from pathlib import Path

from backend import activity_db, note_copies, paths, phone_sync
from backend.routes import backups
from backend.routes.copies import SentCopy, describe_copy, read_notes, take_notes


class CutOff(BaseException):
    """The app or the server ends here."""


class Place:
    def __init__(self, root: Path):
        self.root, self.vault = root, root / "vault"
        self.vault.mkdir(parents=True)
        with self:
            activity_db.init_db()

    def __enter__(self):
        self.before = os.environ.get("OBSIDIAN_VAULT_PATH"), activity_db.DB_PATH, backups.BACKUP_DIR, paths.APP_DIR
        os.environ["OBSIDIAN_VAULT_PATH"] = str(self.vault)
        activity_db.DB_PATH = str(self.root / "activity.db")
        backups.BACKUP_DIR, paths.APP_DIR = str(self.root / "backups"), str(self.root)
        return self

    def __exit__(self, *_):
        vault, activity_db.DB_PATH, backups.BACKUP_DIR, paths.APP_DIR = self.before
        os.environ.pop("OBSIDIAN_VAULT_PATH", None) if vault is None else os.environ.update(OBSIDIAN_VAULT_PATH=vault)

    def write(self, name, text):
        file = self.vault / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="")

    def notes(self):
        with self:
            return note_copies.read_copy()[0]

    def backups(self):
        return sorted(file.name for file in (self.root / "backups").glob("pre_sync_*.zip"))


class Sync:
    def __init__(self, phone: Place, server: Place):
        self.phone, self.server = phone, server
        self.between = lambda step: None  # what else happens before each step
        self.asked = []

    def round(self, answer=None):
        """Returns what the page would show: "same", "sent", "ask" or "again"."""
        self.between("describe")
        with self.server:
            there = describe_copy()
        self.between("compare")
        with self.phone:
            plan = phone_sync.compare(there)
        if plan["same"] and not plan["first"]:
            return "same"
        self.between("read")
        with self.server:
            notes = read_notes(plan["fetch"])
        self.between("join")
        with self.phone:
            joined = phone_sync.join(there, notes, answer)
        if joined.get("again"):
            return "again"
        if joined.get("ask"):
            self.asked.append(joined["ask"])
            return "ask"
        self.conflicts = joined["conflicts"]
        self.between("send")
        with self.server:
            known = take_notes(SentCopy(**joined["send"]))
        self.between("sent")
        with self.phone:
            phone_sync.sent(known, joined["send"]["settings"], joined["round"])
        return "sent"

    def until_same(self, answer=None):
        for _ in range(6):
            if self.round(answer) == "same":
                assert self.phone.notes() == self.server.notes()
                return
        raise AssertionError("the two never agreed")


@contextmanager
def cut_off_after(writes: int):
    """Ends the process, so to speak, after some files were written."""
    left, write = [writes], note_copies.write_atomic

    def counted(*args, **kwargs):
        if left[0] <= 0:
            raise CutOff
        left[0] -= 1
        return write(*args, **kwargs)
    note_copies.write_atomic = counted
    try:
        yield
    finally:
        note_copies.write_atomic = write
