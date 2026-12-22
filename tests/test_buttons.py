"""Buttons: the one table (render/buttons.py) in its three styles, and what draws from it."""

from __future__ import annotations

import random
import re
from dataclasses import replace

import pytest

from fedoraglass import looks, palette
from fedoraglass import settings as settings_mod
from fedoraglass.color import BLACK, WHITE, Color
from fedoraglass.gui import changes
from fedoraglass.render import apps, buttons, gtk3, gtk4, kvantum, shell
from fedoraglass.settings import BUTTON_STYLES, GNOME_ACCENTS, Settings
from tests.test_gui_backend import app, home, make_backend  # noqa: F401 - fixtures

_rng = random.Random(1721)
ACCENTS = [*GNOME_ACCENTS.values(), *(f"#{_rng.randrange(1 << 24):06x}" for _ in range(60))]
USABLE = ("rest", "hover", "press")


def _tokens(style: str = "soft", dark: bool = True, **kw) -> palette.Tokens:
    return palette.build(Settings(button_style=style, **kw), dark=dark)


def _heights(face: buttons.Face):
    return (face.top.mix(face.bottom, k) for k in (0.2, 0.5, 0.8))


# ---- contrast ----------------------------------------------------------------------
@pytest.mark.parametrize("style", BUTTON_STYLES)
@pytest.mark.parametrize("dark", [True, False])
def test_text_on_the_accent_reads_in_every_state(style, dark):
    bad = []
    for accent in ACCENTS:
        t = _tokens(style, dark, accent=accent)
        for window in (True, False):
            b = buttons.of(t, window=window)
            for state in USABLE:
                worst = min(t.accent_fg.contrast(c) for c in _heights(b.face("on_" + state)))
                # Black text (yellow, orange and other light accents) stands on the accent as
                # picked, which pressing makes darker: see the next test.
                if worst < 4.5 and not (t.accent_fg == BLACK and state == "press"):
                    bad.append((accent, state, window, round(worst, 2)))
    assert not bad


@pytest.mark.parametrize("style", BUTTON_STYLES)
def test_black_text_on_a_pressed_accent_stays_readable(style):
    for accent in ACCENTS:
        t = _tokens(style, accent=accent)
        if t.accent_fg == BLACK:
            press = buttons.of(t).on_press
            assert min(BLACK.contrast(c) for c in _heights(press)) >= 3.9, accent


@pytest.mark.parametrize("style", BUTTON_STYLES)
@pytest.mark.parametrize("dark", [True, False])
def test_text_on_glass_buttons_reads(style, dark):
    t = _tokens(style, dark)
    grounds = [(True, t.window.with_alpha(1))]
    grounds += [(False, kvantum.over(t.popover, wall)) for wall in (BLACK, WHITE)]
    for window, ground in grounds:
        b = buttons.of(t, window=window)
        for state in USABLE:
            for fill in _heights(b.face(state)):
                under = kvantum.over(fill, ground)
                # The one case below 4.5: a pointed-at button in a dark menu over a pure white
                # wallpaper, where the menu's glass is already mid grey (1.7.20 was there too).
                least = 4.2 if (state, dark, window, ground) == ("hover", True, False, grounds[2][1]) else 4.5
                assert kvantum.over(t.fg, under).contrast(under) >= least, (state, window, ground)


# What fedora-glass/design-review/shared-style.md lists; the login screen works out the same.
ACCENT_FILLS = {
    "#3584e4": "#1b6acb", "#2190a4": "#1b7686", "#3a944a": "#307a3d", "#c88800": "#c88800",
    "#ed5b00": "#ed5b00", "#e62d42": "#d6192f", "#d56199": "#d56199", "#9141ac": "#9141ac",
    "#6f8396": "#5d6f7f", "#a54dca": "#9e3fc6", "#182530": "#182530", "#bb1d6d": "#bb1d6d",
    "#132cde": "#132cde", "#d6237b": "#cb2175", "#2ed91e": "#2ed91e",
}


@pytest.mark.parametrize("picked,fill", ACCENT_FILLS.items())
def test_accent_fill(picked, fill):
    t = _tokens(accent=picked)
    assert t.accent.hex6 == fill and t.accent_picked.hex6 == picked


# ---- GNOME's menus and dialogs -----------------------------------------------------
_CLOSE = ".message .message-header .message-close-button"
_DIALOG = ".modal-dialog .modal-dialog-button-box .modal-dialog-button"
_MENU = ".quick-toggle-has-menu .quick-toggle-menu-button"
_PLAIN = ("", ":hover", ":focus", ":focus:hover", ":active", ":active:hover", ":active:focus")
# The states GNOME 51's own sheet gives these buttons a colour in.
GNOME_STATES = {
    ".button": (*_PLAIN, ":selected", ":selected:hover", ":selected:focus", ":insensitive",
                ":checked", ":checked:hover", ":checked:active"),
    ".icon-button": (*_PLAIN, ":selected", ":selected:hover", ":selected:focus", ":insensitive",
                     ":checked", ":checked:hover", ":checked:active"),
    ".notification-button": (*_PLAIN, ":insensitive", ":checked", ":checked:hover", ":checked:active"),
    _CLOSE: (*_PLAIN, ":insensitive", ":checked", ":checked:hover", ":checked:active"),
    _DIALOG: (*_PLAIN, ":insensitive", ":checked", ":checked:hover", ":checked:active"),
    _MENU: (*_PLAIN, ":checked", ":checked:focus", ":checked:focus:hover", ":checked:hover",
            ":checked:active", ":checked:active:hover", ":checked:active:focus"),
    # The screenshot panel (screenshot.js): what to take, and whether the pointer is in the picture.
    **{name: (*_PLAIN, ":insensitive", ":checked", ":checked:hover", ":checked:active")
       for name in (".screenshot-ui-type-button", ".screenshot-ui-show-pointer-button")},
    **{name: ("", ":focus", ":focus:hover", ":hover", ":insensitive", ":active", ":active:hover", ":active:focus")
       for name in (".quick-toggle:checked", ".button.default", ".icon-button.default",
                    ".calendar .calendar-day.calendar-today")},
}


def _parts(selector: str) -> tuple[frozenset, int]:
    found = re.findall(r"[.:][\w-]+", selector)
    return frozenset(found), len(found)


@pytest.mark.parametrize("style", BUTTON_STYLES)
def test_every_state_gnome_colours_has_a_rule_as_long(style):
    ours = []
    for names, body in re.findall(r"([^{}]+)\{([^{}]*)\}", shell.button_rules(_tokens(style))):
        if "background-gradient-start" in body:
            ours += [_parts(n) for n in names.split(",")]
    missing = []
    for name, states in GNOME_STATES.items():
        for state in states:
            selector = name + state
            wanted, length = _parts(selector)
            if not any(parts <= wanted and n >= length for parts, n in ours):
                missing.append(selector)
    assert not missing


# ---- the styles --------------------------------------------------------------------
def _lights(b: buttons.Buttons) -> list[float]:
    faces = [b.face(on + s).light.a for on in ("", "on_") for s in ("rest", "hover", "press", "off")]
    return [*faces, b.card_light.a]


@pytest.mark.parametrize("dark", [True, False])
@pytest.mark.parametrize("window", [True, False])
def test_only_flat_has_no_light(dark, window):
    flat = buttons.of(_tokens("flat", dark), window=window)
    assert not any(_lights(flat)) and flat.edge.a == flat.on_edge.a == flat.card_edge.a == 0
    for style in ("soft", "shiny"):
        b = buttons.of(_tokens(style, dark), window=window)
        assert b.rest.light.a > 0 and b.on_rest.light.a > 0, style


@pytest.mark.parametrize("dark", [True, False])
def test_flat_draws_no_light_anywhere(dark):
    t = _tokens("flat", dark)
    assert set(re.findall(r"box-shadow: ([^;]+);", shell.button_rules(t))) <= {
        "none", *(f"inset 0 0 0 2px {c.css} !important" for c in (buttons.of(t).ring, buttons.of(t).on_ring))}
    values = gtk4.button_values(t)
    for name in ("lg-btn-shadow", "lg-on-shadow", "lg-on-hover-shadow", "lg-tile-shadow"):
        assert values[name] == "none", name


def _shapes(css: str) -> list[str]:
    return re.findall(r"border-radius: [^;]*;|border(?:-width)?: [\d.]+px", css)


@pytest.mark.parametrize("dark", [True, False])
def test_the_styles_have_the_same_shapes(dark):
    def drawn(style):
        t = _tokens(style, dark)
        svg = kvantum.build_svg(t)
        pieces = re.findall(r'<g id="([^"]+)"[^>]*><rect width="([\d.]+)" height="([\d.]+)"', svg)
        return (_shapes(shell.button_rules(t)), _shapes(gtk4.render(t)), _shapes(gtk3.render(t)),
                _shapes(apps.qt_qss(t)), kvantum.build_config(t), pieces)

    soft = drawn("soft")
    assert all(soft[:4]) and soft[5]
    assert drawn("shiny") == soft and drawn("flat") == soft


# ---- the other toolkits ------------------------------------------------------------
# ---- High Contrast -----------------------------------------------------------------
@pytest.mark.parametrize("dark", [True, False])
def test_high_contrast_has_a_line_round_everything_that_can_be_pressed(dark):
    """As GNOME's own High Contrast has. Our light on the top edge had taken its place, and the other
    three sides of a button or a tile had 1.1 to 1.4 to 1."""
    t = palette.build(Settings(button_style="flat", reduce_transparency=True), dark=dark, high_contrast=True)
    over = kvantum.over
    for window, ground in ((True, t.window.with_alpha(1)), (False, shell.surfaces(t)["popover"].with_alpha(1))):
        b = buttons.of(t, window=window)
        assert not any(_lights(b))
        for name, line, fill in (("button", b.edge, b.rest.top), ("accent button", b.on_edge, b.on_rest.bottom),
                                 ("card", b.card_edge, t.card)):
            assert over(line, over(fill, ground)).contrast(ground) >= 3, (name, window)
        # The keyboard's ring is still another thing than that line: twice as thick, and stronger.
        assert over(b.ring, ground).contrast(ground) > over(b.edge, ground).contrast(ground)


@pytest.mark.parametrize("dark", [True, False])
def test_high_contrast_lines_that_gnome_draws_in_white_only(dark):
    """A menu's row under the pointer and the round picture on an open tile's card: GNOME's sheet
    outlines them itself, but in white, which a light menu does not show."""
    s = Settings(button_style="flat", reduce_transparency=True)
    t = palette.build(s, dark=dark, high_contrast=True)
    css = shell.render_css(t, high_contrast=True)
    for selector in (".popup-menu-item:hover", ".popup-menu-item:selected", ".popup-sub-menu .popup-menu-item:active",
                     ".quick-toggle-menu .header .icon"):
        assert f"box-shadow: inset 0 0 0 1px {t.outline.css};" in _rules(css, selector), selector
    assert f"border-color: {t.outline.css};" in _rules(css, ".quick-toggle:checked:insensitive")
    # The card of an open tile is solid: the menu behind it, dimmed by GNOME, had made it grey.
    assert "background-color: rgb(" in _rules(css, ".quick-toggle-menu")
    # The app's icon on a window of the overview: GNOME's tile there is black in the light style too.
    assert f"background-color: {t.floating.css};" in _rules(css, ".window-icon")
    plain = palette.build(s, dark=dark)
    assert plain.outline.a == 0 and shell.contrast_rules(plain) == ""


def _rules(css: str, selector: str) -> str:
    """The bodies of every rule that lists exactly this selector."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return "".join(body for names, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
                   if selector in [n.strip() for n in names.split(",")])


@pytest.mark.parametrize("style", BUTTON_STYLES)
@pytest.mark.parametrize("dark", [True, False])
def test_gtk3_draws_from_the_table(style, dark):
    t = _tokens(style, dark)
    css, values = gtk3.render(t), gtk4.button_values(t)
    for selector, name in (("button", "lg-btn"), ("button:hover", "lg-btn-hover"), ("button:checked", "lg-btn-press"),
                           ("button:disabled", "lg-btn-off"), ("button.suggested-action", "lg-on"),
                           ("button.destructive-action:hover", "lg-on-hover"), ("check:checked", "lg-on")):
        assert f"background-image: {values[name]};" in _rules(css, selector), selector
    assert "opacity: 0.5" not in _rules(css, "button:disabled")
    assert f"color: {buttons.of(t, window=True).on_off_fg.css};" in _rules(css, "button.suggested-action:disabled")
    # "none" can't stand in a list of shadows: GTK would drop the whole rule.
    assert not re.search(r"box-shadow: [^;]*(none, |, none)", css)
    assert "$" not in css


@pytest.mark.parametrize("dark", [True, False])
def test_the_field_you_type_in_has_its_ring_inside(dark):
    """A light around a field was cut off wherever the box around it clips (Files' search). The
    ring is the one of GNOME's menus and of the settings app: 2 px, inside the edge."""
    t = _tokens(dark=dark)
    ring, window = buttons.of(t, window=True).ring, t.window.with_alpha(1)
    assert kvantum.over(ring, window).contrast(window) >= 3
    for css, selector, colour in ((gtk4.render(t), "entry:focus-within", "var(--lg-ring)"),
                                  (gtk4.render(t), "entry.error", "var(--destructive-color)"),
                                  (gtk3.render(t), "entry:focus", ring.css)):
        assert re.findall(r"box-shadow: ([^;]*);", _rules(css, selector)) == [f"inset 0 0 0 2px {colour}"], selector


@pytest.mark.parametrize("style", BUTTON_STYLES)
def test_qt_toggled_and_accent_buttons(style):
    t = _tokens(style)
    b = buttons.of(t, window=True)
    p = kvantum.Palette(t)
    looks_ = kvantum._button_looks(p, flat=False)
    assert looks_["toggled"] == looks_["pressed"] and looks_["pressed"].top == b.press.top
    assert (looks_["normal"].rim is None) == (style == "flat")
    assert f"text.toggle.color={t.fg.hex6}" in kvantum.build_config(t).split("[PanelButtonCommand]")[1].split("[")[0]
    qss = apps.qt_qss(t)
    assert f"color: {t.accent_fg.hex6};" in _rules(qss, "QPushButton:default:hover")
    assert b.on_hover.top.hex6 in _rules(qss, "QPushButton:default:hover")


@pytest.mark.parametrize("dark", [True, False])
def test_editor_hover_is_never_too_pale_for_its_text(dark):
    for style in BUTTON_STYLES:
        for accent in ACCENTS:
            t = _tokens(style, dark, accent=accent)
            hover = Color.hex(apps.vscode_theme(t)["colors"]["button.hoverBackground"])
            assert t.accent_fg.contrast(hover) >= 4.5, (style, accent)


def test_discord_and_obsidian_buttons_follow_the_style():
    for make in (apps.discord_css, apps.obsidian_css):
        soft, flat = (make(_tokens(s), _tokens(s, False)) for s in ("soft", "flat"))
        for style, css in (("soft", soft), ("flat", flat)):
            assert f"--lg-on: {gtk4.button_values(_tokens(style))['lg-on']};" in css
            assert "var(--lg-on-shadow)" in css and "var(--lg-on-hover)" in css
        assert "--lg-btn-shadow: none;" in flat and "--lg-btn-shadow: none;" not in soft


# ---- the setting -------------------------------------------------------------------
def test_junk_falls_back_to_soft():
    for junk in ("glossy", "", None, 3, ["shiny"]):
        assert Settings(button_style=junk).normalized().button_style == "soft", junk


def test_the_style_survives_save_and_load(tmp_path):
    path = tmp_path / "settings.json"
    for style in BUTTON_STYLES:
        settings_mod.save(Settings(button_style=style), path)
        assert settings_mod.load(path).button_style == style


def test_the_style_is_in_the_changes_list():
    rows = changes.change_rows(Settings(button_style="flat"), Settings())
    assert [(r["page"], r["name"], r["before"], r["after"]) for r in rows] == [
        ("glass", "buttonStyleCard", "Softer glass", "Flat")]


def test_a_look_carries_the_style_and_an_old_one_means_soft():
    assert looks.pick(Settings(button_style="shiny"))["button_style"] == "shiny"
    current = Settings(button_style="flat")
    assert looks.apply_look(current, {"frost": 0.5}).button_style == "soft"
    assert looks.apply_look(current, {"button_style": "shiny"}).button_style == "shiny"
    old = looks.look_values({"frost": 0.5})
    assert not looks.holds(old, replace(current, frost=0.5)) and looks.holds(old, Settings(frost=0.5))


def test_the_app_resets_it_and_hands_the_styles_to_qml():
    from fedoraglass.gui.backend import _button_faces

    t = _tokens("flat")
    faces = _button_faces(t)
    assert set(faces) == set(BUTTON_STYLES)
    assert set(faces["soft"]) == {"rest", "hover", "press", "off", "on_rest", "on_hover", "on_press", "on_off", "edge",
                                  "on_edge", "on_off_fg", "ring", "on_ring", "card_edge", "card_light", "light_at"}
    shiny = buttons.of(replace(t, button_style="shiny"), window=False)
    assert faces["shiny"]["on_rest"]["top"] == "#ff" + shiny.on_rest.top.hex6[1:]
    assert faces["flat"]["rest"]["light"].startswith("#00") and faces["soft"]["light_at"] == [1, 1, 1]


def test_reset_puts_the_style_back(make_backend):     # noqa: F811 - the fixture
    b = make_backend()
    b.setProperty("buttonStyle", "shiny")
    assert "button_style" in b.property("changedFromDefault")
    assert b.property("menuFaces")["soft"] and b.property("menuFaces")["flat"]
    b.resetSettings(["button_style"])
    assert b.property("buttonStyle") == "soft"


def test_the_table_is_worked_out_only_for_who_shows_it(make_backend, monkeypatch):     # noqa: F811 - the fixture
    """A tick of the glass slider changes it, and only the preview and the card with the styles read it."""
    from fedoraglass.gui import backend as mod
    b = make_backend()
    asked = []
    real = mod._button_faces
    monkeypatch.setattr(mod, "_button_faces", lambda t: asked.append(t.dark) or real(t))
    b.setProperty("frost", 0.31)
    assert asked == []
    dark = b.property("previewDark")
    first = b.property("menuFaces")
    assert b.property("menuFaces") == first and asked == [dark]
    b.setProperty("previewDark", not dark)
    assert b.property("menuFaces") != first and asked == [dark, not dark]
