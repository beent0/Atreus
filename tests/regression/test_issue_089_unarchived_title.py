"""An unarchived task is named in the activity log (#89)."""


def test_unarchiving_logs_the_title(client, make_task):
    client.post("/api/tasks", json=make_task())
    client.post("/api/tasks/Inbox/task01/archive")
    client.post("/api/tasks/Inbox/task01/unarchive")
    [logged] = [a for a in client.get("/api/activity").json() if a["action"] == "unarchived"]
    assert logged["task_title"] == "Run"
