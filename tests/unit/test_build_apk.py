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

    def run(fails="nothing"):
        for name in ("node", "npm", "npx", "java", "python3"):
            tool = tools / name
            tool.write_text(f'#!/bin/sh\necho "$PWD: {name} $*" >> "{tmp_path}/calls"\n'
                            f'case "{name} $*" in "{fails}"*) exit 1;; esac\n')
            tool.chmod(0o755)
        env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}
        env.pop("TERM", None)
        result = subprocess.run(["bash", str(project / "build-apk.sh")], cwd=elsewhere, env=env,
                                capture_output=True, text=True, timeout=30)
        return result, (tmp_path / "calls").read_text().splitlines()

    run.project = project
    return run


@pytest.mark.parametrize("step", ["npm install", "npx cap add", "npx capacitor-assets", "npx cap sync", "python3"])
def test_a_failed_step_is_not_a_success(build, step):
    result, _ = build(fails=step)
    assert result.returncode != 0
    assert "SUCCESS" not in result.stdout


def test_it_works_on_its_own_project_from_any_folder(build):
    result, calls = build()
    assert result.returncode == 0 and "SUCCESS" in result.stdout
    assert {call.split(": ")[0] for call in calls} == {str(build.project)}
