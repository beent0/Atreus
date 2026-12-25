"""Archiving a subtask puts no estimate on a parent that has none (#299)."""


def tasks(client):
    return {t["id"]: t for t in client.get("/api/tasks").json()}


def archive(client, task_id):
    assert client.post(f"/api/tasks/Inbox/{task_id}/archive").status_code == 200


def test_a_parent_without_an_estimate_gets_no_spent_time(client, vault):
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Trip ^par001\n"
                                    "    - [ ] pack ^sub001\n"
                                    "    - [ ] book [duration:: 1h] ^sub002\n")
    archive(client, "sub001")
    archive(client, "sub002")
    assert "[spent::" not in (vault / "Inbox.md").read_text()


def test_the_time_goes_to_the_estimate_above_it(client, vault):
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Move [duration:: 5h] ^top001\n"
                                    "    - [ ] Trip ^par001\n"
                                    "        - [ ] pack [duration:: 2h] ^sub001\n")
    archive(client, "sub001")
    after = tasks(client)
    assert after["par001"]["spent"] is None
    # Trip still counts the 30m guess, so 2h stay taken from Move.
    assert after["top001"]["spent"] == "1h30m"
