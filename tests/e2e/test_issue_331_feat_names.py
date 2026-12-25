"""#331: the names of Raids and Oaths were cut to a few letters."""
import pytest
from playwright.sync_api import expect

from test_year_view import NOW, in_year, note  # noqa: F401 (fixtures)


@pytest.mark.parametrize("width", [360, 1280])
def test_a_raid_and_an_oath_can_be_read_in_the_strip(open_page, note, width):  # noqa: F811
    note.write_text("# 2027\n\n## Raids\n- Sleep in the snow [months:: Jan-Feb] ^snow01\n"
                    "- Hike [months:: Mar-Apr] ^hike01\n\n## Oaths\n- Read ten pages a day [quarter:: 1] ^read01\n")
    page = open_page(now=NOW, viewport={"width": width, "height": 800})
    page.evaluate("switchView('year')")
    for text in ("Sleep in the snow", "Read ten pages a day"):
        name = page.locator(".year-feat-name", has_text=text)
        expect(name).to_be_visible()
        assert name.evaluate("e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight + 1")
