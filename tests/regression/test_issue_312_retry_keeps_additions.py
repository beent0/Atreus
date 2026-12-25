"""Saving a new task again after a lost answer keeps what was added elsewhere meanwhile (#312)."""
import pytest

PARENT = "- [ ] Parent ^par001"
ADDED = ("[due:: 2027-01-05] [completion:: 2026-12-25]", "      - colour code RAL 9010, ask Ana")
# As the app's form sends a new task: every field it has, the empty ones too.
EMPTY = dict.fromkeys(("due_date", "due_time", "deadline", "recurring", "duration"))


def put(vault, text):
    (vault / "Inbox.md").write_text(f"## Tasks\n{text}\n")


@pytest.fixture(params=["task", "subtask"])
def case(request, client, vault, make_task):
    """The first send, then the edit made by hand before the second one."""
    sub = request.param == "subtask"
    indent, above = ("    ", PARENT + "\n") if sub else ("", "")
    url = "/api/tasks/Inbox/par001/subtasks" if sub else "/api/tasks"
    first = make_task(id="new001", title="Buy paint", **EMPTY)
    put(vault, PARENT)

    def send(**fields):
        assert client.post(url, json={**first, **fields}).status_code == 200
        return (vault / "Inbox.md").read_text()

    def edit():
        put(vault, f"{above}{indent}- [x] Buy paint #shop {ADDED[0]} ^new001\n{indent}  {ADDED[1].strip()}")
        return (vault / "Inbox.md").read_text()

    send()
    return first, send, edit


def test_what_was_added_since_is_kept(case):
    first, send, edit = case
    edited = edit()
    assert send(first_sent=first) == edited


def test_what_was_changed_in_the_form_since_is_saved(case):
    first, send, edit = case
    edited = edit()
    assert send(title="Buy blue paint", first_sent=first) == edited.replace("Buy paint", "Buy blue paint")


def test_a_first_send_that_never_arrived_is_added(client, vault, make_task):
    put(vault, PARENT)
    task = make_task(id="new001", title="Buy paint")
    assert client.post("/api/tasks", json={**task, "first_sent": task}).status_code == 200
    assert (vault / "Inbox.md").read_text().count("Buy paint ^new001") == 1
