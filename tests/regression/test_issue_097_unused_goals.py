"""The daily and weekly goals were saved and never used (#97)."""


def test_settings_save_without_goals_and_name_none(client):
    assert client.post("/api/settings", json={"obsidian_vault_path": ""}).status_code == 200
    assert not {"daily_goal", "weekly_goal"} & client.get("/api/settings").json().keys()


def test_an_older_app_that_still_sends_them_can_save(client):
    body = {"obsidian_vault_path": "", "daily_goal": 5, "weekly_goal": 30, "week_start": "sunday"}
    assert client.post("/api/settings", json=body).status_code == 200
    assert client.get("/api/settings").json()["week_start"] == "sunday"
