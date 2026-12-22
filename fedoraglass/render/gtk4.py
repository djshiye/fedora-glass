"""GTK 4 / libadwaita stylesheet.

libadwaita 1.9 colours everything from `--*-bg-color` custom properties (and
the matching `@define-color` names for older apps), so overriding those
recolours every app. The glass rules below only use `--lg-*` properties, which
means the rule block is written once and the two schemes differ only in a
small `:root` block wrapped in `@media (prefers-color-scheme: ...)`.
"""

from __future__ import annotations

from pathlib import Path
from string import Template

from ..color import BLACK, Color
from ..palette import CHECK_LINE, CHECK_LINE_HOVER, Tokens, floating
from ..radius import scale, check
from . import buttons

_TEMPLATE = Path(__file__).resolve().parent.parent / "data/gtk/gtk4.css.tpl"

HEADER = "/* Fedora Glass for GTK 4 and libadwaita. Generated, edits are overwritten. */\n"
# How solid menus and tooltips are where they ask GNOME for blur behind them (see menuglass.py).
MENU_ASKS = 0.62
TOOLTIP_ASKS = 0.68
# How solid frosted dialogs and toasts are (data/gtk/frosted.css, GTK 4.26 and newer).
DIALOG_FROST = 0.72
TOAST_FROST = 0.74


def popover_color(t: Tokens) -> Color:
    """Menus, dropdown lists and popovers sit over text and controls with no blur between,
    so they are the palette's floating surface: solid (see palette.floating)."""
    return t.floating


def text_popover_color(t: Tokens) -> Color:
    """The same fill, as a layer of its own for apps whose style sheet takes the menus'
    fill colour away (the terminal's, see the template)."""
    return t.floating


def dialog_color(t: Tokens) -> Color:
    return floating(t.dialog)


def bar_color(t: Tokens) -> Color:
    """Search and action bars sit on the window, so they only add a little to its alpha."""
    return t.window_chrome.with_alpha(max(0.0, t.window_chrome.a - t.window.a * 0.6))


def view_color(t: Tokens) -> Color:
    """Content views (the Files grid, text areas) sit on the window's own background, so
    they are painted only as solid as the rest needs: the two together come to the view
    token's alpha, and a little of the frosted glass below shows through."""
    a = 1.0 - (1.0 - t.view.a) / max(1.0 - t.window.a, 1e-3)
    return t.view.with_alpha(round(min(1.0, max(0.0, a)), 3))


def adwaita_colors(t: Tokens) -> dict[str, Color]:
    """Every colour libadwaita 1.9 (and adw-gtk3) derives its look from, by token name."""
    clear = Color(0, 0, 0, 0)
    ink, white = Color(0.07, 0.07, 0.09), Color(1, 1, 1)
    on_status = ink if t.dark else white
    sidebar = t.window_chrome
    secondary = t.window_chrome.with_alpha(t.window_chrome.a * 0.7)
    return {
        "window-bg-color": t.window, "window-fg-color": t.fg,
        "view-bg-color": view_color(t), "view-fg-color": t.fg,
        # Header bars are part of the window glass, so they add no surface of their own.
        "headerbar-bg-color": clear, "headerbar-fg-color": t.fg,
        "headerbar-backdrop-color": clear, "headerbar-border-color": t.fg,
        "headerbar-shade-color": t.divider, "headerbar-darker-shade-color": t.divider,
        "sidebar-bg-color": sidebar, "sidebar-fg-color": t.fg,
        "sidebar-backdrop-color": sidebar,
        "sidebar-shade-color": t.divider, "sidebar-border-color": t.divider,
        "secondary-sidebar-bg-color": secondary, "secondary-sidebar-fg-color": t.fg,
        "secondary-sidebar-backdrop-color": secondary,
        "secondary-sidebar-shade-color": t.divider, "secondary-sidebar-border-color": t.divider,
        "card-bg-color": t.card, "card-fg-color": t.fg, "card-shade-color": t.divider,
        "dialog-bg-color": dialog_color(t), "dialog-fg-color": t.fg,
        "popover-bg-color": popover_color(t), "popover-fg-color": t.fg,
        "popover-shade-color": t.divider,
        "thumbnail-bg-color": t.view, "thumbnail-fg-color": t.fg,
        "shade-color": t.divider, "scrollbar-outline-color": t.edge,
        "accent-bg-color": t.accent, "accent-fg-color": t.accent_fg, "accent-color": t.accent_text,
        "destructive-bg-color": buttons.RED, "destructive-fg-color": white,
        "destructive-color": t.destructive,
        "success-bg-color": t.success, "success-fg-color": on_status, "success-color": t.success,
        "warning-bg-color": t.warning, "warning-fg-color": on_status, "warning-color": t.warning,
        "error-bg-color": t.destructive, "error-fg-color": white if not t.dark else ink,
        "error-color": t.destructive,
    }


def glass_colors(t: Tokens) -> dict[str, Color]:
    """Colours only the glass rules use (as --lg-* properties)."""
    return {
        "lg-rim": t.highlight, "lg-edge": t.edge, "lg-divider": t.divider,
        "lg-shadow": t.shadow, "lg-hover": t.hover, "lg-active": t.active,
        "lg-fg-dim": t.fg_dim, "lg-fg-faint": t.fg_faint,
        "lg-accent": t.accent, "lg-accent-text": t.accent_text,
        "lg-selection": t.selection,
        "lg-chrome": t.window_chrome, "lg-bar": bar_color(t),
        "lg-glass": t.fg.with_alpha(0.10 if t.dark else 0.07),
        "lg-glass-hi": t.fg.with_alpha(0.16 if t.dark else 0.11),
        "lg-popover-solid": text_popover_color(t),
        # Menus that ask GNOME for blur (data/gtk/asks.css, only where it can be had): the same
        # colour at 62 %, the least that keeps their text at 4.5 to 1 over a white page with
        # GNOME's plain blur behind them, and our lens glass brings much more. Tooltips carry
        # small text and are clearer still, so a little more solid.
        "lg-menu-asks": t.popover.with_alpha(MENU_ASKS),
        "lg-menu-sheen": Color(1, 1, 1, 0.05 if t.dark else 0.35),
        "lg-tooltip-asks": t.osd.with_alpha(TOOLTIP_ASKS),
        # Frosted dialogs and toasts (data/gtk/frosted.css): GTK blurs the window behind them itself.
        "lg-dialog-frost": dialog_color(t).with_alpha(DIALOG_FROST),
        "lg-toast-frost": t.tooltip.with_alpha(TOAST_FROST),
        # Tooltips and toasts carry text over the window's own text: the floating surface.
        # Overlay controls (.osd) sit on pictures and video and stay a little clearer.
        "lg-tooltip": t.tooltip,
        "lg-osd": t.osd.with_alpha(max(t.osd.a, 0.88)),
        "lg-tooltip-fg": Color.hex("#f4f5f9") if t.dark else t.fg,
        "lg-deep-shadow": Color(0, 0, 0, 0.34 if t.dark else 0.22),
        # Header bar buttons: a glass tile under the hovered button only, a little
        # less dense while pressed, and a soft red under Close.
        "lg-tile": Color(1, 1, 1, 0.06 if t.dark else 0.50),
        "lg-tile-press": Color(1, 1, 1, 0.035 if t.dark else 0.32),
        "lg-close": Color.hex("#ff5f57").with_alpha(0.85),
    }


def _px(n: float) -> str:
    return f"{n:g}px" if n else "0"


def button_values(t: Tokens) -> dict[str, str]:
    """The fills and shadows of buttons, as whole CSS values (see render/buttons.py)."""
    b = buttons.of(t, window=True)
    x, y, blur = b.light_at
    out: dict[str, str] = {}

    def light(c: Color, inside: int = 0) -> list[str]:
        """The light on the edge, `inside` px further in when a solid edge covers the first."""
        reach = " ".join((_px(x + inside if x else 0), _px(y + inside), _px(blur), "0"))
        return [f"inset {reach} {c.css}"] if c.a > 0 else []

    def edge(c: Color) -> list[str]:
        return [f"inset 0 0 0 1px {c.css}"] if c.a > 0 else []

    lift = [] if b.style == "flat" else [f"0 1px 3px 0 {t.shadow.with_alpha(t.shadow.a * 0.7).css}"]
    fills = buttons.accent_washes(b.style)
    for state in ("rest", "hover", "press", "off"):
        name = "" if state == "rest" else "-" + state
        face, on = b.face(state), b.face("on_" + state)
        raised = lift if state in ("rest", "hover") else []
        out[f"lg-btn{name}"] = f"linear-gradient(to bottom, {face.top.css}, {face.bottom.css})"
        out[f"lg-btn{name}-shadow"] = ", ".join(light(face.light) + edge(b.edge) + raised) or "none"
        if state == "off":
            continue
        # Over whatever colour the button has: the accent, an app's own, or the red of Delete.
        top, bottom = fills[state]
        out[f"lg-on{name}"] = f"linear-gradient(to bottom, {top.css}, {bottom.css})"
        # On light glass its edge is a deeper shade of itself, which has to lie over the light.
        rim = edge(BLACK.with_alpha(0.18)) if not t.dark and b.style != "flat" else []
        shine = light(on.light, inside=1 if rim else 0)
        out[f"lg-on{name}-shadow"] = ", ".join(rim + shine + ([] if rim else edge(b.on_edge)) + raised) or "none"

    def shadow(k: float) -> str:
        return t.shadow.with_alpha(t.shadow.a * k).css

    # Cards and lists, and what lifts out of its surroundings when it is picked or pointed at: a
    # tab, a folder, a header bar button, a key of the calculator.
    out["lg-card-shadow"] = ", ".join(
        ([f"inset 0 1px 0 {b.card_light.css}"] if b.card_light.a > 0 else []) + edge(b.card_edge) + [f"0 2px 10px 0 {shadow(1)}"])
    out["lg-tile-shadow"] = ", ".join(light(b.hover.light) + edge(b.edge)) or "none"
    out["lg-key-shadow"] = ", ".join(light(b.rest.light) + edge(b.edge) + [f"0 2px 8px -1px {shadow(0.5)}"])
    out["lg-key-hover-shadow"] = ", ".join(light(b.hover.light) + edge(b.edge) + [f"0 3px 10px -1px {shadow(0.7)}"])
    out["lg-ring"], out["lg-on-edge"] = b.ring.css, b.on_edge.css
    # How strong libadwaita's small print is (55 %): text on see-through glass needs more to be read,
    # in a window a little more than in a menu, which is less see-through. A percentage: libadwaita
    # mixes colours with it, too.
    out["dim-opacity"] = f"{(t.fg_hint.a + 0.04) * 100:g}%"
    return out


def scheme_vars(t: Tokens) -> str:
    """The colour variables of one scheme (inside :root)."""
    extra = {
        "overview-bg-color": t.window.with_alpha(max(t.window.a, 0.8)), "overview-fg-color": t.fg,
        # The chosen toggle of a toggle group: a lighter tile in dark, a white one in light
        # (the text colour at 90 % made it a near-black tile under near-black text).
        "active-toggle-bg-color": t.fg.with_alpha(0.22) if t.dark else Color(1, 1, 1, 0.9),
        "active-toggle-fg-color": t.fg,
    }
    rows = {**adwaita_colors(t), **extra, **glass_colors(t)}
    return "\n".join([*(f"  --{k}: {v.css};" for k, v in rows.items()),
                      *(f"  --{k}: {v};" for k, v in button_values(t).items())])


def named_colors(t: Tokens) -> str:
    """@define-color aliases for apps written against the named colours."""
    return "\n".join(f"  @define-color {k.replace('-', '_')} {v.css};"
                     for k, v in adwaita_colors(t).items())


# Where header bar buttons live: libadwaita and GTK 3 header bars, Ptyxis's top bar,
# and the buttons at either end of a tab bar.
_HEADER_SCOPES = ("headerbar", ".top-bar", "tabbar .start-action", "tabbar .end-action")
# Buttons that keep their own look in a header bar: calls to action, the window
# controls (styled on their own), and Files' path bar (a field, not a button row).
# The list is also long on purpose: it has to outrank $glass_btn, which carries nine :not()s.
_HEADER_KEEP = (".suggested-action", ".destructive-action", ".opaque", ".osd", ".close",
                ".minimize", ".maximize", ".chip", ".swatch", ".nautilus-path-button", ".titlebutton")


def header_buttons(state: str = "", child: str = "") -> str:
    """Selector list for flat header bar buttons, with an optional state and child node."""
    keep = "".join(f":not({c})" for c in _HEADER_KEEP)
    return ", ".join(f"{scope} button{keep}{state}{child}" for scope in _HEADER_SCOPES)


def _geometry(t: Tokens) -> dict[str, str]:
    # Window-level things follow the windows' ladder; popovers and menus follow the menus'
    # ladder (a part can have its own radius), see radius.py for the roles.
    w, m = scale(t.window_radius), scale(t.menu_radius)
    glass = ("button:not(.flat):not(.suggested-action):not(.destructive-action)"
             ":not(.opaque):not(.osd):not(.close):not(.minimize):not(.maximize):not(.chip):not(.swatch)")
    return {
        "r_xs": f"{w['xs']}px", "r_s": f"{w['s']}px", "r_m": f"{w['m']}px", "r_l": f"{w['l']}px",
        "pop_xs": f"{m['xs']}px", "pop_m": f"{m['m']}px",
        "r_check": f"{check(t.window_radius)}px",
        "check_line": f"{CHECK_LINE}", "check_line_hover": f"{CHECK_LINE_HOVER}", "check_line_off": f"{CHECK_LINE / 2:g}",
        "glass_btn": glass,
        # Files' folder segments: as strong as $glass_btn plus two classes, so they stay flat.
        "path_btn": f".nautilus-pathbar {glass}.nautilus-path-button",
        "path_btn_hover": f".nautilus-pathbar {glass}.nautilus-path-button:hover:not(.current-dir)",
        "hdr_btn": header_buttons(),
        "hdr_btn_hover": header_buttons(":hover"),
        "hdr_btn_active": header_buttons(":active"),
        "hdr_btn_checked": header_buttons(":checked"),
        "hdr_btn_icon": header_buttons(child=" image"),
        "hdr_btn_icon_active": header_buttons(":active", " image"),
    }


def rules(t: Tokens) -> str:
    return Template(_TEMPLATE.read_text(encoding="utf-8")).substitute(_geometry(t))


# The terminal (Ptyxis) writes its menus' words in its own palette's colour, from a style sheet that
# outranks this one, so a dark terminal on a light desktop writes white words. Its menus' fill
# follows those words: our menu colour while they read on it, the other style's when they don't,
# and the words then take that fill's own text colour. GTK works out a colour from another one
# (rgb(from ...)) only for the `color` property, from the parent's: so the menu's inner box carries
# the fill as its colour and paints it, and the boxes inside it carry the words' colour.
# The colour's r + g + b decides: 384 and less (mid grey and darker) is dark, 414 and more light.
# Each channel is clamped as a whole: GTK 4.24 works out `n * clamp(...)` as 0.
_LIGHT = "(r + g + b - 384)"
_DARK = "(414 - r - g - b)"
_RAMP = 30
# The other style where only one style is in the file: GNOME's plain dark and light menus.
_OTHER_DARK = (Color.hex("#292a30"), Color.hex("#f4f5f9"))
_OTHER_LIGHT = (Color.hex("#f4f5f9"), Color.hex("#1a1b20"))
# The lens glass behind a menu is toned for our own menus (lighter in the light style), so a fill
# of the other style carries its words by itself: nearly solid.
_OTHER_SOLID = 0.88
# The terminal's own fill, where its menus ask for blur: a little more solid than other menus. Its
# style is often forced the other way round from the desktop's (a dark terminal on a light
# desktop), and then the lens behind is toned for the other style: at 62 % its white words came
# to 4.3 to 1 over the light lens, at 72 % they keep 5 to 1 and more.
TERMINAL_ASKS = 0.72


def _follow(own: Color, other: Color, turn: str) -> str:
    """A colour worked out from the parent's: `own`, turning into `other` as `turn` goes from 0 to
    _RAMP."""
    def ch(x: float, y: float, fmt: str = "{}") -> str:
        if x == y:
            return fmt.format(x)
        k = (y - x) / _RAMP
        return (f"clamp({fmt.format(min(x, y))}, calc({fmt.format(x)} + {turn} * {k:.5g}), "
                f"{fmt.format(max(x, y))})")
    r, g, b = (ch(round(x * 255), round(y * 255)) for x, y in ((own.r, other.r), (own.g, other.g), (own.b, other.b)))
    return f"rgb(from currentColor {r} {g} {b} / {ch(round(own.a, 3), round(other.a, 3), '{:g}')})"


def terminal_menus(t: Tokens, other: Tokens | None, asks: bool) -> str:
    """The terminal's menus: a layer of menu glass over the fill it sets itself (which Fedora Glass's
    own terminal colours leave clear), in the colour its words read on. `asks`: the menus ask GNOME
    for blur (data/gtk/asks.css), so they are as see-through as every other menu."""
    other_fill, other_fg = ((other.floating, other.fg) if other is not None
                            else _OTHER_LIGHT if t.dark else _OTHER_DARK)
    wrong = _DARK if t.dark else _LIGHT             # words the wrong lightness for our own fill
    dark_fill_fg, light_fill_fg = (t.fg, other_fg) if t.dark else (other_fg, t.fg)

    def block(sel: str, alpha: float, sheen: float) -> str:
        fill = _follow(t.floating.with_alpha(alpha), other_fill.with_alpha(max(alpha, _OTHER_SOLID)), wrong)
        own = t.floating.with_alpha(alpha).css
        words = _follow(dark_fill_fg, light_fill_fg, _LIGHT)
        shine = f"linear-gradient(to bottom, rgba(255, 255, 255, {sheen:g}), rgba(255, 255, 255, 0) 40%), " if sheen else ""
        # Menus and the tab list have no padding, so their one inner box covers them; a pop-up with
        # padding keeps our own fill with our own words on it.
        menus = (f"{sel}.menu", f"{sel}.tab-menu")
        inner = ", ".join(f"{m} > contents > *" for m in menus)
        return (f"{inner} {{\n  color: {fill};\n  border-radius: inherit;\n"
                f"  background-image: {shine}linear-gradient(currentColor, currentColor);\n"
                f"  box-shadow: inset 0 1px 0 var(--lg-rim), inset 0 0 0 1px var(--lg-edge);\n}}\n"
                f"{', '.join(f'{m} > contents > * > *' for m in menus)} {{ color: {words}; }}\n"
                f"{', '.join(f'{m} > arrow' for m in menus)} {{\n  color: {fill};\n"
                f"  background-image: linear-gradient(currentColor, currentColor);\n}}\n"
                f"{sel}:not(.menu):not(.tab-menu) > contents {{ background-image: {shine}linear-gradient({own}, {own}); }}\n"
                f"{sel}:not(.menu):not(.tab-menu) > contents > * {{ color: {t.fg.css}; }}\n"
                f"{sel}:not(.menu):not(.tab-menu) > arrow {{ background-image: linear-gradient({own}, {own}); }}\n")

    solid = t.floating.a
    if not asks:
        return block(".window-contents popover", solid, 0.06)
    sel = ".window-contents popover.background:not(.lg-solid)"
    return (block(sel, max(MENU_ASKS, TERMINAL_ASKS), 0.06)
            + "@media (prefers-contrast: more) {\n" + block(sel, solid, 0) + "}\n")


def render(dark: Tokens, light: Tokens | None = None, shown: Tokens | None = None, asks: str = "") -> str:
    """Full gtk.css. With both schemes the file switches live with GNOME's
    light/dark setting through prefers-color-scheme; with one it is fixed.

    Only the colours switch: the rules, with their corner radii, are in the file once, so
    with day and night looks they take the radii of `shown`, the look on the desktop now.
    asks: the line that imports the see-through menus (menuglass.import_line), or nothing."""
    parts = [HEADER + asks]
    if light is not None:
        for name, t, other in (("light", light, dark), ("dark", dark, light)):
            parts.append(f"@media (prefers-color-scheme: {name}) {{\n:root {{\n{scheme_vars(t)}\n}}\n"
                         f"{named_colors(t)}\n{terminal_menus(t, other, bool(asks))}}}\n")
    else:
        parts.append(f":root {{\n{scheme_vars(dark)}\n}}\n"
                     f"{named_colors(dark).replace('  ', '')}\n{terminal_menus(dark, None, bool(asks))}")
    # High Contrast: small print as strong as libadwaita makes it there.
    parts.append("@media (prefers-contrast: more) {\n:root { --dim-opacity: 90%; }\n}\n")
    parts.append(rules(shown or dark))
    return "\n".join(parts)
