"""A pleasant colour from the wallpaper, for "Match my wallpaper".

Shared by the app and the `fedora-glass watch` service, so it never needs Qt: the app reads
pictures with Qt (gui/wallcolour.py, on a worker thread), the watcher with GdkPixbuf
(pixbuf_pixels, in a helper process: pixbuf_pixels_apart). The picture is read small (64 px). Near-black, near-white and grey
pixels say nothing about the picture's colour, so they are skipped; the rest are put in
hue buckets weighted by how saturated they are, and the fullest bucket wins. That colour is
then softened: a tint is a pale, gentle version of it (like the default #8fa8c8), an accent
a clear, readable one. A picture with no colour in it gives the default tint back.
The maths has no Qt in it, so the tests run it on plain pixels.

The watcher also uses `rematch` here: a look that follows the wallpaper takes the colours of
the picture GNOME shows now, the same way the app does at Apply.
"""

from __future__ import annotations

import colorsys
import functools
import math
import os
import re
import time
from collections.abc import Callable, Iterable
from pathlib import Path

BUCKETS = 24
SAMPLE = 64


def dominant(pixels: Iterable[tuple[int, int, int]]) -> tuple[int, int, int] | None:
    """The picture's main colour as (r, g, b) 0..255, or None when it has no colour."""
    weight = [0.0] * BUCKETS
    sums = [[0.0, 0.0, 0.0] for _ in range(BUCKETS)]
    for r, g, b in pixels:
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        v = max(r, g, b) / 255
        if v < 0.14 or l > 0.9 or s < 0.18 or (max(r, g, b) - min(r, g, b)) < 24:
            continue        # near-black, near-white or grey
        w = s * s * (0.4 + v)   # saturated colour counts most
        i = int(h * BUCKETS) % BUCKETS
        weight[i] += w
        sums[i][0] += r * w
        sums[i][1] += g * w
        sums[i][2] += b * w
    # Neighbouring buckets belong together (a sunset's orange spans two).
    best = max(range(BUCKETS), key=lambda i: weight[i] + 0.5 * (weight[i - 1] + weight[(i + 1) % BUCKETS]))
    total = weight[best]
    if total <= 0:
        return None
    return tuple(int(round(c / total)) for c in sums[best])  # type: ignore[return-value]


def _hex(r: float, g: float, b: float) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(round(c * 255)))) for c in (r, g, b)))


def as_tint(rgb: tuple[int, int, int]) -> str:
    """A soft tint for the glass: the colour's hue, gentle saturation, light."""
    h, _l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    return _hex(*colorsys.hls_to_rgb(h, 0.66, min(0.5, max(0.28, s * 0.6))))


def as_accent(rgb: tuple[int, int, int]) -> str:
    """An accent for buttons and highlights: the colour's hue, clear and mid-dark enough for
    white text on it."""
    h, _l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    # Yellow and green look lighter than blue at the same lightness: a little darker there.
    light = 0.42 if 0.1 < h < 0.45 else 0.5
    return _hex(*colorsys.hls_to_rgb(h, light, min(0.75, max(0.5, s))))


# The characters settings.json never keeps in wallpaper_match (settings._CONTROL): left in a
# key, the saved key would never equal it again, and every event would read the picture anew.
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]+")


def picture_key(path: str, now: float | None = None) -> str:
    """Which picture this is, as it is now: its path, change time and size. "" when it isn't
    there. A slideshow's key also names the picture it shows `now` (see slideshow_now), so
    each new slide counts as a new picture."""
    if not path:
        return ""
    try:
        st = os.stat(path)
    except OSError:
        return ""
    key = f"{path}|{st.st_mtime_ns}|{st.st_size}"
    if path.lower().endswith(".xml"):
        shown, _left = slideshow_now(path, now)
        key += "|" + picture_key(shown)     # never another slideshow (see _picture)
    return _CONTROL.sub("", key)


SLIDESHOW_MAX = 256 * 1024


def _picture(el) -> str:
    """The picture a slide names in <file>, <from> or <to>: its text, or the largest of its
    <size width=.. height=..> entries. Only a plain picture file counts (never a slideshow)."""
    if el is None:
        return ""

    def area(s) -> int:
        try:
            return int(s.get("width", 0)) * int(s.get("height", 0))
        except ValueError:
            return 0
    sizes = [s for s in el.findall("size") if s.text and s.text.strip()]
    pic = (max(sizes, key=area).text if sizes else el.text or "").strip()
    return pic if os.path.isabs(pic) and not pic.lower().endswith(".xml") else ""


def _number(el, kind=float):
    try:
        v = kind((el.text or "").strip()) if el is not None else 0
    except (ValueError, OverflowError):
        return 0
    return v if math.isfinite(v) else 0


def _slideshow(path: str) -> tuple[float, list[tuple[float, str, str]]] | None:
    """A GNOME slideshow (.xml wallpaper): its start time, and its slides in order as
    (seconds, picture, picture after): a <static> slide shows one picture (the two are the
    same), a <transition> fades from one to the other. None when it can't be read. Read only
    up to SLIDESHOW_MAX bytes."""
    import xml.etree.ElementTree as ET
    try:
        with open(path, "rb") as f:
            data = f.read(SLIDESHOW_MAX + 1)
        if len(data) > SLIDESHOW_MAX:
            return None
        root = ET.fromstring(data)
    except (OSError, ET.ParseError, ValueError):
        return None
    start = 0.0
    slides = []
    for el in root:
        if el.tag == "starttime":
            # Local time, as GNOME reads it (mktime).
            f = [_number(el.find(k), int) for k in ("year", "month", "day", "hour", "minute", "second")]
            try:
                start = time.mktime((*f, 0, 0, -1))
            except (OverflowError, ValueError):
                start = 0.0
        elif el.tag == "static":
            pic = _picture(el.find("file"))
            slides.append((_number(el.find("duration")), pic, pic))
        elif el.tag == "transition":
            slides.append((_number(el.find("duration")), _picture(el.find("from")), _picture(el.find("to"))))
    return start, slides


def slideshow_picture(path: str) -> str:
    """The first picture of a GNOME slideshow (.xml wallpaper), or "" when there is none."""
    show = _slideshow(path)
    pic = show[1][0][1] if show and show[1] else ""
    return pic if pic and Path(pic).is_file() else ""


def slideshow_now(path: str, now: float | None = None) -> tuple[str, float | None]:
    """The picture a GNOME slideshow shows at `now` (seconds since the epoch; now when None),
    and the seconds until it shows another one (None: never). GNOME loops the slides from
    the start time; a fade counts as its first picture until half way, then as the next one.
    ("", None) when it can't be read; "" for a picture that isn't there."""
    show = _slideshow(path)
    if show is None:
        return "", None
    start, slides = show
    phases: list[tuple[float, str]] = []        # (seconds, picture), in order
    for secs, a, b in slides:
        if secs <= 0:
            continue                            # GNOME never shows it
        phases += [(secs, a)] if a == b else [(secs / 2, a), (secs / 2, b)]
    total = sum(s for s, _ in phases)
    if not phases or not math.isfinite(total):
        return slideshow_picture(path), None
    t = math.fmod((time.time() if now is None else now) - start, total)
    if t < 0:
        t += total
    i, at = 0, 0.0
    for i, (secs, _pic) in enumerate(phases):
        if at + secs > t:
            break
        at += secs
    shown = phases[i][1]
    left = at + phases[i][0] - t
    for k in range(1, len(phases)):
        secs, pic = phases[(i + k) % len(phases)]
        if pic != shown:
            break
        left += secs
    else:
        left = None                             # one picture all along
    return (shown if shown and Path(shown).is_file() else ""), left


def pixbuf_pixels(path: str) -> list[tuple[int, int, int]] | None:
    """The picture, decoded small through GdkPixbuf (GNOME's own loaders, .jxl among them),
    scaled down while it is decoded. None when GdkPixbuf isn't there or can't read it."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf, GLib
    except (ImportError, ValueError):
        return None
    try:
        info = GdkPixbuf.Pixbuf.get_file_info(path)
        w, h = (info[1], info[2]) if info and info[0] is not None else (0, 0)
        if w > 0 and h > 0:
            k = SAMPLE / max(w, h)
            w, h = max(1, round(w * k)), max(1, round(h * k))
        else:
            w = h = SAMPLE
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, True)
        if pb is None:
            return None
        width, height, stride, n = pb.get_width(), pb.get_height(), pb.get_rowstride(), pb.get_n_channels()
        data = bytes(pb.get_pixels())
    except (GLib.Error, OSError, ValueError, TypeError):
        return None
    if n < 3 or width <= 0 or height <= 0:
        return None
    out = []
    for y in range(height):
        row = y * stride
        for x in range(width):
            i = row + x * n
            out.append((data[i], data[i + 1], data[i + 2]))
    return out


# The watcher reads a new wallpaper in a short-lived helper process (pixbuf_pixels_apart):
# GNOME's picture loaders hand the whole full-size picture to the process that asks, and the
# memory it took is kept by that process afterwards. In the watcher, which runs all session,
# one large wallpaper left 30-55 MB behind for good; in a helper it goes when the helper ends.
HELPER_TIMEOUT_S = 60
_HELPER = (
    "import sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from fedoraglass.wallcolour import pixbuf_pixels\n"
    "px = pixbuf_pixels(sys.argv[2])\n"
    "sys.stdout.buffer.write(bytes(c for p in px for c in p) if px else b'')\n"
    "sys.exit(0 if px else 3)\n"
)
_PICTURE_HELPER = (
    "import sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from fedoraglass.wallcolour import pixbuf_picture\n"
    "pic = pixbuf_picture(sys.argv[4], int(sys.argv[2]), int(sys.argv[3]))\n"
    "if pic:\n"
    "    sys.stdout.buffer.write(b'%d %d\\n' % pic[:2] + pic[2])\n"
    "sys.exit(0 if pic else 3)\n"
)


def _helped(code: str, *args: str) -> bytes | None:
    """What a helper process running `code` wrote; None when it failed, hung or wrote nothing."""
    import subprocess
    import sys
    here = str(Path(__file__).resolve().parent.parent)
    try:
        # -I: the helper imports only this Fedora Glass and the system's own modules.
        p = subprocess.run([sys.executable, "-I", "-c", code, here, *args], capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=HELPER_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout if p.returncode == 0 and p.stdout else None


def pixbuf_pixels_apart(path: str) -> list[tuple[int, int, int]] | None:
    """pixbuf_pixels, in a helper process that ends once the picture is read (see _HELPER).
    None when the picture can't be read, as pixbuf_pixels says."""
    import sys
    if not sys.executable:
        return pixbuf_pixels(path)      # no Python to start a helper with (embedded)
    data = _helped(_HELPER, path)
    if not data or len(data) % 3 or len(data) > SAMPLE * SAMPLE * 3:
        return None
    return [(data[i], data[i + 1], data[i + 2]) for i in range(0, len(data), 3)]


def pixbuf_picture(path: str, side: int, pixels: int) -> tuple[int, int, bytes] | None:
    """The whole picture as GNOME's own loaders read it (.jxl among them): its width, its
    height, and red, green and blue for each pixel, row by row. Scaled down, keeping its
    shape, only beyond `side` or `pixels`; see-through parts sit on black. None when
    GdkPixbuf isn't there or can't read it."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf, GLib
    except (ImportError, ValueError):
        return None
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file(path)
        pb = (pb.apply_embedded_orientation() or pb) if pb else None
        if pb is None:
            return None
        w, h = pb.get_width(), pb.get_height()
        k = min(1.0, side / max(w, h), math.sqrt(pixels / (w * h)))
        if k < 1:
            w, h = (max(1, int(v * k + 1e-6)) for v in (w, h))      # 49.99… is 50, not 49
            pb = pb.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
        if pb.get_has_alpha():
            black = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, w, h)
            black.fill(0x000000ff)
            pb.composite(black, 0, 0, w, h, 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
            pb = black
        stride, n, data = pb.get_rowstride(), pb.get_n_channels(), memoryview(pb.get_pixels())
    except (GLib.Error, OSError, ValueError, TypeError, AttributeError, ZeroDivisionError):
        return None
    if n != 3 or len(data) < stride * (h - 1) + w * 3:
        return None
    return w, h, b"".join(data[y * stride:y * stride + w * 3] for y in range(h))


def pixbuf_picture_apart(path: str, side: int, pixels: int) -> tuple[int, int, bytes] | None:
    """pixbuf_picture, in a helper process that ends once the picture is read (see _HELPER)."""
    import sys
    if not sys.executable:
        return pixbuf_picture(path, side, pixels)
    head, _nl, data = (_helped(_PICTURE_HELPER, str(side), str(pixels), path) or b"").partition(b"\n")
    if not re.fullmatch(rb"[1-9]\d{0,5} [1-9]\d{0,5}", head):
        return None
    w, h = map(int, head.split())
    return (w, h, data) if max(w, h) <= side and w * h <= pixels and len(data) == w * h * 3 else None


def colours_of(path: str, read: Callable[[str], list[tuple[int, int, int]] | None] = pixbuf_pixels) -> dict:
    """{"key", "tint", "accent", "unreadable"} for the picture at `path`, decoded by `read`.
    Tint and accent are "" when there is no colour to take; "unreadable" says that was
    because the picture can't be read at all, not because it has hardly any colour."""
    now = time.time()
    key = picture_key(path, now)
    pic = path
    if key and path.lower().endswith(".xml"):
        pic, _left = slideshow_now(path, now)   # a slideshow: the picture it shows now
    pixels = read(pic) if key and pic and Path(pic).is_file() else None
    if pixels is None:
        return {"key": key, "tint": "", "accent": "", "unreadable": True}
    rgb = dominant(pixels)
    if rgb is None:
        return {"key": key, "tint": "", "accent": "", "unreadable": False}
    return {"key": key, "tint": as_tint(rgb), "accent": as_accent(rgb), "unreadable": False}


# ---- following the wallpaper without the app (fedora-glass watch) -------------------------
BACKGROUND = "org.gnome.desktop.background"
PICTURE_KEYS = {"light": "picture-uri", "dark": "picture-uri-dark"}


def picture_path(value: str | None) -> str:
    """A picture-uri value as GSettings prints it ('file:///…'), as a local path; "" for none,
    another kind of URI, or a file that isn't there."""
    v = (value or "").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        # GSettings prints a string with a ' in it in double quotes ("file:///…/Dino's
        # beach.jpg": a ' is left as it is in a file URI), and escapes with a backslash.
        import ast
        try:
            parsed = ast.literal_eval(v)
        except (ValueError, SyntaxError):
            parsed = None
        v = parsed if isinstance(parsed, str) else v.strip("'\"")
    if not v.startswith("file://"):
        return ""
    from urllib.parse import unquote, urlparse
    p = Path(unquote(urlparse(v).path))
    return str(p) if p.is_file() else ""


def wallpaper_path(env, dark: bool) -> str:
    """The picture GNOME shows in this style: picture-uri-dark in dark (picture-uri when it
    has none, or GNOME is older and has no such key), picture-uri in light."""
    order = ("dark", "light") if dark else ("light", "dark")
    for mode in order:
        try:
            path = picture_path(env.gsettings_get(BACKGROUND, PICTURE_KEYS[mode]))
        except Exception:  # noqa: BLE001 - a key that can't be read is no picture
            path = ""
        if path:
            return path
    return ""


def mark(key: str, dark: bool) -> str:
    """What settings.json keeps in wallpaper_match: the picture's key and its style."""
    return key + ("|dark" if dark else "|light")


def picture_of(match: str) -> str:
    """The picture's key in a wallpaper_match, without the style it was noted in (1.5.24
    noted none)."""
    for tag in ("|dark", "|light"):
        if match.endswith(tag):
            return match[:-len(tag)]
    return match


def follows(s) -> bool:
    """The look takes its tint or accent from the wallpaper."""
    return bool(getattr(s, "tint_from_wallpaper", False) or getattr(s, "accent_from_wallpaper", False))


def rematch(s, path: str, dark: bool, read: Callable[[str], list[tuple[int, int, int]] | None] = pixbuf_pixels):
    """The look `s` with the colours of the picture at `path` (shown in this style), as the
    app takes them at Apply: the tint and the accent whose switches are on, and the picture
    noted in wallpaper_match. None when there is nothing to change: the look doesn't follow
    the wallpaper, there is no picture, it is the picture the colours came from, or it can't
    be read (then the app still says the wallpaper changed, and its Apply can try)."""
    from dataclasses import replace
    if not follows(s) or not path:
        return None
    key = picture_key(path)
    if not key:
        return None
    m = mark(key, dark)
    if m == s.wallpaper_match or picture_of(s.wallpaper_match) == key:
        # The same picture, maybe noted in the other style (GNOME shows one picture in
        # both): its colours are the ones the look has, so it isn't decoded again and
        # settings.json isn't written for nothing at each dark/light switch.
        return None
    c = colours_of(path, read)
    if c.get("unreadable") or c.get("key") != key:
        return None
    values = {"wallpaper_match": m}
    if s.tint_from_wallpaper and c["tint"]:
        values["tint"] = c["tint"]
    if s.accent_from_wallpaper and c["accent"]:
        values["accent"] = c["accent"]
    return replace(s, **values)


def unmatched(s):
    """A look GNOME's light/dark switch is about to put in place: its colours are those of
    the picture it was saved with, so the picture noted in it is dropped, and rematch reads
    the one shown now even when that is the same."""
    from dataclasses import replace
    return replace(s, wallpaper_match="")


@functools.lru_cache(maxsize=2)
def _pixels_once(path: str, key: str) -> list[tuple[int, int, int]] | None:
    """pixbuf_pixels_apart, once for one picture (`key` tells when the file changed)."""
    return pixbuf_pixels_apart(path)


def switched_in(env, s, dark: bool):
    """`s` as the watcher puts it on the desktop when GNOME switches to this style: with the
    colours of the wallpaper, where it follows it (see Watcher.changed). For the files that
    hold both styles. A picture that can't be read leaves the colours it was saved with."""
    if not follows(s):
        return s
    s = unmatched(s)
    path = wallpaper_path(env, dark)
    return rematch(s, path, dark, lambda pic: _pixels_once(pic, picture_key(pic))) or s


def can_read_pictures() -> bool:
    """GdkPixbuf is there to decode pictures with (the watcher has no Qt)."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf  # noqa: F401
    except (ImportError, ValueError, AttributeError):
        return False
    return True
