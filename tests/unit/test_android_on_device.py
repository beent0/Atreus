from pathlib import Path

from scripts.android_on_device import add_chaquopy, add_python, copy_backend, packages
from scripts.android_wheels import pinned, wheel_name

PROJECT = "dependencies {\n        classpath 'com.android.tools.build:gradle:8.13.0'\n}\n"
REQUIREMENTS = (Path(__file__).resolve().parents[2] / "backend/requirements.txt").read_text()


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


def test_only_the_backends_code_is_copied(tmp_path):
    copy_backend(tmp_path)
    assert (tmp_path / "backend/on_device.py").exists() and (tmp_path / "backend/routes/tasks.py").exists()
    assert not [*tmp_path.rglob("*.db"), *tmp_path.rglob("__pycache__"), *tmp_path.rglob("migrate_couchdb.py")]


def test_comments_and_blank_lines_are_no_packages():
    assert packages("# a\n\nfastapi==1\nuvicorn[standard]==2\n") == ["fastapi==1"]


def test_a_wheel_is_named_as_pip_looks_for_it():
    assert wheel_name("2.0", "arm64-v8a") == "pydantic_core-2.0-cp313-cp313-android_24_arm64_v8a.whl"
