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


def test_two_are_counted(vault):
    reply, _ = assistant.parse_assistant_actions("[ACTION: CREATE_TASK] and [ACTION: CREATE_TASK] here")
    assert reply == "and  here\n\n(2 proposed changes could not be read and are left out.)"


def test_a_long_run_of_them_is_read_quickly(vault):
    start = time.monotonic()
    assistant.parse_assistant_actions("[ACTION: CREATE_TASK | title: a " * 5000)
    assert time.monotonic() - start < 2
