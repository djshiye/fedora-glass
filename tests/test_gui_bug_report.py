"""About > Copy bug report: the same text as `fedora-glass report`, on the clipboard, with a toast."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtQuick")

from test_gui_backend import app  # noqa: F401,E402
from test_gui_ux_keys import _backend, _spin  # noqa: E402


def test_copy_bug_report_puts_the_report_on_the_clipboard_and_says_copied(qml, monkeypatch):
    from PySide6.QtGui import QGuiApplication

    from fedoraglass import report
    monkeypatch.setattr(report, "build", lambda env=None, path=None: "THE REPORT\n")
    b = _backend(qml)
    said = []
    b.noticed.connect(said.append)
    QGuiApplication.clipboard().setText("before")
    b.copyBugReport()
    for _ in range(100):
        _spin(50)
        if said:
            break
    assert QGuiApplication.clipboard().text() == "THE REPORT\n"
    assert said == ["Copied"]


def test_copy_bug_report_says_when_it_fails(qml, monkeypatch):
    from fedoraglass import report

    def boom(env=None, path=None):
        raise RuntimeError("no journal")
    monkeypatch.setattr(report, "build", boom)
    b = _backend(qml)
    failed = []
    b.failed.connect(failed.append)
    b.copyBugReport()
    for _ in range(100):
        _spin(50)
        if failed:
            break
    assert failed and "no journal" in failed[0]


def test_the_about_sheet_has_the_button():
    from fedoraglass.gui import app as gui_app
    qml = (Path(gui_app.QML_DIR) / "FedoraGlass/AboutSheet.qml").read_text()
    assert 'objectName: "aboutCopyReport"' in qml and "Backend.copyBugReport()" in qml
