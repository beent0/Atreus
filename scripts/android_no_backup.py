"""Keeps the generated Android app's data, its sign-in token included, out of backups.

Capacitor's template allows backup. Turning it off stops the cloud backup; since Android 12 the
move to a new phone needs the rules file as well. `npx cap add android` writes the project afresh,
so this is run after it. Running twice changes nothing.
"""
from pathlib import Path

MAIN = Path("android/app/src/main")
ALLOWED = 'android:allowBackup="true"'
REFUSED = 'android:allowBackup="false"\n        android:dataExtractionRules="@xml/data_extraction_rules"'
EXCLUDES = "".join(f'        <exclude domain="{domain}" path="." />\n'
                   for domain in ("root", "file", "database", "sharedpref", "external"))
RULES = f"""<?xml version="1.0" encoding="utf-8"?>
<data-extraction-rules>
    <cloud-backup>
{EXCLUDES}    </cloud-backup>
    <device-transfer>
{EXCLUDES}    </device-transfer>
</data-extraction-rules>
"""


def keep_out(manifest: str) -> str:
    if REFUSED in manifest:
        return manifest
    if manifest.count(ALLOWED) != 1:
        raise SystemExit("Expected the manifest to allow backup once")
    return manifest.replace(ALLOWED, REFUSED)


if __name__ == "__main__":
    path = MAIN / "AndroidManifest.xml"
    path.write_text(keep_out(path.read_text()))
    rules = MAIN / "res/xml/data_extraction_rules.xml"
    rules.parent.mkdir(parents=True, exist_ok=True)
    rules.write_text(RULES)
