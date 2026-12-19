"""Two completions can reach the server together and must both survive (#7)."""
import builtins
import time
from concurrent.futures import ThreadPoolExecutor

from backend import vault_parser


def test_archiving_two_tasks_at_once_keeps_both(vault, monkeypatch):
    def slow_open(*args, **kwargs):
        handle = builtins.open(*args, **kwargs)
        time.sleep(0.02)  # widen the gap between reading a file and writing it back
        return handle

    ids = ["plant1", "cat001"]
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Water ^plant1\n- [ ] Feed ^cat001\n")
    monkeypatch.setattr(vault_parser, "open", slow_open, raising=False)
    with ThreadPoolExecutor(2) as pool:
        assert all(pool.map(lambda i: vault_parser.archive_task("Inbox", i), ids))

    archived = (vault / "Archive" / "Inbox.md").read_text()
    left = (vault / "Inbox.md").read_text()
    for task_id in ids:
        assert archived.count(f"^{task_id}") == 1 and f"^{task_id}" not in left
