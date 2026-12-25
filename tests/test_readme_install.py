"""The install blocks in the README: each one pins the signing key's fingerprint and installs
from the signed repository. The three blocks are run here with fake sudo, curl,
wget, dnf and apt and the real gpg, against the real key and against swapped keys."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text()
KEY = ROOT / "packaging" / "RPM-GPG-KEY-fedora-glass"
FPR = "D49A308168257FDBF9D5AE14BD1AC1C6F56A7252"
SITE = "https://djshiye.github.io/fedora-glass"


def _block(distro: str) -> str:
    m = re.search(rf"<summary><b>{distro}</b>[^\n]*</summary>\n\n```sh\n(.*?)```", README, re.S)
    assert m, distro
    return m.group(1)


def test_every_install_block_pins_the_key_and_uses_the_signed_repository():
    for distro in ("Fedora", "Ubuntu", "Arch Linux"):
        block = _block(distro)
        assert FPR in block, distro
        assert f"{SITE}/RPM-GPG-KEY-fedora-glass" in block, distro
        # Never an unsigned package straight from a GitHub release.
        assert "releases/latest/download" not in block and ".rpm" not in block and ".deb" not in block, distro
    fedora, ubuntu, arch = _block("Fedora"), _block("Ubuntu"), _block("Arch Linux")
    assert "sudo dnf install everglass\n" in fedora and f"baseurl={SITE}/rpms/" in fedora
    for line in ("gpgcheck=1", "repo_gpgcheck=1", "metadata_expire=1h",
                 "gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-fedora-glass", "includepkgs=everglass"):
        assert f"\\n{line}\\n" in fedora, line
    assert "sudo apt install everglass\n" in ubuntu and f"URIs: {SITE}/deb/" in ubuntu
    # The same key path the .deb's own sources file uses, so the two never disagree.
    sources = (ROOT / "packaging/deb/everglass.sources").read_text()
    assert "Signed-By: /usr/share/keyrings/fedora-glass.asc" in sources
    assert "Signed-By: /usr/share/keyrings/fedora-glass.asc\\n" in ubuntu
    # The setup files have their own names: the packages own everglass.repo / .sources.
    assert "/etc/yum.repos.d/everglass-setup.repo" in fedora and "/etc/yum.repos.d/everglass.repo" not in fedora
    assert "/etc/apt/sources.list.d/everglass-setup.sources" in ubuntu
    assert "--lsign-key D49A308168257FDBF9D5AE14BD1AC1C6F56A7252" in arch
    # The key goes to a private temporary file (not a fixed name in /tmp that someone else
    # could have made first), and is added to pacman only after its fingerprint is checked.
    assert arch.startswith('k=$(mktemp) && curl -fsSLo "$k" ') and "/tmp/" not in arch
    assert arch.index("Stopped: not the Everglass key.") < arch.index('pacman-key --add "$k"') < arch.index("--lsign-key")
    assert "SigLevel = Required DatabaseRequired" in arch
    assert "grep -q '^\\[everglass\\]' /etc/pacman.conf ||" in arch   # pasting it twice adds it once
    # The site serves what the blocks fetch (dnf-repo.yml builds the site).
    pages = (ROOT / ".github/workflows/dnf-repo.yml").read_text()
    assert "cp packaging/everglass.repo packaging/fedora-glass.repo packaging/liquid-glass.repo packaging/RPM-GPG-KEY-fedora-glass site/" in pages
    # One chain per block: every line but the last two ends in && (the last one cleans up).
    for distro in ("Fedora", "Ubuntu"):
        lines = _block(distro).strip().splitlines()
        assert all(l.endswith("&&") for l in lines[:-2]), distro
        assert lines[-1].startswith("sudo rm -f ") and "setup" in lines[-1]
    assert all(l.endswith("&&") for l in arch.strip().splitlines()[:-1])


def _gpg_key(home: Path, name: str) -> bytes:
    env = dict(os.environ, GNUPGHOME=str(home))
    home.mkdir(mode=0o700)
    subprocess.run(["gpg", "--batch", "--passphrase", "", "--quick-gen-key", name, "ed25519", "sign", "never"],
                   env=env, check=True, capture_output=True, timeout=60)
    try:
        return subprocess.run(["gpg", "--batch", "--armor", "--export", name], env=env, check=True,
                              capture_output=True, timeout=60).stdout
    finally:
        _stop_agent(home)


def _stop_agent(home: Path) -> None:
    """gpg starts a gpg-agent for its home folder and leaves it running: stop it, or every
    run of the tests leaves one behind."""
    if shutil.which("gpgconf"):
        subprocess.run(["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"], check=False,
                       capture_output=True, timeout=30)


@pytest.fixture
def box(tmp_path):
    if not shutil.which("gpg"):
        pytest.skip("needs gpg")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "log"
    fakes = {
        "sudo": 'exec "$@"',
        "curl": 'while [ $# -gt 1 ]; do case "$1" in -*o) out="$2"; shift ;; esac; shift; done; cp "$KEYSRC" "$out"',
        "wget": 'while [ $# -gt 1 ]; do case "$1" in -*O) out="$2"; shift ;; esac; shift; done; cp "$KEYSRC" "$out"',
        "tee": 'echo "tee $*" >> "$LOG"; cat >> "$LOG"',
    }
    for cmd in ("install", "rpm", "dnf", "apt", "rm", "pacman", "pacman-key"):
        fakes[cmd] = f'echo "{cmd} $*" >> "$LOG"'
    for name, body in fakes.items():
        (bin_ / name).write_text(f"#!/bin/bash\n{body}\n")
        (bin_ / name).chmod(0o755)
    # A fresh user: no GNUPGHOME, an empty home (gpg makes ~/.gnupg itself).
    env = {k: v for k, v in os.environ.items() if k != "GNUPGHOME"}
    env.update(PATH=f"{bin_}:{os.environ['PATH']}", LOG=str(log), HOME=str(tmp_path / "home"))
    (tmp_path / "home").mkdir()

    def run(distro, key: bytes):
        (tmp_path / "key.asc").write_bytes(key)
        log.write_text("")
        r = subprocess.run(["bash", "-c", _block(distro)], env=dict(env, KEYSRC=str(tmp_path / "key.asc")),
                           capture_output=True, text=True, timeout=60)
        return r, log.read_text()
    yield tmp_path, run
    # The blocks' own gpg runs start an agent in the fresh user's ~/.gnupg too.
    _stop_agent(tmp_path / "home" / ".gnupg")


@pytest.mark.parametrize("distro, installer", [("Fedora", "dnf install everglass"),
                                               ("Ubuntu", "apt install everglass"),
                                               ("Arch Linux", "pacman -Syu everglass")])
def test_install_block_runs_with_the_real_key(box, distro, installer):
    _, run = box
    r, log = run(distro, KEY.read_bytes())
    assert installer in log, r.stderr
    assert "Stopped" not in r.stdout
    if distro != "Arch Linux":
        assert "\nrm -f " in log      # the setup file is removed again
    else:
        assert "pacman-key --add " in log and f"pacman-key --lsign-key {FPR}" in log


@pytest.mark.parametrize("distro, installer", [("Fedora", "dnf install"), ("Ubuntu", "apt "), ("Arch Linux", "pacman")])
def test_install_block_stops_on_a_swapped_key(box, distro, installer):
    tmp, run = box
    other = _gpg_key(tmp / "other", "Someone Else <x@example.com>")
    for key in (other, KEY.read_bytes() + other, other + KEY.read_bytes(), b"not a key"):
        r, log = run(distro, key)
        assert "Stopped: not the Everglass key." in r.stdout
        assert installer not in log and "install -Dm644" not in log and "tee " not in log
        assert "rpm --import" not in log and "pacman-key" not in log
