"""Workload's two daily limits, stored in minutes (#278)."""
from test_api import ok


def test_the_limits_are_stored_and_an_older_app_leaves_them(client, vault):
    settings = ok(client.get("/api/settings"))
    assert (settings["weekday_limit"], settings["weekend_limit"]) == (240, 240)
    ok(client.post("/api/settings/daily-limits", json={"weekday_limit": 360, "weekend_limit": 0}))
    ok(client.post("/api/settings", json={"obsidian_vault_path": ""}))
    settings = ok(client.get("/api/settings"))
    assert (settings["weekday_limit"], settings["weekend_limit"]) == (360, 0)
    assert client.post("/api/settings/daily-limits", json={"weekday_limit": -1, "weekend_limit": 60}).status_code == 422
