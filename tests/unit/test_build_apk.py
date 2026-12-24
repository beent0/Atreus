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
        for name in ("node", "npm", "npx", "java", "python3"):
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
    java = tmp_path / "jdk21" / "bin" / "java"
    java.parent.mkdir(parents=True)
    java.write_text("#!/bin/sh\necho 'openjdk version \"21.0.9\"' >&2\n")
    java.chmod(0o755)
    result, _ = build(java='openjdk version "27.0.1"', JAVA_HOME=str(java.parents[1]))
    assert result.returncode == 0


def test_it_installs_the_locked_packages_only(build):
    _, calls = build()
    assert [call.split(": ")[1] for call in calls if ": npm" in call] == ["npm ci"]
