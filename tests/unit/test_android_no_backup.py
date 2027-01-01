import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from scripts.android_no_backup import RULES, keep_out

ROOT = Path(__file__).resolve().parents[2]
ANDROID = "{http://schemas.android.com/apk/res/android}"
# As Capacitor's template writes it
MANIFEST = """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application
        android:allowBackup="true"
        android:label="@string/app_name">
    </application>
</manifest>
"""


def test_backup_is_off_and_the_rules_are_named_once():
    once = keep_out(MANIFEST)
    application = ET.fromstring(once).find("application")
    assert application.get(f"{ANDROID}allowBackup") == "false"
    assert application.get(f"{ANDROID}dataExtractionRules") == "@xml/data_extraction_rules"
    assert keep_out(once) == once


def test_nothing_goes_to_the_cloud_or_to_another_phone():
    rules = ET.fromstring(RULES)
    for way in ("cloud-backup", "device-transfer"):
        left_out = {e.get("domain") for e in rules.find(way).findall("exclude")}
        # The web view keeps the token under the root of the app's folder
        assert left_out == {"root", "file", "database", "sharedpref", "external"}


def test_a_manifest_without_the_setting_stops_the_build():
    with pytest.raises(SystemExit):
        keep_out("<manifest><application/></manifest>")


@pytest.mark.parametrize("build", ["build-apk.sh", ".github/actions/android-project/action.yml"])
def test_every_build_does_it(build):
    assert "python3 scripts/android_no_backup.py" in (ROOT / build).read_text()
