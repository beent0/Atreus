"""Lets another app share a link or text to the generated Android app (#271).

`npx cap add android` writes the project afresh, so this is run after it: it adds the intent
filter, and copies over the activity that hands the shared text to the page. Running twice
changes nothing.
"""
import shutil
from pathlib import Path

MANIFEST = Path("android/app/src/main/AndroidManifest.xml")
SOURCES = Path("android/app/src/main/java")
ACTIVITY = Path(__file__).resolve().parent / "MainActivity.java"
FILTER = """
            <intent-filter>
                <action android:name="android.intent.action.SEND" />
                <category android:name="android.intent.category.DEFAULT" />
                <data android:mimeType="text/plain" />
            </intent-filter>
"""


def add_share(manifest: str) -> str:
    if "android.intent.action.SEND" in manifest:
        return manifest
    if manifest.count("</activity>") != 1:
        raise SystemExit("Expected one activity in the manifest")
    return manifest.replace("</activity>", f"{FILTER}        </activity>")


def write_activity(sources: Path) -> None:
    target = sources / "com/bento/atreus/MainActivity.java"
    if not target.exists():
        raise SystemExit(f"No {target}: the app's id is not the one {ACTIVITY.name} is written for")
    shutil.copyfile(ACTIVITY, target)


if __name__ == "__main__":
    MANIFEST.write_text(add_share(MANIFEST.read_text()))
    write_activity(SOURCES)
