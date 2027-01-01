"""build-apk.sh with stand-ins for node, npm and npx, so nothing is installed."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def build(tmp_path):
    """Runs a copy of the script from another folder. `fails` is the command that fails."""
    project, tools, elsewhere = (tmp_path / name for name in ("project", "tools", "elsewhere"))
    for folder in (project, tools, elsewhere):
        folder.mkdir()
    for name in ("build-apk.sh", "package.json", "capacitor.config.json"):
        shutil.copy(ROOT / name, project)

    def run(fails="nothing", java='openjdk version "21.0.9" 2025-10-21', **extra):
        for name in ("node", "npm", "npx", "java", "javac", "python3", "python3.13", "rustup"):
            tool = tools / name
            tool.write_text(f'#!/bin/sh\necho "$PWD: {name} $*" >> "{tmp_path}/calls"\n'
                            f'case "{name} $*" in "{fails}"*) exit 1;; esac\n')
            tool.chmod(0o755)
        (tools / "java").write_text(f"#!/bin/sh\necho '{java}' >&2\n")
        env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}
        env.pop("TERM", None)
        env.pop("JAVA_HOME", None)
        env.update(extra)
        result = subprocess.run(["bash", str(project / "build-apk.sh")], cwd=elsewhere, env=env,
                                capture_output=True, text=True, timeout=30)
        return result, (tmp_path / "calls").read_text().splitlines()

    run.project = project
    return run


@pytest.mark.parametrize("step", ["npm ci", "npx cap add", "npx capacitor-assets", "npx cap sync", "python3"])
def test_a_failed_step_is_not_a_success(build, step):
    result, _ = build(fails=step)
    assert result.returncode != 0
    assert "SUCCESS" not in result.stdout


def test_it_works_on_its_own_project_from_any_folder(build):
    result, calls = build()
    assert result.returncode == 0 and "SUCCESS" in result.stdout
    assert {call.split(": ")[0] for call in calls} == {str(build.project)}


@pytest.mark.parametrize("java", ['openjdk version "27.0.1.1" 2026-11-17', 'openjdk version "17.0.9" 2023-10-17', ""])
def test_another_java_is_refused_before_anything_is_installed(build, java):
    result, calls = build(java=java)
    assert result.returncode != 0 and "SUCCESS" not in result.stdout
    assert "JDK 21" in result.stdout
    assert not [call for call in calls if ": npm" in call or ": npx" in call]


def test_java_home_is_the_java_that_counts_as_for_gradle(build, tmp_path):
    result, _ = build(java='openjdk version "27.0.1"', JAVA_HOME=java_home(tmp_path, "java", "javac"))
    assert result.returncode == 0


def java_home(tmp_path, *tools):
    home = tmp_path / "home"
    (home / "bin").mkdir(parents=True)
    for name in tools:
        tool = home / "bin" / name
        tool.write_text("#!/bin/sh\necho 'openjdk version \"21.0.9\"' >&2\n")
        tool.chmod(0o755)
    return str(home)


def test_a_java_without_a_compiler_is_not_a_jdk(build, tmp_path):
    result, calls = build(JAVA_HOME=java_home(tmp_path, "java"))
    assert result.returncode != 0
    assert "JDK 21 is installed" not in result.stdout and "javac" in result.stdout
    assert not [call for call in calls if ": npm" in call or ": npx" in call]


def test_a_wrong_java_home_names_the_java_it_looked_at(build, tmp_path):
    home = java_home(tmp_path)
    result, _ = build(JAVA_HOME=home)
    assert result.returncode != 0
    assert f"{home}/bin/java" in result.stdout


def test_it_installs_the_locked_packages_only(build):
    _, calls = build()
    assert [call.split(": ")[1] for call in calls if ": npm" in call] == ["npm ci"]
