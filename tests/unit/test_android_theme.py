import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from scripts.android_theme import GOLD, NIGHT, SURFACE, dark

ROOT = Path(__file__).resolve().parents[2]
# The names in Capacitor's template
STYLES = """<resources>
    <style name="AppTheme" parent="Theme.AppCompat.Light.DarkActionBar"></style>
    <style name="AppTheme.NoActionBar" parent="Theme.AppCompat.DayNight.NoActionBar"></style>
    <style name="AppTheme.NoActionBarLaunch" parent="Theme.SplashScreen"></style>
</resources>
"""


def test_no_part_of_the_app_follows_a_light_phone():
    once = dark(STYLES)
    parents = [style.get("parent", "") for style in ET.fromstring(once)]
    assert len(parents) == 5 and not re.search("DayNight|Light", " ".join(parents))
    assert dark(once) == once


def test_another_template_stops_the_build():
    with pytest.raises(SystemExit):
        dark("<resources/>")


def test_the_colours_are_those_of_the_page():
    css = (ROOT / "frontend/styles.css").read_text(encoding="utf-8")
    for token, colour in {"--bg-app": NIGHT, "--bg-card": SURFACE, "--accent": GOLD}.items():
        assert f"{token}: {colour};" in css
    assert json.loads((ROOT / "capacitor.config.json").read_text())["backgroundColor"] == NIGHT


@pytest.mark.parametrize("build", ["build-apk.sh", ".github/actions/android-project/action.yml"])
def test_every_build_does_it(build):
    assert "python3 scripts/android_theme.py" in (ROOT / build).read_text(encoding="utf-8")
