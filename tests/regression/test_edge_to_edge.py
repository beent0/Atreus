"""The Android app draws behind the status bar and the camera cutout instead of leaving a gray bar."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_the_page_asks_to_cover_the_whole_screen():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "viewport-fit=cover" in re.search(r'<meta name="viewport"[^>]*>', html).group(0)


def test_the_app_pads_its_header_for_the_status_bar():
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    assert "env(safe-area-inset-top" in css
    # Older Android WebViews report env() as 0; Capacitor sets its own variable with the real value.
    assert re.search(r"--inset-top:\s*var\(--safe-area-inset-top,\s*env\(safe-area-inset-top", css)


def test_the_system_bars_keep_light_icons_on_the_dark_app():
    config = json.loads((ROOT / "capacitor.config.json").read_text(encoding="utf-8"))
    bars = config["plugins"]["SystemBars"]
    assert bars["style"] == "DARK"
    assert bars["initialViewportFitValueHint"] == "cover"


def test_the_phone_header_rules_that_use_important_also_add_the_inset():
    """The phone rules set the header height and padding with !important, so the inset must beat them."""
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    phone_end = css[css.index("EDGE TO EDGE"):]
    phone = phone_end[phone_end.index("@media (max-width: 576px)"):]
    for rule in ("calc(64px + var(--inset-top)) !important",
                 "padding: var(--inset-top) 16px 0 !important"):
        assert rule in phone
    # The tall header grows with its text, from a least height that has the inset in it
    for height in (236, 172):
        assert f"min-height: calc({height}px + var(--inset-top))" in phone_end
