"""GTK 3 stylesheet, on top of adw-gtk3 or the user's own GTK 3 theme.

adw-gtk3 colours everything from libadwaita's named colours, and GTK 3 resolves
named colours late, so redefining them in ~/.config/gtk-3.0/gtk.css recolours
the whole theme. GTK 3 has no media queries or custom properties, so this file
is written for one scheme (the active one) and carries `@lg_*` colours of its own.
"""

from __future__ import annotations

from pathlib import Path
from string import Template

from ..color import Color
from ..palette import Tokens
from . import buttons
from .gtk4 import _geometry, adwaita_colors, button_values, glass_colors, view_color

_TEMPLATE = Path(__file__).resolve().parent.parent / "data/gtk/gtk3.css.tpl"
HEADER = "/* Fedora Glass for GTK 3. Generated, edits are overwritten. */\n"

THEMES = ("adw-gtk3", "adw-gtk3-dark")


def theme_name(t: Tokens) -> str:
    return "adw-gtk3-dark" if t.dark else "adw-gtk3"


# A dark GTK 3 theme kept on a light desktop (Orchis-Dark with the desktop in light mode)
# sits on the Shell's light window glass, which is bright everywhere. Its window fill
# is made this solid at least, so its white text keeps 4.5:1 even on a white wallpaper
# (measured 4.9:1 and up; the usual 0.63 gave 3.1:1).
DARK_ON_LIGHT_GLASS_ALPHA = 0.82

# The names a theme says its text colour with. A sheet for both halves of a theme leaves them to
# the theme: they tell it which half an app runs with (see render/halves.py).
TEXT_NAMES = ("window_fg_color", "view_fg_color", "theme_fg_color", "theme_text_color")


def named_colors(t: Tokens, on_light_glass: bool = False) -> dict[str, Color]:
    window = t.window
    if on_light_glass and t.dark:
        window = window.with_alpha(max(window.a, DARK_ON_LIGHT_GLASS_ALPHA))
    colors = {k.replace("-", "_"): v for k, v in {**adwaita_colors(t), **glass_colors(t)}.items()}
    colors.update({
        "window_bg_color": window,
        "headerbar_bg_color": window, "headerbar_backdrop_color": window,
        "lg_fg": t.fg,
    })
    # The names GTK 3 itself offers to apps. All of them: one that is missing here comes from the
    # theme below, in the colours of its light half (Meld drew hard white lines with `borders`).
    view, faint, line = view_color(t), colors["lg_fg_faint"], colors["lg_divider"]
    for state in ("", "unfocused_"):
        colors.update({
            f"theme_{state}bg_color": window, f"theme_{state}fg_color": t.fg,
            f"theme_{state}base_color": view, f"theme_{state}text_color": t.fg,
            f"theme_{state}selected_bg_color": t.accent, f"theme_{state}selected_fg_color": t.accent_fg,
            f"{state}borders": line,
        })
    colors.update({
        "insensitive_bg_color": window, "insensitive_fg_color": faint, "insensitive_base_color": view,
        "unfocused_insensitive_color": faint,
        "content_view_bg": view, "text_view_bg": view,
        # The hint in an empty field, as strong as in GTK 4's. GTK 3 takes a plain colour only, and a
        # middle grey for want of one, which is hard to read on dark glass.
        "placeholder_text_color": t.window.with_alpha(1).mix(t.fg, t.fg_hint.a + 0.04),
        # Below the words of a warning: deep under white ones, bright under dark ones. The colour of a
        # warning itself is the other way round, and turned the strip khaki.
        "lg_amber": Color.hex("#b87a00" if t.dark else "#f5c04f"),
    })
    return colors


def _buttons(t: Tokens, accent_like: Tokens | None = None) -> dict[str, str]:
    """GTK 4's button values under this template's names (GTK 3 has no variables for whole
    values), and the few states libadwaita draws by itself there. accent_like: buttons in the
    accent colour get the light and the edge they have in this other style."""
    out = {k.removeprefix("lg-").replace("-", "_"): v for k, v in button_values(t).items()}
    b = buttons.of(t, window=True)
    out.update(
        # Before another shadow in the same list, where "none" is not allowed.
        tile_lead="" if out["tile_shadow"] == "none" else out["tile_shadow"] + ", ",
        off_alpha=f"{b.on_off.top.a:g}", on_off_fg=b.on_off_fg.css, on_ring=b.on_ring.css)
    if accent_like is not None:
        out.update({k: v for k, v in _buttons(accent_like).items()
                    if k == "off_alpha" or (k.startswith("on") and k != "on_off_fg")})
    return out


def render(t: Tokens, on_light_glass: bool = False, half_with: Tokens | None = None) -> str:
    """on_light_glass: the sheet is dark (it follows a kept dark theme) while the desktop,
    and so the Shell's window glass, is light.
    half_with: this sheet is one of the two halves.join() makes one of, and these are the light
    one's tokens. A button in the accent colour looks the same in both then."""
    colors = named_colors(t, on_light_glass)
    if half_with is not None:
        colors = {k: v for k, v in colors.items() if k not in TEXT_NAMES}
    lines = "\n".join(f"@define-color {k} {v.css};" for k, v in colors.items())
    rules = Template(_TEMPLATE.read_text(encoding="utf-8")).substitute({**_geometry(t), **_buttons(t, half_with)})
    return f"{HEADER}\n{lines}\n\n{rules}"
