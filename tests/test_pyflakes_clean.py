"""The code has no unused imports or variables (pyflakes), except where a line says `noqa`
because the import is deliberate (a re-export, or a module imported to register a Qt type)."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests.ci_guard import required

ROOT = Path(__file__).resolve().parent.parent


def test_no_unused_imports_or_variables_in_the_code():
    probe = subprocess.run([sys.executable, "-m", "pyflakes", "--version"], capture_output=True, text=True)
    if probe.returncode != 0:
        if required("pyflakes"):
            pytest.fail("pyflakes is missing, but CI installs it")
        pytest.skip("needs pyflakes")
    r = subprocess.run([sys.executable, "-m", "pyflakes", "fedoraglass", "packaging", "qa"], cwd=ROOT,
                       capture_output=True, text=True, timeout=120)
    problems = []
    for line in (r.stdout + r.stderr).splitlines():
        m = re.match(r"(.+?):(\d+):\d+:? ", line)
        if m and "noqa" in (ROOT / m.group(1)).read_text().splitlines()[int(m.group(2)) - 1]:
            continue
        if line.strip():
            problems.append(line)
    assert not problems, "\n".join(problems)
