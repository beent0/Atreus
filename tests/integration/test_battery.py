"""Today's battery is stored for its day, and the stats hold what was completed (#365)."""
from datetime import date

from test_api import ok


def test_the_battery_is_stored_with_its_day(client, vault):
    assert ok(client.get("/api/settings"))["battery"] is None
    ok(client.post("/api/settings/battery", json={"date": "2026-03-04", "level": 60}))
    ok(client.post("/api/settings", json={"obsidian_vault_path": ""}))  # the other settings leave it
    assert ok(client.get("/api/settings"))["battery"] == {"date": "2026-03-04", "level": 60}
    ok(client.post("/api/settings/battery", json={"date": "2026-03-04", "level": None}))
    assert ok(client.get("/api/settings"))["battery"]["level"] is None


def test_a_level_that_is_none_is_refused(client, vault):
    for level in (-10, 110, 55, "full"):
        assert client.post("/api/settings/battery", json={"date": "2026-03-04", "level": level}).status_code == 422
    assert client.post("/api/settings/battery", json={"date": "today", "level": 50}).status_code == 422
    assert client.post("/api/settings/battery", json={"date": "2026-03-04"}).status_code == 422


def test_the_stats_hold_the_time_of_what_was_completed_today(client, vault):
    (vault / "Inbox.md").write_text("## Tasks\n- [ ] Report [duration:: 1h] #work ^report\n")
    ok(client.post("/api/tasks/Inbox/report/archive"))
    today = date.today().isoformat()
    [done] = ok(client.get(f"/api/stats?today={today}"))["done_today"]
    assert (done["title"], done["duration"], done["labels"]) == ("Report", "1h", ["work"])
    assert ok(client.get("/api/stats?today=2000-01-01"))["done_today"] == []
