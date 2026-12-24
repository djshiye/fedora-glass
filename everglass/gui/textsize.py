"""GNOME's text size in the settings app (Settings, Accessibility: "Large Text" is 1.25). Qt knows nothing of
it, so the whole app is drawn that much larger, as far as its smallest window still fits the screen.
No Qt here: Qt takes a scale only before it starts."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .. import openapps

if TYPE_CHECKING:
    from ..env import Env

LEAST = (1000, 600)         # the smallest window (gui/qml/Main.qml), without its shadow
_SHADOW, _BAR = 36, 48      # px of the screen that the shadow and the taskbar take
_UNKNOWN_SCREEN = 1.25      # as large as it gets when GNOME doesn't say how big the screen is
_MUTTER = "org.gnome.Mutter.DisplayConfig"


def _main_screen(bus: Any) -> tuple[float, float] | None:
    """The size of the main screen in the px windows are measured in; None when GNOME doesn't say."""
    try:
        _serial, monitors, places, _more = bus.call(_MUTTER, "/org/gnome/Mutter/DisplayConfig", _MUTTER, "GetCurrentState")
        _x, _y, scale, turned, _main, shown, _p = next((p for p in places if p[4]), places[0])
        modes = next(modes for spec, modes, _props in monitors if spec == shown[0])
        w, h = next((m[1], m[2]) for m in modes if m[6].get("is-current"))
        return (h / scale, w / scale) if turned % 2 else (w / scale, h / scale)
    except Exception:  # noqa: BLE001 (no bus, or not GNOME)
        return None


def app_scale(env: "Env", bus: Any = None) -> float:
    """How much larger than usual the app is drawn: 1, or up to GNOME's text size."""
    try:
        want = float(env.gsettings_get("org.gnome.desktop.interface", "text-scaling-factor") or 1)
    except ValueError:
        return 1.0
    if not want > 1:
        return 1.0      # smaller text is not followed: the app's own is as small as it reads well
    screen = _main_screen(bus or openapps.session_bus())
    fits = _UNKNOWN_SCREEN if screen is None else min((screen[0] - _SHADOW) / LEAST[0],
                                                      (screen[1] - _SHADOW - _BAR) / LEAST[1])
    return round(max(1.0, min(want, fits)), 3)
