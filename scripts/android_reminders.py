"""Lets the generated Android app's reminders come on time, with an icon of its own (#358).

The notifications plugin only asks for SCHEDULE_EXACT_ALARM, which Android 14 and later leave
off until the user finds it in the settings. USE_EXACT_ALARM is granted at installation; Google
Play allows it to alarm and calendar apps, and Atreus is not published there. The status bar
draws an icon from its shape alone, so the launcher icon would be a white square.
`npx cap add android` writes the project afresh, so this is run after it. Running twice changes
nothing.
"""
from pathlib import Path

MAIN = Path("android/app/src/main")
PERMISSION = '<uses-permission android:name="android.permission.USE_EXACT_ALARM" />'
# The task checkbox's diamond. `capacitor.config.json` names it as `smallIcon`.
ICON = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#FFFFFFFF"
        android:fillType="evenOdd"
        android:pathData="M12,2L22,12L12,22L2,12Z M12,7L7,12L12,17L17,12Z" />
</vector>
"""


def allow_exact(manifest: str) -> str:
    if PERMISSION in manifest:
        return manifest
    if manifest.count("<application") != 1:
        raise SystemExit("Expected one application in the manifest")
    return manifest.replace("<application", f"{PERMISSION}\n    <application")


def write_icon(res: Path) -> None:
    icon = res / "drawable/ic_stat_atreus.xml"
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_text(ICON)


if __name__ == "__main__":
    path = MAIN / "AndroidManifest.xml"
    path.write_text(allow_exact(path.read_text()))
    write_icon(MAIN / "res")
