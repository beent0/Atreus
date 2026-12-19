"""Labels on the accent gradient are readable (#15)."""
import re

import pytest


def luminance(rgb):
    channels = [c / 255 for c in rgb]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first, second):
    dark, light = sorted([luminance(first), luminance(second)])
    return (light + 0.05) / (dark + 0.05)


def rgb_colors(css):
    return [tuple(map(int, found)) for found in re.findall(r"rgb\((\d+), (\d+), (\d+)\)", css)]


@pytest.mark.parametrize("selector", [
    "#header-quick-add-btn",
    "#btn-task-modal-save",
    ".calendar-day.today .day-number",
    "#ai-chat-toggle",
    ".ai-msg-user",
])
def test_label_contrasts_with_every_gradient_stop(page, selector):
    page.evaluate("switchView('calendar')")
    page.evaluate("""document.querySelector('#ai-chat-messages-container')
        .insertAdjacentHTML('beforeend', '<div class="ai-msg ai-msg-user">Hi</div>')""")
    color, background = page.locator(selector).evaluate(
        "el => [getComputedStyle(el).color, getComputedStyle(el).backgroundImage]")
    stops = rgb_colors(background)
    assert stops
    for stop in stops:
        assert contrast(rgb_colors(color)[0], stop) >= 4.5, stop
