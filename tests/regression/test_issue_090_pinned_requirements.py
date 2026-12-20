"""Every Python dependency is pinned, so a release installs what was tested (#90)."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("name", ["backend/requirements.txt", "requirements-dev.txt"])
def test_every_requirement_is_pinned(name):
    lines = [line for line in (ROOT / name).read_text().splitlines()
             if line and not line.startswith(("#", "-r "))]
    assert lines and all("==" in line for line in lines)
