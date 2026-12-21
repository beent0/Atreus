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


def test_the_system_bars_keep_light_icons_on_the_dark_app():
    config = json.loads((ROOT / "capacitor.config.json").read_text(encoding="utf-8"))
    bars = config["plugins"]["SystemBars"]
    assert bars["style"] == "DARK"
    assert bars["initialViewportFitValueHint"] == "cover"
