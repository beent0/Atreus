from pathlib import Path

import pytest

from scripts.android_on_device import PERMISSIONS, add_chaquopy, add_python, add_service, copy_backend, packages
from scripts.android_wheels import pinned, wheel_name

PROJECT = "dependencies {\n        classpath 'com.android.tools.build:gradle:8.13.0'\n}\n"
ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = (ROOT / "backend/requirements.txt").read_text()


def test_the_python_plugin_is_added_once():
    once = add_chaquopy(PROJECT)
    assert once.count("com.chaquo.python:gradle") == 1 and "com.android.tools.build:gradle:8.13.0" in once
    assert add_chaquopy(once) == once


def test_the_app_has_the_servers_packages_at_its_versions_but_for_the_server_itself():
    build = add_python("apply plugin: 'com.android.application'\n", REQUIREMENTS)
    for name in ("fastapi", "pydantic", "requests"):
        assert f'install "{name}=={pinned(name)}"' in build
    assert "uvicorn" not in build and "watchfiles" not in build
    assert add_python(build, REQUIREMENTS) == build


def test_the_job_that_shares_while_the_app_is_closed_is_declared_once():
    manifest = """<manifest>
    <application>
        <activity />
    </application>
    <uses-permission android:name="android.permission.INTERNET" />
</manifest>"""
    once = add_service(manifest)
    assert once.count('android:name=".ShareJob"') == 1 and once.index("<activity") < once.index("<service") < once.index("</application>")
    assert all(once.count(f"android.permission.{name}") == 1 for name in PERMISSIONS)
    assert add_service(once) == once


def test_only_the_backends_code_is_copied(tmp_path):
    copy_backend(tmp_path)
    assert (tmp_path / "backend/on_device.py").exists() and (tmp_path / "backend/routes/tasks.py").exists()
    assert not [*tmp_path.rglob("*.db"), *tmp_path.rglob("__pycache__"), *tmp_path.rglob("migrate_couchdb.py")]


def test_comments_and_blank_lines_are_no_packages():
    assert packages("# a\n\nfastapi==1\nuvicorn[standard]==2\n") == ["fastapi==1"]


def test_a_wheel_is_named_as_pip_looks_for_it():
    assert wheel_name("2.0", "arm64-v8a") == "pydantic_core-2.0-cp313-cp313-android_24_arm64_v8a.whl"


ACTION = ".github/actions/android-project"


@pytest.mark.parametrize("build", ["build-apk.sh", f"{ACTION}/action.yml"])
def test_every_build_compiles_the_wheels_and_then_adds_the_server_code(build):
    text = (ROOT / build).read_text()
    assert text.index("scripts/android_share.py") < text.index("python3 scripts/android_wheels.py") \
        < text.index("python3 scripts/android_on_device.py")


def test_the_release_is_made_from_the_project_that_pull_requests_build():
    for workflow in ("release.yml", "android.yml"):
        assert f"uses: ./{ACTION}\n" in (ROOT / ".github/workflows" / workflow).read_text()
