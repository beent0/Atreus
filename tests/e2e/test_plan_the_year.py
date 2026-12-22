""" "Plan 2027" asks for the Great Deed, the Raids and the Oaths, one step at a time."""
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

from test_app import eventually

NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)


def note(server):
    path = server.vault / "Year/2027.md"
    return path.read_text() if path.exists() else ""


def start(page):
    page.evaluate("switchView('year')")
    page.click("text=Plan 2027")
    expect(page.locator("#plan-title")).to_have_text("The Great Deed")
    return page


@pytest.fixture
def plan(open_page):
    return start(open_page(now=NOW))


def following(page, title):
    page.click("#plan-form [type=submit]")
    expect(page.locator("#plan-title")).to_have_text(title)


def field(page, label):
    return page.get_by_label(label, exact=True)


def test_the_three_steps_fill_the_year(plan, server):
    field(plan, "Great Deed").fill("Run a marathon")
    field(plan, "First day, if you know it").fill("2027-10-10")
    following(plan, "Raids")
    field(plan, "Mar–Apr").fill("Sleep on a mountain")
    following(plan, "Oaths")
    field(plan, "Jan–Mar").fill("Read 10 pages a day")
    field(plan, "Oct–Dec").fill("No phone in bed")
    plan.click("text=Finish")
    expect(plan.locator("#plan-modal")).to_be_hidden()
    expect(plan.locator("#undo-toast-text")).to_have_text("2027: Great Deed named, 1 of 6 Raids, 2 of 4 Oaths")
    expect(plan.locator("#year-title")).to_have_text("2027")
    expect(plan.locator(".year-feat:not(.empty)")).to_have_count(4)
    text = note(server)
    assert "- 2027-10-10 Run a marathon" in text
    assert "- Sleep on a mountain [months:: Mar-Apr]" in text
    assert "- Read 10 pages a day [quarter:: 1]" in text and "- No phone in bed [quarter:: 4]" in text


def test_each_step_is_saved_so_leaving_loses_nothing(plan, server):
    field(plan, "Great Deed").fill("Run a marathon")
    following(plan, "Raids")
    plan.click("#btn-plan-close")
    expect(plan.locator("#plan-modal")).to_be_hidden()
    assert "Run a marathon" in note(server)
    plan.click("text=Plan 2027")  # still offered, and picks up what is there
    expect(field(plan, "Great Deed")).to_have_value("Run a marathon")


def test_going_back_changes_the_same_item(plan, server):
    field(plan, "Great Deed").fill("Run a marathon")
    following(plan, "Raids")
    field(plan, "Jan–Feb").fill("Snow camp")
    plan.click("#plan-back")
    expect(plan.locator("#plan-title")).to_have_text("The Great Deed")
    field(plan, "Great Deed").fill("Swim to the island")
    following(plan, "Raids")
    expect(field(plan, "Jan–Feb")).to_have_value("Snow camp")
    text = note(server)
    assert text.count("## Great Deed") == 1 and "marathon" not in text and "Swim to the island" in text


def test_nothing_named_writes_nothing(plan, server):
    following(plan, "Raids")
    following(plan, "Oaths")
    plan.click("text=Finish")
    expect(plan.locator("#plan-modal")).to_be_hidden()
    assert not (server.vault / "Year").exists()


def test_what_is_there_keeps_its_details(open_page, server):
    (server.vault / "Year").mkdir()
    before = ("# 2027\n\n## Great Deed\n- 2027-10-10 → 2027-10-12 Ironman [category:: Adventure] ^deed01\n\n"
              "## Raids\n- 2027-03-06 Hike [category:: Life] ^hike01\n- Canoe [months:: Mar-Apr] ^cano01\n")
    (server.vault / "Year/2027.md").write_text(before)
    page = start(open_page(now=NOW))
    field(page, "Great Deed").fill("")  # emptied is not deleted
    following(page, "Raids")
    assert note(server) == before
    expect(field(page, "Mar–Apr")).to_have_count(2)
    field(page, "Mar–Apr").first.fill("Long hike")
    following(page, "Oaths")
    assert "- 2027-03-06 Long hike [category:: Life] ^hike01" in note(server)
    page.click("#plan-back")
    page.click("#plan-back")
    expect(page.locator("#plan-title")).to_have_text("The Great Deed")
    field(page, "First day, if you know it").fill("2027-09-01")
    following(page, "Raids")
    assert "- 2027-09-01 → 2027-09-03 Ironman [category:: Adventure] ^deed01" in note(server)


def test_a_refusal_stays_on_the_step_and_is_not_saved_twice(plan, server):
    following(plan, "Raids")
    field(plan, "Jan–Feb").fill("Snow camp")
    field(plan, "Mar–Apr").fill("2027-03-06 Hike")
    plan.click("#plan-form [type=submit]")
    expect(plan.locator("#plan-form-error")).to_contain_text("Could not save")
    field(plan, "Mar–Apr").fill("Hike")
    following(plan, "Oaths")
    assert note(server).count("Snow camp") == 1


def test_leaving_with_something_typed_asks(plan):
    asked = []
    plan.on("dialog", lambda d: asked.append(d.message))
    field(plan, "Great Deed").fill("Run a marathon")
    plan.keyboard.press("Escape")
    expect(plan.locator("#plan-modal")).to_be_hidden()
    assert len(asked) == 1


def test_enter_goes_to_the_next_line_first(plan):
    following(plan, "Raids")
    field(plan, "Jan–Feb").press("Enter")
    expect(field(plan, "Mar–Apr")).to_be_focused()
    field(plan, "Nov–Dec").press("Enter")
    expect(plan.locator("#plan-title")).to_have_text("Oaths")


def test_a_full_year_is_not_offered_again(open_page, server):
    (server.vault / "Year").mkdir()
    pairs = ["Jan-Feb", "Mar-Apr", "May-Jun", "Jul-Aug", "Sep-Oct", "Nov-Dec"]
    (server.vault / "Year/2027.md").write_text(
        "## Great Deed\n- Ironman ^deed01\n## Raids\n" + "".join(f"- R [months:: {p}] ^raid{i}\n" for i, p in enumerate(pairs))
        + "## Oaths\n" + "".join(f"- O [quarter:: {q}] ^oath{q}\n" for q in range(1, 5)))
    page = open_page(now=NOW)
    page.evaluate("switchView('year')")
    expect(page.locator("#year-plan-next")).to_be_visible()
    page.click("#year-next")
    expect(page.locator(".year-feat:not(.empty)")).to_have_count(11)
    expect(page.locator("#year-plan-next")).to_be_hidden()


def test_it_fits_a_phone(open_page):
    page = start(open_page(now=NOW, viewport={"width": 412, "height": 915}, is_mobile=True, has_touch=True))
    following(page, "Raids")
    page.wait_for_timeout(500)
    assert field(page, "Jan–Feb").bounding_box()["height"] >= 44
    last, buttons = field(page, "Nov–Dec").bounding_box(), page.locator("#plan-form .modal-footer").bounding_box()
    assert last["y"] + last["height"] <= buttons["y"] and buttons["y"] + buttons["height"] <= 915
    page.go_back()
    expect(page.locator("#plan-modal")).to_be_hidden()
    expect(page.locator("#year-title")).to_have_text("2027")


def test_a_failed_reading_after_a_save_adds_nothing_twice(plan, server):
    following(plan, "Raids")
    field(plan, "Jan–Feb").fill("Snow camp")
    plan.route("**/api/year/2027", lambda route: route.abort())
    following(plan, "Oaths")
    plan.click("#plan-back")
    expect(field(plan, "Jan–Feb")).to_have_value("Snow camp")
    field(plan, "Jan–Feb").fill("Snow hut")
    following(plan, "Oaths")
    plan.click("text=Finish")
    expect(plan.locator("#undo-toast-text")).to_have_text("2027: no Great Deed yet, 1 of 6 Raids, 0 of 4 Oaths")
    assert note(server).count("[months:: Jan-Feb]") == 1


def test_a_sync_while_opening_does_not_stop_it(open_page):
    page = open_page(now=NOW)
    page.evaluate("switchView('year')")
    expect(page.locator("#year-plan-next")).to_be_visible()
    page.evaluate("""() => {
        document.getElementById('year-plan-next').click();
        refreshYear(); // as a sync does
    }""")
    expect(page.locator("#plan-modal")).to_be_visible()


def test_a_new_deed_can_follow_a_deletion_at_once(open_page, server):
    (server.vault / "Year").mkdir()
    (server.vault / "Year/2027.md").write_text("## Great Deed\n- Ironman ^deed01\n")
    page = open_page(now=NOW)
    page.evaluate("switchView('year')")
    page.click("#year-next")
    page.click(".year-feat:has-text('Ironman')")
    page.click("#span-delete")
    page.click("text=Plan 2027")
    field(page, "Great Deed").fill("Run a marathon")
    following(page, "Raids")
    assert "Run a marathon" in note(server) and "Ironman" not in note(server)


def test_one_deleted_elsewhere_can_be_named_again(open_page, server):
    (server.vault / "Year").mkdir()
    path = server.vault / "Year/2027.md"
    path.write_text("## Great Deed\n- Ironman ^deed01\n")
    page = start(open_page(now=NOW))
    path.write_text("")
    field(page, "Great Deed").fill("Ultra")
    page.click("#plan-form [type=submit]")
    expect(page.locator("#plan-form-error")).to_contain_text("no longer there")
    following(page, "Raids")
    eventually(page, lambda: "- Ultra ^" in note(server))


def test_a_day_without_a_name_is_not_dropped_in_silence(plan):
    asked = []
    plan.on("dialog", lambda d: asked.append(d.message))
    field(plan, "First day, if you know it").fill("2027-10-10")
    plan.click("#plan-form [type=submit]")
    expect(plan.locator("#plan-title")).to_have_text("The Great Deed")
    plan.click("#btn-plan-close")
    expect(plan.locator("#plan-modal")).to_be_hidden()
    assert len(asked) == 1
