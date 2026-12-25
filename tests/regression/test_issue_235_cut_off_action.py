"""An action tag without its end does not take the next one with it, and is reported (#235)."""
import time

import pytest

from backend.routes import assistant

LEFT_OUT = "(One proposed change could not be read and is left out.)"


@pytest.mark.parametrize("between", ["\n", " "])
def test_the_next_action_is_kept(client, make_task, between):
    client.post("/api/tasks", json=make_task())
    reply, actions = assistant.parse_assistant_actions(
        f"Ok.\n[ACTION: CREATE_TASK | title: One | project: Inbox{between}[ACTION: COMPLETE_TASK | id: task01]")
    assert [a["summary"] for a in actions] == ["Complete “Run”"]
    assert reply == f"Ok.\n\n{LEFT_OUT}"


@pytest.mark.parametrize("cut", ["[ACTION: CREATE_TASK | title: Fo", "[ACTION:", "[ACTION: CREATE_TASK]",
                                 "[ACTION: CREATE_TASK | title: See [note"])
def test_a_cut_off_end_is_not_shown_raw(vault, cut):
    assert assistant.parse_assistant_actions(f"Ok. {cut}") == (f"Ok.\n\n{LEFT_OUT}", [])


@pytest.mark.parametrize("cut", [
    "[ACTION: EDIT_TASK | id: task01 | title: [urgent] Call John | due_da",
    "[ACTION: CREATE_TASK | title: Fix [bug] and more | project: In",
    "[ACTION: CREATE_TASK | title: Fix [bug]",
    "[ACTION: CREATE_TASK | title: Read [[Note]] and",
    "[ACTION: CREATE_TASK | title: Smile :] today | project: Inbox]",  # a lone one ends the tag early
    "[ACTION: CREATE_TASK | title: Smile :]]",
    "[ACTION: CREATE_TASK | title: Read A | B]",
    "[ACTION: CREATE_TASK | title: See [a | b] now]",
])
def test_a_shortened_value_is_never_proposed(vault, cut):
    assert assistant.parse_assistant_actions(f"Ok. {cut}") == (f"Ok.\n\n{LEFT_OUT}", [])


def test_text_after_a_cut_off_tag_is_not_part_of_it(vault):
    reply, actions = assistant.parse_assistant_actions("[ACTION: CREATE_TASK | title: Milk\n\nSee 1]. Bye")
    assert (reply, actions) == (f"See 1]. Bye\n\n{LEFT_OUT}", [])


@pytest.mark.parametrize("tag, title", [
    ("[ACTION: CREATE_TASK | title: [urgent] Call John]", "[urgent] Call John"),
    ("[ACTION: CREATE_TASK | title: Read [[Note]] | project: Inbox]", "Read [[Note]]"),
    ("[ACTION: CREATE_TASK\n  | title: A\n  | project: Inbox\n]", "A"),
    ("[ACTION: CREATE_TASK |\n title: A |\n project: Inbox | ]", "A"),
    ("[[ACTION: CREATE_TASK | title: A]]", "A"),
    ("[action: create_task | title: A]", "A"),
    ("[ACTION : CREATE_TASK | title: A]", "A"),
])
def test_a_complete_tag_is_read_whole(vault, tag, title):
    _, [action] = assistant.parse_assistant_actions(tag)
    assert (action["type"], action["params"]["title"]) == ("CREATE_TASK", title)


def test_ordinary_brackets_are_left_in_the_reply(vault):
    text = "Do the [Action: items] first [1]."
    assert assistant.parse_assistant_actions(text) == (text, [])


def test_two_are_counted(vault):
    reply, _ = assistant.parse_assistant_actions("[ACTION: CREATE_TASK] and [ACTION: CREATE_TASK] here")
    assert reply == "and  here\n\n(2 proposed changes could not be read and are left out.)"


@pytest.mark.parametrize("text", [
    "[ACTION: CREATE_TASK | title: a " * 5000, "[ACTION: A |" + " " * 100000, "[ACTION:" + " " * 100000,
    "[ACTION: A | t: " + "\n" * 100000, "[ACTION: A | " + "[" * 100000, "[ACTION: A | " + "[x]" * 50000,
    "[ACTION: " + "a" * 100000, "[" + " " * 100000, "[ action" + " " * 100000,
    "[ACTION: A | t: a] b " * 5000,
])
def test_a_long_run_of_anything_is_read_quickly(vault, text):
    start = time.monotonic()
    assistant.parse_assistant_actions(text)
    assert time.monotonic() - start < 2
