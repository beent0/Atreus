import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from scripts.android_reminders import allow_exact, write_icon

ROOT = Path(__file__).resolve().parents[2]
ANDROID = "{http://schemas.android.com/apk/res/android}"
# As Capacitor's template writes it
MANIFEST = """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application android:label="@string/app_name">
    </application>
</manifest>
"""


def test_exact_alarms_are_allowed_once():
    once = allow_exact(MANIFEST)
    asked = [e.get(f"{ANDROID}name") for e in ET.fromstring(once).findall("uses-permission")]
    assert asked == ["android.permission.USE_EXACT_ALARM"]
    assert allow_exact(once) == once


def test_a_manifest_without_an_application_stops_the_build():
    with pytest.raises(SystemExit):
        allow_exact("<manifest/>")


def test_the_status_bar_icon_is_the_one_the_plugin_is_told_of(tmp_path):
    write_icon(tmp_path)
    [written] = tmp_path.glob("drawable/*.xml")
    assert ET.fromstring(written.read_text()).tag == "vector"
    config = json.loads((ROOT / "capacitor.config.json").read_text())
    assert config["plugins"]["LocalNotifications"]["smallIcon"] == written.stem


@pytest.mark.parametrize("build", ["build-apk.sh", ".github/actions/android-project/action.yml"])
def test_every_build_does_it(build):
    assert "python3 scripts/android_reminders.py" in (ROOT / build).read_text()
