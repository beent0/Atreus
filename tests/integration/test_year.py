"""The Year: spans, the Great Deed, Raids and Oaths, kept in Year/YYYY.md."""
import pytest


@pytest.fixture
def save(client):
    def send(expect=200, **fields):
        body = {"year": 2027, "kind": "span", "title": "Ski trip", "first": "2027-02-12",
                "last": "2027-02-18", **fields}
        response = client.post("/api/year/items", json=body)
        assert response.status_code == expect, response.text
        return response.json()
    return send


def items(client, year=2027):
    response = client.get(f"/api/year/{year}")
    assert response.status_code == 200, response.text
    return response.json()["items"]


def test_an_unplanned_year_is_empty_and_writes_nothing(client, vault):
    assert items(client) == []
    assert not (vault / "Year").exists()


def test_a_span_is_a_readable_line(client, vault, save):
    item = save(category="Adventure", pencilled=True)["item"]
    assert (vault / "Year/2027.md").read_text() == (
        "# 2027\n\n## Spans\n"
        f"- 2027-02-12 → 2027-02-18 Ski trip [category:: Adventure] [pencilled:: yes] ^{item['id']}\n")
    assert items(client) == [{
        "id": item["id"], "year": 2027, "kind": "span", "title": "Ski trip", "first": "2027-02-12",
        "last": "2027-02-18", "category": "Adventure", "pencilled": True, "months": None, "quarter": None}]


def test_one_day_needs_no_last_day(client, vault, save):
    save(last=None)
    assert "- 2027-02-12 Ski trip ^" in (vault / "Year/2027.md").read_text()
    assert items(client)[0]["last"] == "2027-02-12"


def test_undated_deed_raid_and_oath(client, vault, save):
    save(kind="deed", title="Run a marathon", first=None, last=None)
    save(kind="raid", title="Hike", first=None, last=None, months=2)
    save(kind="oath", title="Read", first=None, last=None, quarter=3)
    text = (vault / "Year/2027.md").read_text()
    for part in ("## Great Deed\n- Run a marathon ^", "## Raids\n- Hike [months:: Mar-Apr] ^",
                 "## Oaths\n- Read [quarter:: 3] ^"):
        assert part in text
    assert [(i["kind"], i["months"], i["quarter"]) for i in items(client)] == [
        ("deed", None, None), ("raid", 2, None), ("oath", None, 3)]


def test_a_dated_raid_takes_its_months_from_its_first_day(client, save):
    raid = save(kind="raid", title="Hike", first=None, last=None, months=2)["item"]
    save(id=raid["id"], kind="raid", title="Hike", first="2027-06-30", last="2027-07-02", months=2)
    [item] = items(client)
    assert (item["id"], item["months"]) == (raid["id"], 3)


def test_editing_keeps_everything_else_in_the_note(client, vault, save):
    (vault / "Year").mkdir()
    note = vault / "Year/2027.md"
    note.write_text("# 2027\n\nMy year.\n\n## Spans\n- 2027-05-01 Fair ^fair01\n  - with Ana\n\n## Notes\n- not a span\n")
    save(id="fair01", title="Book fair", first="2027-05-01", last="2027-05-03")
    assert note.read_text() == ("# 2027\n\nMy year.\n\n## Spans\n- 2027-05-01 → 2027-05-03 Book fair ^fair01\n"
                                "  - with Ana\n\n## Notes\n- not a span\n")


def test_lines_written_by_hand_get_an_id(client, vault):
    (vault / "Year").mkdir()
    note = vault / "Year/2027.md"
    note.write_text("## Spans\n- 2027-05-01 -> 2027-05-02 Fair\n- no date\n- 2027-02-30 Not a day\n")
    [item] = items(client)
    assert (item["title"], item["last"]) == ("Fair", "2027-05-02")
    assert f"Fair ^{item['id']}\n- no date\n- 2027-02-30 Not a day\n" in note.read_text()
    assert items(client) == [item]


def test_a_changed_kind_moves_the_line_with_what_is_under_it(client, vault):
    (vault / "Year").mkdir()
    note = vault / "Year/2027.md"
    note.write_text("## Spans\n- 2027-05-01 Hike ^hike01\n  - boots\n- 2027-06-01 Fair ^fair01\n")
    client.post("/api/year/items", json={"id": "hike01", "year": 2027, "kind": "raid",
                                         "title": "Hike", "first": "2027-05-01"})
    assert note.read_text() == ("## Raids\n- 2027-05-01 Hike ^hike01\n  - boots\n\n"
                                "## Spans\n- 2027-06-01 Fair ^fair01\n")


def test_a_span_over_new_year_shows_in_both(client, vault, save):
    save(first="2027-12-28", last="2028-01-03")
    assert [i["year"] for i in items(client, 2028)] == [2027]
    assert not (vault / "Year/2028.md").exists()
    save(first="2027-11-01", last="2027-11-02", title="Home")
    assert [i["title"] for i in items(client, 2028)] == ["Ski trip"]


def test_a_span_moved_to_another_year_changes_note(client, vault, save):
    item = save()["item"]
    save(id=item["id"], first="2028-02-12", last="2028-02-18")
    assert items(client) == []
    [moved] = items(client, 2028)
    assert (moved["id"], moved["year"]) == (item["id"], 2028)


def write(vault, text, year=2027):
    (vault / "Year").mkdir(exist_ok=True)
    note = vault / f"Year/{year}.md"
    note.write_text(text)
    return note


def test_a_new_span_in_another_year_leaves_the_shown_one_alone(client, vault, save):
    save(year=2026)
    assert [f.name for f in (vault / "Year").iterdir()] == ["2027.md"]


def test_an_id_is_all_that_reading_adds(client, vault):
    lines = ["- 2027-01-05 Run daily [quarter:: 1]", "- 2027-02-01  Trip [pencilled:: maybe]"]
    note = write(vault, f"## Oaths\n{lines[0]}\n\n## Spans\n{lines[1]}\n{lines[1]} ^same01\n{lines[1]} ^same01\n")
    ids = [i["id"] for i in items(client)]
    assert len(set(ids)) == 4
    assert note.read_text() == (f"## Oaths\n{lines[0]} ^{ids[0]}\n\n## Spans\n{lines[1]} ^{ids[1]}\n"
                                f"{lines[1]} ^same01\n{lines[1]} ^{ids[3]}\n")


def test_empty_headings_stay(client, vault, save):
    note = write(vault, "## Great Deed\n\n## Raids\n\n## Spans\n- 2027-05-01 Fair ^fair01\n")
    save()
    assert note.read_text().startswith("## Great Deed\n\n## Raids\n\n## Spans\n")
    client.delete("/api/year/2027/items/fair01")
    assert note.read_text().startswith("## Great Deed\n\n## Raids\n\n## Spans\n")


def test_deleting_takes_all_of_the_notes_under_an_item(client, vault):
    note = write(vault, "## Spans\n- 2027-05-01 Fair ^fair01\n  - one\n\n  two\n\nMine.\n")
    client.delete("/api/year/2027/items/fair01")
    assert note.read_text() == "## Spans\n\nMine.\n"


def test_only_one_great_deed(client, save):
    deed = save(kind="deed", title="Marathon", first=None, last=None)["item"]
    save(expect=400, kind="deed", title="Ironman", first=None, last=None)
    save(id=deed["id"], kind="deed", title="Ultra", first=None, last=None)
    save(kind="deed", title="Ironman", first=None, last=None, year=2028)


@pytest.mark.parametrize("fields", [
    {"title": "  "},
    {"first": None, "last": None},
    {"first": "2027-02-30"},
    {"last": "2027-02-01"},
    {"last": "2029-01-01"},
    {"kind": "holiday"},
    {"kind": "raid", "first": None, "last": None},
    {"kind": "raid", "first": None, "last": None, "months": 7},
    {"kind": "deed", "first": "2028-01-01", "last": "2028-01-01"},
    {"kind": "oath", "first": None, "last": None, "quarter": 5},
    {"category": "A]B"},
    {"title": "Trip [category:: Work]"},
])
def test_refuses_what_it_could_not_read_back(client, vault, save, fields):
    save(expect=400, **fields)
    assert not (vault / "Year").exists()


def test_a_title_may_look_like_an_id(client, save):
    save(title="Trip ^abc")
    assert [i["title"] for i in items(client)] == ["Trip ^abc"]


def test_a_title_stays_one_line(client, save):
    save(title="Ski\n- 2027-01-01 trip")
    assert [i["title"] for i in items(client)] == ["Ski - 2027-01-01 trip"]


def test_delete(client, vault, save):
    item = save()["item"]
    save(title="Other")
    assert client.delete(f"/api/year/2027/items/{item['id']}").status_code == 200
    assert [i["title"] for i in items(client)] == ["Other"]
    assert client.delete(f"/api/year/2027/items/{item['id']}").status_code == 404
    save(expect=404, id=item["id"])


def test_year_notes_are_not_projects(client, vault, save):
    save()
    (vault / "Year/2027.md").open("a").write("- [ ] A checkbox\n")
    (vault / "Year/Ideas.md").write_text("## Tasks\n- [ ] Learn to sail\n")
    assert [p["name"] for p in client.get("/api/projects").json()] == ["Year/Ideas"]
    assert [t["title"] for t in client.get("/api/tasks").json()] == ["Learn to sail"]
    assert "- [ ] A checkbox\n" in (vault / "Year/2027.md").read_text()


def test_a_project_cannot_take_a_year_note(client, make_task):
    assert client.post("/api/projects", json={"name": "Year/2027"}).status_code == 400
    assert client.post("/api/tasks", json=make_task(project="Year/2027")).status_code == 400


def test_categories(client, save):
    names = [c["name"] for c in client.get("/api/year/2027").json()["categories"]]
    assert names == ["Uni", "Work", "Life", "Adventure"]
    save(category="Adventure")
    save(category="Work", title="Launch", first="2026-03-01", last="2026-03-02")
    renamed = [{"name": "Travel", "color": "ice", "was": "Adventure"}, {"name": "Job", "color": "rose", "was": "Work"}]
    assert client.put("/api/year/categories", json={"categories": renamed}).status_code == 200
    year = client.get("/api/year/2027").json()
    assert year["categories"] == [{"name": "Travel", "color": "ice"}, {"name": "Job", "color": "rose"}]
    assert year["items"][0]["category"] == "Travel"
    assert items(client, 2026)[0]["category"] == "Job"


def test_two_categories_can_swap_names(client, save):
    save(category="Uni")
    save(category="Work", title="Launch")
    swapped = [{"name": "Work", "color": "ice", "was": "Uni"}, {"name": "Uni", "color": "rose", "was": "Work"}]
    client.put("/api/year/categories", json={"categories": swapped})
    assert {i["title"]: i["category"] for i in items(client)} == {"Ski trip": "Work", "Launch": "Uni"}


@pytest.mark.parametrize("categories", [
    [{"name": "", "color": "ice"}],
    [{"name": "A]", "color": "ice"}],
    [{"name": "A", "color": "url(x)"}],
    [{"name": "A", "color": "ice"}, {"name": "a", "color": "ice"}],
])
def test_bad_categories_are_refused(client, categories):
    assert client.put("/api/year/categories", json={"categories": categories}).status_code == 400


@pytest.mark.parametrize("year", ["0", "99999", "x"])
def test_not_a_year(client, year):
    assert client.get(f"/api/year/{year}").status_code in (400, 422)
