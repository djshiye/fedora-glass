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
