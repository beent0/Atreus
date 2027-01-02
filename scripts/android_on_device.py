"""Puts the server's own code into the generated Android app, so that it can keep the tasks on
the phone with no server.

Chaquopy runs Python inside the app. ShareJob shares the tasks with a server after it is closed. The packages are those of backend/requirements.txt, at the
same versions, but for the two that only a server needs. pydantic-core comes from
build/android-wheels (scripts/android_wheels.py). `npx cap add android` writes the project
afresh, so this is run after it, and after android_share.py. Running twice changes nothing.
"""
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHAQUOPY = "17.2.0"
SERVER_ONLY = {"uvicorn", "watchfiles"}
NOT_IN_THE_APP = ("__pycache__", "*.db", "*.db-*", "migrate_couchdb.py")
AGP = "classpath 'com.android.tools.build:gradle:"
PLUGIN = "apply plugin: 'com.chaquo.python'"
SOURCES = ("OnDevicePlugin.java", "ShareJob.java")
SERVICE = """        <service android:name=".ShareJob" android:exported="false"
            android:permission="android.permission.BIND_JOB_SERVICE" />
"""
# To know whether there is a network, and to go on after the phone was switched off
PERMISSIONS = ("ACCESS_NETWORK_STATE", "RECEIVE_BOOT_COMPLETED")


def add_chaquopy(build: str) -> str:
    """To the project's build.gradle, beside Android's own Gradle plugin."""
    if "com.chaquo.python:gradle" in build:
        return build
    if build.count(AGP) != 1:
        raise SystemExit("Expected the Android Gradle plugin once in android/build.gradle")
    return build.replace(AGP, f"classpath 'com.chaquo.python:gradle:{CHAQUOPY}'\n        {AGP}")


def packages(requirements: str) -> list:
    names = [line.strip() for line in requirements.splitlines() if line.strip() and not line.startswith("#")]
    return [name for name in names if re.match(r"[\w.-]+", name)[0] not in SERVER_ONLY]


def add_python(build: str, requirements: str) -> str:
    """To the app's build.gradle."""
    if PLUGIN in build:
        return build
    installs = "\n".join(f'            install "{name}"' for name in packages(requirements))
    return f"""{build}
// The server's code inside the app (scripts/android_on_device.py)
{PLUGIN}

android {{
    defaultConfig {{
        ndk {{
            abiFilters "arm64-v8a", "x86_64"
        }}
    }}
}}

chaquopy {{
    defaultConfig {{
        version = "3.13"
        pip {{
            options "--find-links", file("../../build/android-wheels").path
{installs}
        }}
    }}
}}
"""


def add_service(manifest: str) -> str:
    """Lets the app share with the server after it is closed (scripts/ShareJob.java)."""
    if ".ShareJob" in manifest:
        return manifest
    if manifest.count("<application") != 1 or manifest.count("    </application>") != 1:
        raise SystemExit("Expected one application in the manifest")
    for name in PERMISSIONS:
        if f"android.permission.{name}\"" not in manifest:
            manifest = manifest.replace("<application", f'<uses-permission android:name="android.permission.{name}" />\n    <application')
    return manifest.replace("    </application>", f"{SERVICE}    </application>")


def copy_backend(python: Path) -> None:
    target = python / "backend"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(ROOT / "backend", target, ignore=shutil.ignore_patterns(*NOT_IN_THE_APP))


if __name__ == "__main__":
    project, app = Path("android/build.gradle"), Path("android/app/build.gradle")
    project.write_text(add_chaquopy(project.read_text()))
    app.write_text(add_python(app.read_text(), (ROOT / "backend/requirements.txt").read_text()))
    copy_backend(Path("android/app/src/main/python"))
    manifest = Path("android/app/src/main/AndroidManifest.xml")
    manifest.write_text(add_service(manifest.read_text()))
    for source in SOURCES:
        shutil.copyfile(ROOT / "scripts" / source, f"android/app/src/main/java/com/bento/atreus/{source}")
