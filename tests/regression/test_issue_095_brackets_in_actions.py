"""An assistant action keeps a title with brackets whole (#95)."""
import pytest

from backend.routes import assistant


def propose_and_approve(client, text):
    reply, actions = assistant.parse_assistant_actions(text)
    client.post("/api/assistant/actions", json={"actions": actions})
    return reply


@pytest.mark.parametrize("title", ["Fix [bug] today", "[urgent] Call", "Array a[0]", "Smile :["])
def test_a_title_with_brackets_is_kept_whole(client, title):
    reply = propose_and_approve(client,
        f"Done.\n[ACTION: CREATE_TASK | title: {title} | project: Inbox]")
    assert reply == "Done."
    assert [t["title"] for t in client.get("/api/tasks").json()] == [title]


def test_two_actions_on_one_line_stay_apart(client):
    reply = propose_and_approve(client,
        "Ok [ACTION: CREATE_TASK | title: A [1]] [ACTION: CREATE_TASK | title: B] (see [notes]).")
    assert reply == "Ok   (see [notes])."
    assert sorted(t["title"] for t in client.get("/api/tasks").json()) == ["A [1]", "B"]
