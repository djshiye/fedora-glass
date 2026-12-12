"""Bug hunt 2, packaging: install, update and removal. Each test runs the real script (or the
real scriptlet text) with stand-ins for the system tools; nothing on the machine is touched."""

from __future__ import annotations

import os
import resource
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _undo_for_users(tmp_path, people, shell="sh", limit_mb=None):
    """Runs packaging/undo-for-users.sh for `people` ({name: (uid, files)}, files: {path under
    the home: text, or a Path for a link to it}), with stand-ins for getent, runuser and
    dbus-run-session. Returns (result, seconds, the people the app was run for)."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    lines = []
    for name, (uid, files) in people.items():
        home = tmp_path / "home" / name
        home.mkdir(parents=True)
        for rel, what in files.items():
            p = home / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(what, Path):
                p.symlink_to(what)
            else:
                p.write_text(what)
        lines.append(f"{name}:x:{uid}:{uid}::{home}:/bin/bash")
    log = tmp_path / "log"
    (bin_ / "getent").write_text("#!/bin/sh\ncat <<'X'\n" + "\n".join(lines) + "\nX\n")
    (bin_ / "runuser").write_text("#!/bin/sh\n"
                                  # reading their files (as them): run, don't log
                                  "case $4 in cat|sh|test) shift 3; exec \"$@\" ;; esac\n"
                                  f"echo \"$2\" >> {log}\n")
    (bin_ / "dbus-run-session").write_text("#!/bin/sh\nexit 0\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    script = (ROOT / "packaging/undo-for-users.sh").read_text()
    script = script.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"PATH={bin_}:/usr/bin:/bin") \
                   .replace("app=/usr/bin/fedora-glass", f"app={bin_}/getent")
    run = tmp_path / "undo.sh"
    run.write_text(script)

    def cap():
        if limit_mb:
            resource.setrlimit(resource.RLIMIT_AS, (limit_mb << 20, limit_mb << 20))

    start = time.monotonic()
    out = subprocess.run([shell, str(run)], capture_output=True, text=True, timeout=60,
                         env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")}, preexec_fn=cap)
    took = time.monotonic() - start
    return out, took, (log.read_text().split() if log.exists() else [])


BACKUP = ".local/state/liquid-glass/backup/manifest.json"


@pytest.mark.parametrize("shell", ["sh", "bash"])
def test_removal_reads_only_a_little_of_a_persons_environment_d(tmp_path, shell):
    """undo-for-users reads each person's ~/.config/environment.d/*.conf (as them) into the
    removal script, which runs as root. A file there that never ends (a link to /dev/urandom,
    a pipe) was read whole for ten seconds: gigabytes in root's shell, until it ran out of
    memory and died, and nobody's look was put back. Only a little is read now."""
    if shutil.which(shell) is None:
        pytest.skip(f"no {shell}")
    people = {
        "mallory": (1000, {".config/environment.d/10.conf": Path("/dev/urandom"), BACKUP: "{}"}),
        "dino": (1001, {BACKUP: "{}"}),
    }
    # The memory cap only keeps the old behaviour from taking this machine's memory: the
    # script needs a few megabytes.
    out, took, ran = _undo_for_users(tmp_path, people, shell=shell, limit_mb=512)
    assert out.returncode == 0, out.stderr[-500:]
    assert ran == ["mallory", "dino"], out.stderr[-500:]
    assert took < 8
