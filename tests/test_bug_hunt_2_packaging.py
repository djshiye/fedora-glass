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


# ---- the rpm's scriptlets ---------------------------------------------------------------

# What systemd-rpm-macros writes for these two (systemd's own macros.systemd): the helper
# takes the unit off for everyone, and stops it in every running session (disable --now).
SYSTEMD_USER_MACROS = {
    "%systemd_user_preun": 'if [ $1 -eq 0 ] && [ -x "@HELPER@" ]; then\n'
                           '    @HELPER@ remove-user-units {units} || :\nfi',
    "%systemd_user_post": 'if [ $1 -eq 1 ] && [ -x "@HELPER@" ]; then\n'
                          '    @HELPER@ install-user-units {units} || :\nfi',
}


def _spec_section(header: str) -> str:
    """One scriptlet of the spec, with the spec's own %define macros written out."""
    import re
    text = (ROOT / "packaging/fedora-glass.spec").read_text()
    for name, body in re.findall(r"^%define (\w+) \\\n(.*?)^%\{nil\}\n", text, re.M | re.S):
        text = text.replace("%{" + name + "}", "\n".join(re.sub(r" \\$", "", x) for x in body.splitlines()))
    head = re.search(rf"^{re.escape(header)}$", text, re.M)
    assert head, header
    rest = text[head.end():]
    nxt = re.search(r"^%(?:package|description|prep|build|install|check|pre|post|preun|postun|posttrans|"
                    r"trigger\w*|files|changelog)\b", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def _run_scriptlet(tmp_path, header: str, arg: str, fedora_glass_there: bool) -> list[str]:
    """Runs one scriptlet as rpm would (sh -e, $1 = arg) with stand-ins for every program it
    calls; returns what they were asked, in order."""
    import re
    log = tmp_path / "log"
    stand_ins = tmp_path / "libexec"
    stand_ins.mkdir()
    helper = tmp_path / "systemd-update-helper"
    for f in (helper, *(stand_ins / n for n in ("fedora-glass-undo-for-users", "liquid-glass-login-screen",
                                                "fedora-glass-login", "fedora-glass-bytecode"))):
        f.write_text(f'#!/bin/sh\necho "{f.name} $*" >> {log}\n')
        f.chmod(0o755)
    mark = tmp_path / "usr-lib-fedora-glass/main-package"
    if fedora_glass_there:
        mark.parent.mkdir()
        mark.write_text("x\n")
    body = _spec_section(header)
    for macro, text in SYSTEMD_USER_MACROS.items():
        body = re.sub(rf"^{macro} (.+)$", lambda m, t=text: t.format(units=m.group(1)), body, flags=re.M)
    body = (body.replace("@HELPER@", str(helper)).replace("%{_libexecdir}", str(stand_ins))
            .replace("%{_prefix}/lib/fedora-glass/main-package", str(mark))
            .replace("/var/lib/", str(tmp_path / "var-lib") + "/"))
    assert "%" not in body and "/usr/" not in body, body
    r = subprocess.run(["sh", "-e", "-c", body, "sh", arg], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return [x.strip() for x in log.read_text().splitlines()] if log.exists() else []


@pytest.mark.parametrize("fedora_glass_there, stops", [(True, False), (False, True)])
def test_the_old_name_package_stops_the_watcher_only_when_it_is_removed_alone(tmp_path, fedora_glass_there, stops):
    """The second `dnf upgrade` after Liquid Glass replaces the old-name package with
    fedora-glass. The old package's removal step took the watcher unit off for everyone and
    stopped it in every running session (systemd's remove-user-units: disable --now), and
    nothing started it again: until they logged out, nobody's desktop followed dark and
    light any more, and the look was not brought up to the new version. When fedora-glass
    takes over (its marker file is there), the watcher is left on and running."""
    calls = _run_scriptlet(tmp_path, "%preun -n liquid-glass", "0", fedora_glass_there)
    stopped = "systemd-update-helper remove-user-units liquid-glass-watch.service" in calls
    assert stopped == stops, calls
    # Removed alone, everything is undone as before, after the watcher is off.
    if stops:
        assert calls[0].startswith("systemd-update-helper remove-user-units")
        assert "fedora-glass-undo-for-users" in calls


def test_an_upgrade_of_the_old_name_package_stops_nothing(tmp_path):
    assert _run_scriptlet(tmp_path, "%preun -n liquid-glass", "1", False) == []


def test_removing_fedora_glass_still_stops_the_watcher_first(tmp_path):
    calls = _run_scriptlet(tmp_path, "%preun", "0", True)
    assert calls[0] == "systemd-update-helper remove-user-units liquid-glass-watch.service"
    assert "fedora-glass-undo-for-users" in calls
