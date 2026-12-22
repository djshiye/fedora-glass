"""Dialogs dim the window behind them, and the small lists in Files get no dark view fill."""

from __future__ import annotations

import re
from pathlib import Path

from fedoraglass import palette
from fedoraglass.render import gtk4
from fedoraglass.settings import Settings

CSS = (Path(__file__).resolve().parents[1] / "fedoraglass/data/gtk/gtk4.css.tpl").read_text()


def _rules() -> list[tuple[list[str], str]]:
    text = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    return [([s.strip() for s in sel.split(",")], body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text)]


def _body_of(selector: str) -> str:
    return " ".join(body for sels, body in _rules() if selector in sels)


def test_every_dialog_dimming_is_dark():
    for sel in ("floating-sheet > dimming", "bottom-sheet > dimming", "dialog-host > dialog > dimming"):
        assert "background-color: rgba(0, 0, 0, 0.34)" in _body_of(sel), sel
    for sel in ("overlay-split-view > dimming", "navigation-view > dimming"):       # a page under the next one
        assert "background-color: rgba(0, 0, 0, 0.25)" in _body_of(sel), sel


def test_small_print_is_as_strong_as_the_look_says_and_stronger_under_high_contrast():
    """libadwaita mixes colours with --dim-opacity, so a plain number counted for nothing there."""
    dark, light = (palette.build(Settings(), dark=d) for d in (True, False))
    for css in (gtk4.render(dark, light), gtk4.render(dark)):
        said = re.findall(r"--dim-opacity: ([^;]+);", css)
        assert said[-1] == "90%" and set(said[:-1]) <= {"64%", "70%"} and len(said) == css.count("--lg-rim:") + 1
        assert css.index("prefers-contrast: more") > css.rindex("--lg-rim:")        # after both, so it wins
        assert "opacity: var(--dim-opacity)" in css.split("prefers-contrast: more")[1]


def test_lists_inside_files_rows_and_the_copy_popup_have_no_view_fill():
    for sel in (".nautilus-window row.combo listview.inline", ".nautilus-window row.combo listview.inline.view",
                ".nautilus-window .nautilus-progress-indicator listview",
                "window.nautilus .nautilus-progress-indicator listview"):
        assert "background: none" in _body_of(sel), sel
    for sel in (".nautilus-window .nautilus-progress-indicator row:hover:not(:selected)",
                "window.nautilus .nautilus-progress-indicator row:hover:not(:selected)"):
        assert "background: none" in _body_of(sel), sel         # the button around it answers to the pointer
    # After the view fill and its nested-view exceptions, so they win.
    assert CSS.index("listview.inline") > CSS.index("window.nautilus statuspage.view")
