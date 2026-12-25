"""Take Everglass's own keys back out of another app's settings file.

Some targets don't own a whole file: they set a few keys in an app's own settings
(VS Code's settings.json, qBittorrent.conf, btop.conf, ...). Restore normally puts the
copy from before the first Apply back. When the file has changed since Apply (the user
changed a setting, or the app rewrote it), that copy would wipe those changes, so only
our keys go back to what they were before, and everything else stays as it is now.

A spec (WriteFile.edits) names the format and the keys:
    ("json", ("workbench.colorTheme", ...))     top-level keys of a JSON object
    ("ini", "Section", ("key", ...))            keys inside [Section] (QSettings style)
    ("inis", (("Section", ("key", ...)), ...))   several [Section]s of one INI file (a Flatpak's GSettings keyfile)
    ("conf", ("key", ...))                      `key = value` lines (btop.conf style)
    ("block", "begin marker", "end marker")      our marked lines (Firefox's userChrome.css, user.js)
"""
from __future__ import annotations

import json
import re

from .render.apps import conf_set, ini_set, without_block


def _ini_section(text: str, section: str) -> tuple[list[str], int | None, int]:
    lines = text.splitlines(keepends=True)
    start, end = None, len(lines)
    for i, ln in enumerate(lines):
        m = re.match(r"\s*\[(.*)\]\s*$", ln)
        if m:
            if start is not None:
                end = i
                break
            if m.group(1) == section:
                start = i
    return lines, start, end


def _ini_key(line: str) -> str | None:
    return line.split("=", 1)[0].strip() if "=" in line else None


def ini_get(text: str, section: str, key: str) -> str | None:
    lines, start, end = _ini_section(text, section)
    if start is None:
        return None
    for ln in lines[start + 1:end]:
        if _ini_key(ln) == key:
            return ln.split("=", 1)[1].rstrip("\r\n")
    return None


def ini_del(text: str, section: str, key: str) -> str:
    lines, start, end = _ini_section(text, section)
    if start is None:
        return text
    return "".join(ln for i, ln in enumerate(lines) if not (start < i < end and _ini_key(ln) == key))


_CONF = re.compile(r"\s*([A-Za-z0-9_]+)\s*=(.*)$")


def conf_get(text: str, key: str) -> str | None:
    for ln in text.splitlines():
        m = _CONF.match(ln)
        if m and m.group(1) == key:
            return m.group(2).strip()
    return None


def conf_del(text: str, key: str) -> str:
    return "".join(ln for ln in text.splitlines(keepends=True)
                   if not ((m := _CONF.match(ln.rstrip("\r\n"))) and m.group(1) == key))


# The values Apply sets in another app's settings, now and under the old names (Fedora Glass,
# Liquid Glass):
# VS Code's "Everglass Dark" and "Everglass Light", Ptyxis's palette "Everglass",
# Kvantum's Everglass, the everglass of btop and micro, Prism's liquid-glass, Vencord's
# liquid-glass.theme.css, and qBittorrent's theme in our own folder.
_OURS = re.compile(r"(everglass|(?:fedora|liquid)[- ]?glass)( dark| light)?(\.theme)?(\.css)?", re.IGNORECASE)
_OUR_FILE = re.compile(r".*/(fedora|liquid)-glass/qbittorrent/config\.json")


def _names_us(value) -> bool:
    """A value that points at our own theme. Before 1.5.7 a second Apply could store a copy
    that already held our keys as the original; such a value never goes back. Only the whole
    value counts: a theme of the user's that merely carries the name (someone else's
    "Liquid Glass Pro") is theirs, and goes back."""
    if not isinstance(value, str):
        return False
    text = value.strip().strip("'\"").strip()
    return bool(_OURS.fullmatch(text) or _OUR_FILE.fullmatch(text))


def unmerge(current: str, original: str | None, spec) -> str | None:
    """`current` with the keys in `spec` put back as they were in `original` (None: the
    file did not exist, so the keys go). None when either file can't be read as that
    format, or the spec is unknown."""
    if not spec:
        return None
    kind = spec[0]
    if kind == "json":
        try:
            cur = json.loads(current) if current.strip() else {}
            orig = json.loads(original) if original and original.strip() else {}
        except (ValueError, RecursionError):    # nested thousands deep: not readable either
            return None
        if not isinstance(cur, dict) or not isinstance(orig, dict):
            return None
        for k in spec[1]:
            v = orig.get(k)
            if isinstance(v, list):
                v = [i for i in v if not _names_us(i)]     # e.g. Vencord's enabledThemes
            if k in orig and not _names_us(v):
                cur[k] = v
            else:
                cur.pop(k, None)
        return json.dumps(cur, indent=2, ensure_ascii=False) + "\n"
    if kind == "ini":
        section, keys = spec[1], spec[2]
        out = current
        for k in keys:
            old = ini_get(original, section, k) if original else None
            keep = old is not None and not _names_us(old)
            out = ini_set(out, section, {k: old}) if keep else ini_del(out, section, k)
        return out
    if kind == "inis":
        out = current
        for section, keys in spec[1]:
            out = unmerge(out, original, ("ini", section, tuple(keys)))
        return out
    if kind == "conf":
        out = current
        for k in spec[1]:
            old = conf_get(original, k) if original else None
            keep = old is not None and not _names_us(old)
            out = conf_set(out, {k: old}) if keep else conf_del(out, k)
        return out
    if kind == "block":
        # Only our marked lines go: the original never had them, and every line the
        # user wrote (before or since) stays as it is.
        return without_block(current, spec[1], spec[2])
    return None


# ---- is our part of another app's settings file still there? -------------------------------
# Apps rewrite their own settings files all the time (Vencord on every setting it stores, with
# its own indent; qBittorrent on every exit). That is not "another app replaced the look":
# only our keys count, not the bytes of the whole file.

def _snapshot(text: str, spec):
    """The values our keys hold in `text`, as plain JSON-able data. None when the file can't
    be read as that format, or the spec is unknown."""
    kind = spec[0] if spec else None
    if kind == "json":
        try:
            data = json.loads(text) if text.strip() else {}
        except (ValueError, RecursionError):
            return None
        if not isinstance(data, dict):
            return None
        return {k: data[k] for k in spec[1] if k in data}
    if kind == "ini":
        out = {}
        for k in spec[2]:
            v = ini_get(text, spec[1], k)
            if v is not None:
                out[k] = v.strip()
        return out
    if kind == "inis":
        return [_snapshot(text, ("ini", section, tuple(keys))) for section, keys in spec[1]]
    if kind == "conf":
        return {k: v for k in spec[1] if (v := conf_get(text, k)) is not None}
    if kind == "block":
        return without_block(text, spec[1], spec[2]) != text
    return None


def ours_written(text: str, spec):
    """What Apply set in this file, kept with its record so a later check can tell our
    keys apart from everything else the app writes there."""
    return _snapshot(text, spec)


def _same(wrote, now) -> bool:
    if isinstance(wrote, dict):
        if not isinstance(now, dict):
            return False
        return all(k in now and _same(v, now[k]) for k, v in wrote.items()) and \
            not any(k not in wrote for k in now)
    if isinstance(wrote, list) and isinstance(now, list) and \
            any(_names_us(i) for i in wrote):
        # A list we added our entry to (Vencord's enabledThemes): the user may turn other
        # themes on or off there; only our entry has to stay.
        return all(i in now for i in wrote if _names_us(i))
    if isinstance(wrote, list):
        return isinstance(now, list) and len(wrote) == len(now) and all(map(_same, wrote, now))
    return wrote == now


def _names_us_anywhere(snap) -> bool:
    if isinstance(snap, dict):
        return any(_names_us_anywhere(v) for v in snap.values())
    if isinstance(snap, list):
        return any(_names_us_anywhere(v) for v in snap)
    if isinstance(snap, bool):
        return snap
    return _names_us(snap)


def still_ours(current: str, spec, wrote=None) -> bool:
    """Whether the keys Apply set in another app's settings file still hold our values.
    `wrote`: what Apply set (ours_written); records from before it was kept only know the
    keys, so then any of them still naming our theme is enough. A file that can't be read
    any more (the user added comments to VS Code's settings) is given the benefit of the
    doubt: nothing says our keys are gone."""
    now = _snapshot(current, spec)
    if now is None:
        return True
    if wrote is not None:
        return _same(wrote, now)
    return _names_us_anywhere(now)
