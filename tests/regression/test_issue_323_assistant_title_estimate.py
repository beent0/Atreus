"""The assistant cannot write a time estimate or time spent into a title (#323)."""
import pytest

from backend.routes import assistant

NOTE = "## Tasks\n- [ ] Run [duration:: 1h] ^run001\n"


@pytest.mark.parametrize("field", ["[duration:: 2h]", "[spent:: 5h]"])
@pytest.mark.parametrize("action, params", [
    ("EDIT_TASK", {"id": "run001"}),
    ("CREATE_TASK", {}),
])
def test_it_is_refused(client, vault, action, params, field):
    (vault / "Inbox.md").write_text(NOTE)
    with pytest.raises(assistant.ActionFailed, match="cannot hold a field"):
        assistant.run_assistant_action(action, {**params, "title": f"Jog {field}"})
    assert (vault / "Inbox.md").read_text() == NOTE
