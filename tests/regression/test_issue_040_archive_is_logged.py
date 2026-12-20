"""Completing a task by archiving it shows in the activity log (#40)."""


def completions(client):
    return [a for a in client.get("/api/activity").json() if a["action"] == "completed"]


def test_archiving_an_open_task_logs_its_completion(client, make_task):
    client.post("/api/tasks", json=make_task(priority=2))
    client.post("/api/tasks/Inbox/task01/archive")
    [logged] = completions(client)
    assert (logged["task_id"], logged["task_title"], logged["project"]) == ("task01", "Run", "Inbox")
    assert logged["details"] == {"priority": 2}


def test_archiving_a_completed_task_does_not_log_it_twice(client, make_task):
    client.post("/api/tasks", json=make_task())
    client.post("/api/tasks/task01/toggle")
    client.post("/api/tasks/Inbox/task01/archive")
    assert len(completions(client)) == 1
