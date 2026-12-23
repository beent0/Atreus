"""Lets the generated Android app be opened by atreus://signed-in, where Google sign-in ends (#138).

`npx cap add android` writes the project afresh, so this is run after it. Running twice changes nothing.
"""
import sys
from pathlib import Path

MANIFEST = Path("android/app/src/main/AndroidManifest.xml")
FILTER = """
            <intent-filter>
                <action android:name="android.intent.action.VIEW" />
                <category android:name="android.intent.category.DEFAULT" />
                <category android:name="android.intent.category.BROWSABLE" />
                <data android:scheme="atreus" android:host="signed-in" />
            </intent-filter>
"""


def add_link(manifest: str) -> str:
    if 'android:scheme="atreus"' in manifest:
        return manifest
    if manifest.count("</activity>") != 1:
        raise SystemExit("Expected one activity in the manifest")
    return manifest.replace("</activity>", f"{FILTER}        </activity>")


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else MANIFEST
    path.write_text(add_link(path.read_text()))
