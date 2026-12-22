"""Whether app menus can ask GNOME for blur behind them (GNOME 51 and GTK 4.23.3 or newer).

GTK 4 sends the request (ext-background-effect) for a pop-up whose style gives it
`backdrop-filter: blur()`, and only from 4.23.3 on; GNOME's window manager answers it from
51 on. Both names carry their version: libgtk-4.so.1.2400.2 is GTK 4.24.2, libmutter-51.so.0
belongs to GNOME 51. Without either, the menus' see-through rules would show the page under a
menu sharp, so data/gtk/asks.css is then left out and the menus stay solid.
"""

from __future__ import annotations

import glob
import re
from functools import lru_cache
from pathlib import Path

# The first GTK 4 that asks, and the first window manager that answers.
GTK_ASKS = (4, 23, 3)
MUTTER_ANSWERS = 51
# The first GTK 4 whose own blur leaves no old pixels behind (frosted dialogs).
GTK_FROSTS = (4, 26, 0)

_LIB_DIRS = ("/usr/lib64", "/usr/lib", "/usr/lib/*-linux-gnu", "/usr/local/lib64", "/usr/local/lib")
# GTK names its library 1.(binary age - interface age).(interface age), where the binary age is
# 100 * minor + micro: 4.24.1 is libgtk-4.so.1.2400.1, the test release 4.25.1 libgtk-4.so.1.2501.0.
_GTK = re.compile(r"libgtk-4\.so\.1\.(\d{3,4})\.(\d{1,3})$")
_MUTTER = re.compile(r"libmutter-(\d{2,3})\.so\.0$")

# The rules themselves, shipped with the app (under /usr in the packages, where a sandbox can't see).
ASKS_CSS = Path(__file__).resolve().parent / "data/gtk/asks.css"
FROSTED_CSS = Path(__file__).resolve().parent / "data/gtk/frosted.css"


def _names(pattern: str, roots: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for root in roots:
        out += [Path(p).name for p in glob.glob(f"{root}/{pattern}")]
    return out


def gtk_version(roots: tuple[str, ...] = _LIB_DIRS) -> tuple[int, int, int] | None:
    found = []
    for name in _names("libgtk-4.so.1.*", roots):
        if m := _GTK.match(name):
            age, interface = int(m.group(1)), int(m.group(2))
            found.append((4, age // 100, age % 100 + interface))
    return max(found) if found else None


def mutter_version(roots: tuple[str, ...] = _LIB_DIRS) -> int | None:
    found = [int(m.group(1)) for n in _names("libmutter-*.so.0", roots) if (m := _MUTTER.match(n))]
    return max(found) if found else None


@lru_cache(maxsize=1)
def supported() -> bool:
    """GNOME 51 or newer, and a GTK 4 that asks."""
    g, m = gtk_version(), mutter_version()
    return g is not None and m is not None and g >= GTK_ASKS and m >= MUTTER_ANSWERS


@lru_cache(maxsize=1)
def frosted_supported() -> bool:
    """A GTK 4 whose blur inside the app leaves no old pixels behind (4.26 or newer)."""
    g = gtk_version()
    return g is not None and g >= GTK_FROSTS


def import_line(path: Path = ASKS_CSS) -> str:
    """The line that makes gtk.css read asks.css: a file: address, as GTK takes it."""
    return f'@import url("{path.as_uri()}");\n'


# The glass extension (render/glass.py UUID), named here so that this module needs nothing else.
GLASS_UUID = "liquid-glass@djshiye.github.io"


def lens_switched_off(env) -> bool:
    """The user switched the glass off in GNOME (the glass extension on GNOME's switched-off list,
    or all extensions off): nothing puts our lens behind app menus then, and GNOME's plain blur
    leaves dark menus over a white page at 3 to 1. Apps started after that get solid menus (the
    watcher renders gtk.css again on the switch); GTK reads the file once, so open apps keep theirs.
    Not "missing from the switched-on list": before the first Apply it is missing from that too."""
    off = env.gsettings_get("org.gnome.shell", "disabled-extensions")
    return env.extensions_switched_off() or (off is not None and f"'{GLASS_UUID}'" in off)
