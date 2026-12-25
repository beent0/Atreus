"""#330: on a narrow phone the next-month arrow dropped to a line of its own."""
import pytest
from playwright.sync_api import expect

from test_year_view import NOW, in_year, note  # noqa: F401 (fixtures)


@pytest.mark.parametrize("width", [320, 360])
def test_the_month_keeps_both_arrows_on_its_line(open_page, note, width):  # noqa: F811
    page = in_year(open_page(now=NOW, viewport={"width": width, "height": 740}, is_mobile=True, has_touch=True))
    page.click(".year-mini[data-month='9']")
    expect(page.locator("#year-title")).to_have_text("September 2027")

    def middle(selector):
        box = page.locator(selector).bounding_box()
        return box["y"] + box["height"] / 2

    assert abs(middle("#year-prev") - middle("#year-title")) < 4
    assert abs(middle("#year-next") - middle("#year-title")) < 4
