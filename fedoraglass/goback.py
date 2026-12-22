"""One Apply back, and forward again: the look applied before the last Apply.

Shared by the app (gui/backend.py) and the command line (`fedora-glass apply --back` and
`--forward`, which the Glass menu in Quick Settings runs), so the app's "Go back" and the
menu's always mean the same look, whichever of them applied last. No Qt in here.
"""

from __future__ import annotations

import time
from dataclasses import asdict, replace
from pathlib import Path

from . import settings as settings_mod
from .gui import changes as changes_mod
from .i18n import _
from .settings import Settings

# Saved the moment they are switched, never by Apply: "Remove only", and which saved look
# the watcher puts on for the light and the dark style.
SAVED_AT_ONCE = ("undo_on_remove", "look_for_light", "look_for_dark")
# Bookkeeping that follows other settings (the wallpaper match): never a change of its own.
BOOKKEEPING = ("tint_own", "accent_own", "wallpaper_match")


def at_once(s: Settings) -> dict:
    """The settings saved the moment they are switched, to carry over to another look."""
    return {k: getattr(s, k) for k in SAVED_AT_ONCE}


def effective(s: Settings, has_dash_to_panel: bool = True, *, as_used: bool = True) -> dict:
    """What a Settings really does, so a switch flipped off and on again, or a motion picked and
    then set back to its default, doesn't count as an unapplied change. "Start on the desktop"
    not chosen yet (None) is what Apply decides for this desktop."""
    d = asdict(s)
    d["targets"] = sorted(k for k, v in s.targets.items() if v != settings_mod.target_default(k))
    d["motion"] = {ev: s.motion_for(ev) for ev in settings_mod.MOTION_EVENTS}
    d["start_on_desktop"] = s.start_on_desktop_for(has_dash_to_panel)
    for k in (*SAVED_AT_ONCE, *BOOKKEEPING):
        d.pop(k, None)
    # as_used=False: against the defaults (the Reset pills), where a value that is set counts
    # also while it is not used.
    if as_used and s.login_match_lock:
        for k in changes_mod.LOGIN_OWN:      # not used while the login screen matches the lock screen
            d[k] = getattr(Settings, k)
    if as_used and not has_dash_to_panel:
        for k in changes_mod.DTP_OWN:        # Dash to Panel's: nothing uses them without it
            d[k] = getattr(Settings, k)
    return d


def keep_previous(before: Settings, before_at: float, after: Settings, step: str = "",
                  path: Path | None = None) -> bool:
    """After an Apply that went through: the look applied until then becomes the one to go
    back to. Only a look that was applied counts (not the defaults of a first start), and
    only when this Apply changed it, so applying twice doesn't lose the way back. `step` is
    "back" when this Apply was Go back: the look it replaced is then the way forward.
    True when the look was kept."""
    if before_at <= 0 or effective(before) == effective(after):
        return False
    try:
        settings_mod.save_previous(before, before_at, forward=(step == "back"), path=path)
    except OSError:
        return False        # the way back is a nicety: never a reason for Apply to fail
    return True


def step_to(previous: settings_mod.Previous, now: Settings) -> Settings:
    """The look Go back (or Go forward) applies: the kept look, with this PC's choices that
    are saved at once (removal, the day and night looks) as they are now."""
    p = previous.settings
    return replace(p, targets=dict(p.targets), **at_once(now))


def when_text(applied_at: float, now: float | None = None) -> str:
    """When a look was applied, as people say it ("today at 14:05"); "" when not known."""
    if applied_at <= 0:
        return ""
    now = time.time() if now is None else now
    t, today = time.localtime(applied_at), time.localtime(now)
    clock = time.strftime("%H:%M", t)
    if (t.tm_year, t.tm_yday) == (today.tm_year, today.tm_yday):
        return _("today at {time}").format(time=clock)
    yesterday = time.localtime(now - 86400)
    if (t.tm_year, t.tm_yday) == (yesterday.tm_year, yesterday.tm_yday):
        return _("yesterday at {time}").format(time=clock)
    day = time.strftime("%d %B" if t.tm_year == today.tm_year else "%d %B %Y", t).lstrip("0")
    return _("on {day} at {time}").format(day=day, time=clock)
