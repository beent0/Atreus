"""A tick sent twice, as after a lost answer, does not undo the first."""
import pytest

DAILY = "## Tasks\n- [ ] Water [due:: 2026-03-04] [repeat:: every day] ^water1\n"


def tick(client, wanted=None):
    query = {} if wanted is None else {"completed": wanted}
    return client.post("/api/tasks/water1/toggle", params=query)


def states(client):
    return sorted((t["completed"], t["title"]) for t in client.get("/api/tasks").json())


@pytest.mark.parametrize("text", ["## Tasks\n- [ ] Water ^water1\n", DAILY])
def test_ticking_twice_leaves_the_same_as_once(client, vault, text):
    (vault / "Inbox.md").write_text(text)
    assert tick(client, True).status_code == 200
    once = (vault / "Inbox.md").read_text()
    assert tick(client, True).json()["next_due"] is None
    assert (vault / "Inbox.md").read_text() == once


def test_a_second_tick_keeps_the_day_of_the_first(client, vault):
    done = "## Tasks\n- [x] Water [completion:: 2026-03-04] ^water1\n"
    (vault / "Inbox.md").write_text(done)
    tick(client, True)
    assert (vault / "Inbox.md").read_text() == done


def test_unticking_twice_leaves_it_open(client, vault):
    (vault / "Inbox.md").write_text("## Tasks\n- [x] Water [completion:: 2026-03-04] ^water1\n")
    tick(client, False)
    tick(client, False)
    assert states(client) == [(False, "Water")]


def test_an_older_app_that_does_not_say_still_flips(client, vault):
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Water ^water1\n")
    tick(client)
    assert states(client) == [(True, "Water")]
    tick(client)
    assert states(client) == [(False, "Water")]


def test_a_tick_sent_twice_is_logged_once(client, vault):
    (vault / "Inbox.md").write_text(DAILY)
    tick(client, True)
    tick(client, True)
    assert [a["action"] for a in client.get("/api/activity").json()] == ["completed"]
