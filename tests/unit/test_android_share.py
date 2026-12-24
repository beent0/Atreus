from scripts.android_deep_link import add_link
from scripts.android_share import add_share, write_activity

MANIFEST = "<application>\n        <activity android:name=\".MainActivity\">\n        </activity>\n</application>\n"


def test_the_share_filter_is_added_once_beside_the_sign_in_link():
    once = add_share(add_link(MANIFEST))
    assert "android.intent.action.SEND" in once and 'android:mimeType="text/plain"' in once
    assert once.index("SEND") < once.index("</activity>")
    assert add_share(once) == once


def test_the_activity_replaces_the_generated_one(tmp_path):
    folder = tmp_path / "com/bento/atreus"
    folder.mkdir(parents=True)
    (folder / "MainActivity.java").write_text("public class MainActivity extends BridgeActivity {}")
    write_activity(tmp_path)
    assert "atreus" in (folder / "MainActivity.java").read_text()
    assert "ACTION_SEND" in (folder / "MainActivity.java").read_text()
