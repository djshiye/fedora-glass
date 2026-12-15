"""Bug hunt 3, packaging: leftovers after a removal, and what uninstall.sh says."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.test_bytecode import OTHER, PY, _retag, _run, _snapshot, built, tree  # noqa: F401 - fixtures

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not os.access(PY, os.X_OK), reason="no /usr/bin/python3 here")
def test_a_code_folder_an_update_dropped_goes_with_the_removal(tree):  # noqa: F811
    """A version without a code folder the one before had: rpm and dpkg take the files they
    own out of it, but not the byte code `fit` made there for this PC's Python, so the folder
    stays. `fit` after the update takes that byte code away, and the folder stays empty. The
    removal must not leave it (and so /usr/share/fedora-glass) behind."""
    code, script = tree
    _retag(code, OTHER)
    shipped = _snapshot(code)
    gone = code / "fedoraglass/oldpart"
    (gone / "__pycache__").mkdir(parents=True)
    (gone / "__pycache__/thing.cpython-388.pyc").write_bytes(b"made by fit for an older version")
    _run(script, "fit", str(code))          # %posttrans of the update
    _run(script, "drop", str(code))         # %preun of the removal
    assert not gone.exists()
    assert _snapshot(code) == shipped, "nothing the package ships goes"


def _uninstall(tmp_path: Path, package: str | None):
    """./uninstall.sh in an empty home; `package`: the package manager that says the
    fedora-glass package is installed (rpm, dpkg-query or pacman), or None."""
    import shutil
    bash = shutil.which("bash")
    if bash is None or not Path("/usr/bin/python3").exists():
        pytest.skip("the copy's own command runs /usr/bin/python3")
    home = tmp_path / "home"
    home.mkdir()
    fake_bin = tmp_path / "fakebin"
    fake_bin.mkdir()
    (fake_bin / "systemctl").write_text("#!/bin/sh\nexit 0\n")
    for tool in ("rpm", "dpkg-query", "pacman"):
        said = "install ok installed" if tool == "dpkg-query" else ""
        (fake_bin / tool).write_text(f"#!/bin/sh\nprintf '{said}'\nexit {0 if tool == package else 1}\n")
    for p in fake_bin.iterdir():
        p.chmod(0o755)
    return subprocess.run([bash, str(ROOT / "uninstall.sh")], env={"HOME": str(home), "PATH": f"{fake_bin}:/usr/bin:/bin"},
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)


@pytest.mark.parametrize("package, remove", [("rpm", "sudo dnf remove fedora-glass"),
                                             ("dpkg-query", "sudo apt remove fedora-glass"),
                                             ("pacman", "sudo pacman -R fedora-glass")])
def test_uninstall_sh_says_the_package_is_still_there(tmp_path, package, remove):
    """./uninstall.sh takes away a copy installed from the source (next to the package with
    --alongside-package, say). The package stays, with its app and watcher: "Fedora Glass is
    removed" alone was untrue then."""
    r = _uninstall(tmp_path, package)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "package is still installed" in r.stdout and remove in r.stdout


def test_uninstall_sh_without_the_package_says_it_is_removed(tmp_path):
    r = _uninstall(tmp_path, None)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Fedora Glass is removed." in r.stdout and "still installed" not in r.stdout


@pytest.mark.skipif(not os.access(PY, os.X_OK), reason="no /usr/bin/python3 here")
def test_drop_leaves_an_empty_folder_the_package_ships(tree):  # noqa: F811
    """Review of bug hunt 3: drop removed every empty folder, and on Arch it runs after every
    install and update, so an empty folder the package shipped would have gone too."""
    code, script = tree
    _retag(code, OTHER)
    shipped = code / "fedoraglass/data/empty"
    shipped.mkdir(parents=True)
    _run(script, "drop", str(code))
    assert shipped.is_dir()


def test_uninstall_sh_names_the_old_liquid_glass_package(tmp_path):
    """Review of bug hunt 3: with only the old liquid-glass rpm installed it said to run
    `sudo dnf remove fedora-glass`, which removes nothing."""
    import shutil
    if shutil.which("bash") is None or not Path("/usr/bin/python3").exists():
        pytest.skip("the copy's own command runs /usr/bin/python3")
    home = tmp_path / "home"
    home.mkdir()
    fake_bin = tmp_path / "fakebin"
    fake_bin.mkdir()
    (fake_bin / "systemctl").write_text("#!/bin/sh\nexit 0\n")
    (fake_bin / "rpm").write_text('#!/bin/sh\n[ "$2" = liquid-glass ]\n')
    for tool in ("dpkg-query", "pacman"):
        (fake_bin / tool).write_text("#!/bin/sh\nexit 1\n")
    for p in fake_bin.iterdir():
        p.chmod(0o755)
    out = subprocess.run([shutil.which("bash"), str(ROOT / "uninstall.sh")],
                         env={"HOME": str(home), "PATH": f"{fake_bin}:/usr/bin:/bin"},
                         capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    assert "sudo dnf remove liquid-glass" in out.stdout, out.stdout + out.stderr


def test_the_rpm_makes_byte_code_when_a_new_python_comes_in():
    """Bug hunt 3: after a Fedora upgrade (a new Python) there was no fitting byte code until
    the next Fedora Glass release: the app and the watcher compiled in memory at every start."""
    spec = (ROOT / "packaging/fedora-glass.spec").read_text()
    head, _, body = spec.partition("%transfiletriggerin -- %{_bindir}/python3\n")
    assert body, "no file trigger on the system's Python"
    assert "fedora-glass-bytecode fit" in body.split("\n\n", 1)[0]
