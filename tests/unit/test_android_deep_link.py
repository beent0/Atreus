import pytest

from scripts.android_deep_link import add_link

MANIFEST = "<application>\n        <activity android:name=\".MainActivity\">\n        </activity>\n</application>\n"


def test_the_link_is_added_once():
    once = add_link(MANIFEST)
    assert 'android:scheme="atreus"' in once and once.index("atreus") < once.index("</activity>")
    assert add_link(once) == once


def test_a_manifest_without_one_activity_stops_the_build():
    with pytest.raises(SystemExit):
        add_link("<application/>")
