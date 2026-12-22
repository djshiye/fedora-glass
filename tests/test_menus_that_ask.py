"""Menus that ask GNOME for blur, and frosted dialogs: when the app writes them into gtk.css.

GTK 4 asks GNOME 51 for blur behind a menu whose style gives it `backdrop-filter: blur()`
(ext-background-effect, GTK 4.23.3 and newer). The rules live in data/gtk/asks.css, which gtk.css
imports only where both sides can do it; elsewhere the menus stay solid. Frosted dialogs
(data/gtk/frosted.css) are GTK's own blur and wait for GTK 4.26 (GTK issue 8502).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from fedoraglass import menuglass, palette
from fedoraglass.settings import Settings
from fedoraglass.render import gtk4
from fedoraglass.render.glass import FILES

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "fedoraglass/data/gtk"
EXT = ROOT / "fedoraglass/data/extension/liquid-glass@djshiye.github.io"


def _libs(tmp_path: Path, *names: str) -> tuple[str, ...]:
    for n in names:
        (tmp_path / n).write_bytes(b"")
    return (str(tmp_path),)


def test_versions_come_from_the_library_names(tmp_path: Path) -> None:
    roots = _libs(tmp_path, "libgtk-4.so.1.2400.1", "libgtk-4.so.1", "libmutter-51.so.0", "libmutter-cogl-51.so.0")
    assert menuglass.gtk_version(roots) == (4, 24, 1)
    # A test release: its interface age is 0, its micro version is in the binary age.
    dev = tmp_path / "dev"
    dev.mkdir()
    assert menuglass.gtk_version(_libs(dev, "libgtk-4.so.1.2501.0")) == (4, 25, 1)
    assert menuglass.mutter_version(roots) == 51


def test_the_newest_of_several_wins_and_none_is_none(tmp_path: Path) -> None:
    roots = _libs(tmp_path, "libgtk-4.so.1.2200.3", "libgtk-4.so.1.2600.0", "libmutter-50.so.0", "libmutter-51.so.0")
    assert menuglass.gtk_version(roots) == (4, 26, 0)
    assert menuglass.mutter_version(roots) == 51
    empty = tmp_path / "empty"
    empty.mkdir()
    assert menuglass.gtk_version((str(empty),)) is None
    assert menuglass.mutter_version((str(empty),)) is None


@pytest.mark.parametrize("gtk, mutter, asks, frosts", [
    ((4, 24, 1), 51, True, False),      # Fedora 45 today
    ((4, 23, 2), 51, False, False),     # a GTK that does not ask yet
    ((4, 24, 2), 50, False, False),     # GNOME 50 does not answer
    ((4, 26, 0), 51, True, True),       # GTK 4.26: frosted dialogs too
    (None, 51, False, False),
])
def test_what_is_switched_on(monkeypatch: pytest.MonkeyPatch, gtk, mutter, asks, frosts) -> None:
    monkeypatch.setattr(menuglass, "gtk_version", lambda *a: gtk)
    monkeypatch.setattr(menuglass, "mutter_version", lambda *a: mutter)
    menuglass.supported.cache_clear()
    menuglass.frosted_supported.cache_clear()
    try:
        assert menuglass.supported() is asks
        assert menuglass.frosted_supported() is frosts
    finally:
        menuglass.supported.cache_clear()
        menuglass.frosted_supported.cache_clear()


def test_the_import_lines_name_files_that_ship() -> None:
    for path in (menuglass.ASKS_CSS, menuglass.FROSTED_CSS):
        line = menuglass.import_line(path)
        assert re.fullmatch(r'@import url\("file:///[^"]+\.css"\);\n', line)
        assert path.is_file()
    assert menuglass.ASKS_CSS == DATA / "asks.css"
    assert menuglass.FROSTED_CSS == DATA / "frosted.css"


def _css(name: str) -> str:
    return re.sub(r"/\*.*?\*/", "", (DATA / name).read_text(encoding="utf-8"), flags=re.S)


def test_every_see_through_rule_blurs_and_high_contrast_is_solid() -> None:
    for name in ("asks.css", "frosted.css"):
        css = _css(name)
        main, _, contrast = css.partition("@media (prefers-contrast: more)")
        assert "backdrop-filter: blur(" in main
        # Every rule that makes something see-through also asks for blur, or a sharp page shows through.
        for rule in re.findall(r"\{([^{}]*)\}", main):
            if "var(--lg-" in rule and "background-color" in rule:
                assert "backdrop-filter: blur(" in rule, rule
        assert contrast.count("backdrop-filter: none") >= 2


@pytest.mark.parametrize("dark", [True, False])
def test_the_rules_use_colours_that_gtk_css_defines(dark: bool) -> None:
    names = set(re.findall(r"var\(--(lg-[a-z-]+)\)", _css("asks.css") + _css("frosted.css")))
    colours = gtk4.glass_colors(palette.build(Settings(), dark=dark))
    assert names <= set(colours), names - set(colours)
    # See-through, but not more than the strengths below.
    assert colours["lg-menu-asks"].a == pytest.approx(gtk4.MENU_ASKS)
    assert colours["lg-dialog-frost"].a == pytest.approx(gtk4.DIALOG_FROST)


def test_shortcut_hints_are_strong_enough_on_glass() -> None:
    css = _css("asks.css").partition("@media (prefers-contrast: more)")[0]
    strength = lambda sel: float(re.search(re.escape(sel) + r"[^}]*?--dim-opacity: (\d+)%", css).group(1))
    # Stronger than libadwaita's 55 % on glass, and stronger again on the row under the pointer,
    # whose lighter fill takes some of it back (4.1 to 1 in dark over a white page at 82 %).
    plain = strength("popover.background:not(.lg-solid) > contents {")
    hovered = strength("popover.background:not(.lg-solid) > contents modelbutton:selected")
    assert 55 < plain < hovered < 100
    assert "popover.background:not(.lg-solid) > contents modelbutton:hover," in css
    # Apps without libadwaita: GTK's own sheet has a fixed 55 % (3.9 to 1); they follow the same.
    assert re.search(r"> contents accelerator \{\s*color: color-mix\(in srgb, currentColor var\(--dim-opacity\), transparent\);", css)


def test_menu_and_dialog_strengths_keep_text_readable() -> None:
    # 62 % keeps menu text at 4.5:1 over a white page with GNOME's plain blur (see the analysis).
    assert gtk4.MENU_ASKS == 0.62
    assert 0.62 <= gtk4.TOOLTIP_ASKS < 1
    assert 0.7 <= gtk4.DIALOG_FROST < 1 and 0.7 <= gtk4.TOAST_FROST < 1


def test_render_puts_the_imports_first() -> None:
    t = palette.build(Settings(), dark=True)
    line = menuglass.import_line() + menuglass.import_line(menuglass.FROSTED_CSS)
    css = gtk4.render(t, None, t, line)
    assert css.index(line) < css.index(":root"), "GTK ignores an @import after another rule"
    assert "@import" not in gtk4.render(t, None, t), "nothing imported where they can't be had"


def test_the_new_extension_files_ship() -> None:
    for name in ("askedblur.js", "x11menus.js", "lookmenu.js"):
        assert name in FILES
        assert (EXT / name).is_file()


# ---- only where our lens comes behind them --------------------------------------------------
@pytest.fixture
def can_ask(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(menuglass, "supported", lambda: True)
    monkeypatch.setattr(menuglass, "frosted_supported", lambda: False)


def _gtk_css(env, **kw) -> str:
    from fedoraglass.engine import Engine
    from fedoraglass.settings import Settings
    from fedoraglass.targets import gtk as tg
    return tg.Gtk4().plan(Engine(env, []).context(Settings(**kw)))[0].content


def _shell(env, off: str = "@as []", all_off: str = "false") -> None:
    env.gs[("org.gnome.shell", None)] = {"disabled-extensions": off, "disable-user-extensions": all_off}


def test_menus_ask_for_blur_only_where_our_lens_comes_behind_them(fake_env, can_ask) -> None:
    # GNOME's plain blur alone leaves dark menus over a white page at 3 to 1 (round 1 of the next
    # release's design review): with the glass switched off in GNOME, or menu glass off in the
    # app, the menus stay solid.
    line = menuglass.import_line()
    _shell(fake_env)
    assert line in _gtk_css(fake_env)
    _shell(fake_env, off=f"['{menuglass.GLASS_UUID}']")
    assert menuglass.lens_switched_off(fake_env) and line not in _gtk_css(fake_env)
    _shell(fake_env, all_off="true")
    assert menuglass.lens_switched_off(fake_env) and line not in _gtk_css(fake_env)
    _shell(fake_env, off="['other@example.org']")
    assert not menuglass.lens_switched_off(fake_env) and line in _gtk_css(fake_env)
    assert line not in _gtk_css(fake_env, glass_menus=False)


class _SwitchEngine:
    def __init__(self, env) -> None:
        self.env, self.targets, self.onlys = env, (), []

    def look_on(self) -> bool:
        return True

    def apply(self, s, only=None, if_applied=False, applied_only=False):
        assert if_applied and applied_only, "only the parts the user applied"
        self.onlys.append(only)


def test_the_watcher_writes_the_gtk_file_again_when_the_glass_is_switched(monkeypatch, fake_env) -> None:
    from fedoraglass import __main__ as cli
    from fedoraglass.settings import Settings
    monkeypatch.setattr(cli, "_auto_settings", lambda: Settings())
    eng = _SwitchEngine(fake_env)
    w = cli.Watcher(eng)
    _shell(fake_env)
    w.glass_switched()                      # the first look, glass on: nothing to do
    assert eng.onlys == []
    _shell(fake_env, off=f"['{menuglass.GLASS_UUID}']")
    w.glass_switched()
    assert eng.onlys == [{"gtk4"}]
    w.glass_switched()                      # GNOME wrote its list again: no switch, no Apply
    assert eng.onlys == [{"gtk4"}]
    _shell(fake_env)
    w.glass_switched()
    assert eng.onlys == [{"gtk4"}, {"gtk4"}]


def test_at_login_see_through_menus_left_while_the_glass_was_off_go(monkeypatch, fake_env) -> None:
    from fedoraglass import __main__ as cli
    from fedoraglass.settings import Settings
    monkeypatch.setattr(cli, "_auto_settings", lambda: Settings())
    css = fake_env.config / "gtk-4.0" / "gtk.css"
    css.parent.mkdir(parents=True, exist_ok=True)
    _shell(fake_env, off=f"['{menuglass.GLASS_UUID}']")
    css.write_text("/* solid menus */\n", encoding="utf-8")
    eng = _SwitchEngine(fake_env)
    cli.Watcher(eng).glass_switched()
    assert eng.onlys == [], "already solid"
    css.write_text(menuglass.import_line() + "/* see-through menus */\n", encoding="utf-8")
    eng = _SwitchEngine(fake_env)
    cli.Watcher(eng).glass_switched()
    assert eng.onlys == [{"gtk4"}]
