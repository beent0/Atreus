"""Saved filters live on the server, so every device has them (#29)."""


def test_a_saved_filter_is_listed_replaced_and_deleted(client):
    assert client.get("/api/filters").json() == []
    client.post("/api/filters", json={"name": "Work", "query": "@work"})
    client.post("/api/filters", json={"name": " Now ", "query": " today & p1 "})
    saved = client.post("/api/filters", json={"name": "Work", "query": "@work & overdue"}).json()
    assert saved == [{"name": "Now", "query": "today & p1"}, {"name": "Work", "query": "@work & overdue"}]
    assert client.delete("/api/filters", params={"name": "Now"}).json() == saved[1:]
    assert client.get("/api/filters").json() == saved[1:]


def test_a_filter_needs_a_name_and_a_query(client):
    assert client.post("/api/filters", json={"name": " ", "query": "p1"}).status_code == 400
    assert client.post("/api/filters", json={"name": "x", "query": ""}).status_code == 400
