"""everglass command line.

  everglass                    open the customizer
  everglass apply [--frost 0.4] [--preset Frosted] [--only gtk4,shell]
  everglass apply --look NAME | --back | --forward   a saved look, or one Apply back (and forward)
  everglass looks           list the saved looks and the presets, the one on the desktop marked
  everglass plan            show what Apply would change, change nothing
  everglass status          list the parts and whether they are available
  everglass report          print a bug report to paste into an issue (no user name, host name or paths)
  everglass revert [PART]   restore the original look (everything, or one part)
  everglass watch           re-apply when GNOME switches dark/light, High Contrast, its accent colour or the wallpaper (run by a user service)
  everglass on-remove       restore the original look before the package manager takes the app away (run by dnf, apt or pacman)
  everglass login-screen status   whether the glass login screen is on
  sudo everglass login-screen off  turn the glass login screen off (from a text console, say)
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import asdict

from . import __version__, settings as settings_mod, wallcolour


def _engine():
    from .engine import Engine
    return Engine()


def _part_ids(eng) -> set[str]:
    """The parts this version knows, and any part an older one applied that is still on
    record (so it can still be restored on its own)."""
    from .engine import Backup, BackupUnreadable
    ids = {t.id for t in eng.targets}
    try:
        ids |= Backup(eng.env).targets_with_changes()
    except BackupUnreadable:
        pass
    return ids


def _recorded_parts(eng) -> set[str] | None:
    """The parts Everglass has changed something in, from its backup; None when that
    can't be read (the restore then speaks for itself)."""
    from .engine import Backup, BackupUnreadable
    try:
        return Backup(eng.env).targets_with_changes()
    except BackupUnreadable:
        return None


def _unknown_parts(eng, wanted: set[str]) -> bool:
    """Say so, and True, when a part id isn't one: a typo must not look like success."""
    known = _part_ids(eng)
    if not (bad := sorted(wanted - known)):
        return False
    print(f"everglass: no part called {', '.join(bad)}. The parts are: {', '.join(sorted(known))}",
          file=sys.stderr)
    return True


# `apply --json` prints one line of JSON for the program that started it: the Glass menu in
# Quick Settings (the extension's quicktoggle.js). Its exit code stays what it always was.
#   outcome  "applied": the look is on the desktop. "partly": some parts failed, the rest has
#            it (as plain `apply` says with its ✗ lines). "stopped": nothing changed, and
#            settings.json is the look before again. "refused": nothing was tried (a look that
#            isn't there, nothing to go back to, options that don't go together).
#   logout   a log out finishes the Apply (the app's results sheet asks the same, see
#            engine.glass_after_apply).
#   failed   the names of the parts that failed.
#   message  what went wrong, in plain words ("" when nothing did).
def _answer(args: argparse.Namespace, code: int, outcome: str, message: str = "", *, logout: bool = False,
          failed: list[str] | None = None) -> int:
    if message:
        print(f"everglass: {message}", file=sys.stderr)
    if getattr(args, "json", False):
        print(json.dumps({"outcome": outcome, "logout": bool(logout), "failed": failed or [], "message": message},
                         ensure_ascii=False), flush=True)
    return code


def _find_look(wanted: str):
    """(the saved look, "") by its id (its file's name without .json, which the Glass menu
    passes) or else by its name in any case (what a person types); (None, why) otherwise."""
    from . import looks
    lib = looks.Library(looks.looks_dir())
    text = wanted.strip()
    if settings_mod.is_look_id(text):
        if (look := lib.get(text)) is not None:
            return look, ""
        p = lib.folder / f"{text}.json"
        if p.is_symlink() or p.exists():
            # There, but no look: said, so it isn't taken for a typo.
            try:
                if p.is_symlink():
                    raise looks.LookError("it is a link, not a file")
                looks.read_file(p)
            except looks.LookError as e:
                return None, f"the look file {p.name} can't be used: {e}"
    if (found := lib.named(text)) and (look := lib.get(found)) is not None:
        return look, ""
    names = [x["name"] for x in lib.list()]
    shown = looks.clean_name(text) or text.encode("unicode_escape").decode()
    if not names:
        return None, f"there is no saved look called “{shown}”: you have no saved looks yet (save one in the Everglass app)."
    return None, f"there is no saved look called “{shown}”. Your saved looks: {', '.join(names)}"


def _step_problem(step: str, previous) -> str:
    """Why `apply --back` or `--forward` can't go there, or "" when it can."""
    if previous is None:
        return ("there is no earlier look to go back to: Go back is there after an Apply that changed the look."
                if step == "back" else "there is no look to go forward to.")
    if step == "back" and previous.forward:
        return "you already went back. `everglass apply --forward` puts the newer look on again."
    if step == "forward" and not previous.forward:
        return "there is no look to go forward to. `everglass apply --back` goes back to the look before your last Apply."
    return ""


def cmd_apply(args: argparse.Namespace) -> int:
    import copy
    step = "back" if args.back else "forward" if args.forward else ""
    if (args.look is not None or step) and (args.only is not None or args.preset or args.frost is not None
                                             or args.scheme):
        return _answer(args, 2, "refused", "--look, --back and --forward apply a whole look: "
                                         "they don't go with --only, --preset, --frost or --scheme.")
    look = None
    if args.look is not None:
        look, why = _find_look(args.look)
        if look is None:
            return _answer(args, 2, "refused", why)
    previous = settings_mod.load_previous() if step else None
    if step and (why := _step_problem(step, previous)):
        return _answer(args, 2, "refused", why)
    s, problem, usable = settings_mod.load_checked()
    if problem:
        # Said, not applied in silence: a damaged file means the last good copy or the defaults.
        print(f"everglass: {problem}" + ("" if usable else " Applying the defaults."), file=sys.stderr)
    # The look on the desktop until now: the way back once this Apply is through, and what
    # settings.json holds again should it stop. Only a look that was applied counts.
    before = copy.deepcopy(s)
    before_at = settings_mod.applied_at() if usable else 0.0
    eng = _engine()
    if look is not None:
        from . import cursors, looks
        s = looks.use_look(s, look["settings"], lambda style: cursors.theme_dir(eng.env, style) is not None)
    elif previous is not None:
        from . import goback
        s = goback.step_to(previous, s)
    if args.preset:
        s = settings_mod.apply_preset(s, args.preset)
    if args.frost is not None:
        s.frost = args.frost
    if args.scheme:
        s.scheme = args.scheme
    s = s.normalized()
    only = {x.strip() for x in args.only.split(",") if x.strip()} if args.only is not None else None
    if only is not None and (not only or _unknown_parts(eng, only)):
        if not only:
            print("everglass: --only needs at least one part", file=sys.stderr)
        return _answer(args, 2, "refused")
    raw_before: bytes | None | bool = False
    if only is None:
        # Only an Apply of everything makes these the settings of the look: saved after
        # `--only gtk4 --frost 0.9`, the other parts would take 0.9 at the next dark/light
        # switch without anyone applying it to them.
        # Saved first, as the app does: a settings folder that can't be written stops here,
        # before the desktop changes. Saved after, the desktop had the new look while
        # settings.json kept the old one, which the watcher puts back at the next switch.
        try:
            raw_before = settings_mod.read_raw()
        except OSError:
            raw_before = False
        try:
            settings_mod.save(s)
        except OSError as e:
            return _answer(args, 1, "stopped", f"could not save the settings ({e}). Nothing was changed.")
    stopped = ""
    try:
        results = eng.apply(s, only=only)
    except Exception as e:  # noqa: BLE001 (said, and the look before put back, as the app does)
        results, stopped = [], f"Apply stopped: {e}. Nothing was changed."
    if not stopped and len(results) == 1 and results[0].target in ("apply", "backup") \
            and results[0].status == "failed":
        stopped = results[0].message or "Apply stopped. Nothing was changed."     # refused before any part
    if stopped and only is None:
        # Nothing changed on the desktop: settings.json goes back to the look it shows, which
        # the watcher applies again at every switch between dark and light. Not a save that
        # moves .bak, and it keeps the time that look was applied (as the app does).
        try:
            if usable:
                settings_mod.save(before, backup=False, applied_at=before_at)
            elif raw_before is not False:
                settings_mod.put_back(raw_before, applied_at=before_at)
        except OSError:
            pass
    width = max((len(r.name) for r in results), default=0)
    failed = []
    if not getattr(args, "json", False):
        for r in results:
            mark = {"applied": "✓", "info": "i", "reverted": "↺", "skipped": "–", "failed": "✗"}[r.status]
            line = f"{mark} {r.name.ljust(width)}  {r.status}"
            if r.message:
                line += f": {r.message}"
            print(line)
    failed = [r.name for r in results if r.status == "failed"]
    if stopped:
        return _answer(args, 1, "stopped", stopped, failed=failed)
    logout = False
    if only is None:
        from . import goback
        goback.keep_previous(before, before_at, s, step)
        if getattr(args, "json", False):
            from .engine import glass_after_apply
            logout = glass_after_apply(eng, s.target_enabled("glass"))[1]
    if failed:
        return _answer(args, 1, "partly", f"{len(failed)} part(s) failed: {', '.join(failed)}", logout=logout,
                     failed=failed)
    return _answer(args, 0, "applied", logout=logout)


def _preset_label(name: str) -> str:
    """A preset's name as the app's Home shows it (Theme.presetLabel)."""
    from .i18n import _, pgettext
    return {"Liquid": _("Liquid"), "Clear": pgettext("preset", "Clear"), "Balanced": _("Balanced"),
            "Frosted": _("Frosted"), "Solid": _("Solid")}.get(name, name)


def looks_now() -> dict:
    """The saved looks and the presets, with the one on the desktop marked as the app's Home
    marks its tiles, and where Go back (or Go forward) leads: what `everglass looks
    --json` prints for the Glass menu in Quick Settings. Labels and times are in the
    session's language, as the app says them."""
    from . import cursors, goback, looks
    from .engine import restored_path
    from .env import Env
    env = Env()
    s, _problem, usable = settings_mod.load_checked(fix=False)
    # Only a look that is on the desktop gets the mark: not the defaults before a first Apply,
    # nor a look Restore original took away.
    applied = usable and settings_mod.applied_at() > 0 and not restored_path(env).exists()
    installed: dict[str, bool] = {}

    def has_cursor(style: str) -> bool:
        if style not in installed:
            installed[style] = cursors.theme_dir(env, style) is not None
        return installed[style]

    saved = looks.Library(looks.looks_dir()).list()
    look_id = looks.active_look(saved, s, has_cursor) if applied else ""
    preset = settings_mod.preset_of(s) if applied else ""
    step = None
    p = settings_mod.load_previous() if applied else None
    if p is not None:
        to_id = looks.active_look(saved, p.settings, has_cursor)
        to = next((x["name"] for x in saved if x["id"] == to_id), "") or \
            (_preset_label(name) if (name := settings_mod.preset_of(p.settings)) else "")
        step = {"kind": "forward" if p.forward else "back", "to": to, "when": goback.when_text(p.applied_at)}
    return {"version": 1, "applied": applied,
            "looks": [{"id": x["id"], "name": x["name"], "current": x["id"] == look_id} for x in saved],
            "presets": [{"id": name, "name": _preset_label(name), "current": name == preset}
                        for name in settings_mod.PRESETS],
            "step": step}


def cmd_looks(args: argparse.Namespace) -> int:
    now = looks_now()
    if args.json:
        print(json.dumps(now, ensure_ascii=False))
        return 0
    print("Your saved looks (✓ is on the desktop now): `everglass apply --look NAME`")
    if not now["looks"]:
        print("  none yet: save one in the Everglass app")
    width = max((len(x["name"]) for x in now["looks"]), default=0)
    for x in now["looks"]:
        print(f"  {'✓' if x['current'] else ' '} {x['name'].ljust(width)}  ({x['id']})")
    print("Presets: `everglass apply --preset NAME`")
    for x in now["presets"]:
        print(f"  {'✓' if x['current'] else ' '} {x['id']}")
    if (st := now["step"]) is not None:
        where = " ".join(w for w in (st["to"], st["when"] and f"({st['when']})") if w)
        print(f"Go {st['kind']}: `everglass apply --{st['kind']}`" + (f" puts {where} on again" if where else ""))
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    # Commands that only look move and write nothing, not even a damaged settings file.
    eng = _engine()
    for tid, actions in eng.plan(settings_mod.load(fix=False)).items():
        print(f"[{tid}]")
        touched: set[tuple] = set()
        for a in actions:
            print(f"  {_plan_line(eng.env, a, touched)}")
    return 0


def _plan_line(env, a, touched: set[tuple]) -> str:
    """One step of `everglass plan`, said as Apply would take it: a file, setting or list that
    already holds what Apply would put there is left alone (write_if_changed), and a file
    behind a link in an app's own folder is not written at all. Read only, through the
    same reader as Apply. Each step on its own: when Apply skips a whole part for such a
    link (or a linked config folder), the part's other files still show here."""
    from .engine import PLAIN, parse_strv
    from .safefs import Box, LinkInside, box_root
    from .targets.base import GReset, GSet, ListEdit, WriteFile
    if isinstance(a, WriteFile):
        root = box_root(a.path, env.home)
        fs = PLAIN if root is None else Box(root, env.home)
        if fs is not PLAIN:
            try:
                fs.lstat(a.path)
            except LinkInside as e:
                return f"{a.path}: {e}"
            except OSError:
                pass            # anything else in the way: Apply's write says what
        data = a.content.encode() if isinstance(a.content, str) else a.content
        if fs.same_file(a.path, data, fs.kept_mode(a.path, a.mode)):
            return f"unchanged {a.path}"
    elif isinstance(a, (GSet, GReset)):
        key = (a.schema, a.path, a.key)
        # A key set twice (User Themes is bounced to read a new theme file) changes either way.
        again = key in touched
        touched.add(key)
        if isinstance(a, GSet) and not again and a.key in env.gsettings_keys(a.schema, a.path) \
                and _same_setting(env.gsettings_get(a.schema, a.key, a.path), a.value):
            where = f"{a.schema}:{a.path}" if a.path else a.schema
            return f"unchanged {where} {a.key}"
    elif isinstance(a, ListEdit) and a.key in env.gsettings_keys(a.schema, a.path):
        # Already on the list (or already off it): the list stays as it is.
        items = parse_strv(env.gsettings_get(a.schema, a.key, a.path))
        if all(i in items for i in a.add) and not any(i in items for i in a.remove):
            where = f"{a.schema}:{a.path}" if a.path else a.schema
            return f"unchanged {where} {a.key}"
    return a.describe()


def _same_setting(now: str | None, want: str) -> bool:
    """Whether a setting that reads `now` already holds `want` (both GVariant text): the same
    text, or the same value written another way (0.301 reads back as 0.30099999999999999)."""
    if now is None or now == want:
        return now is not None
    try:
        import gi
        gi.require_version("GLib", "2.0")
        from gi.repository import GLib
        held = GLib.Variant.parse(None, now, None, None)
        return bool(held.equal(GLib.Variant.parse(held.get_type(), want, None, None)))
    except Exception:       # no GLib here, or not GVariant text: said as a change, as before
        return False


def cmd_status(args: argparse.Namespace) -> int:
    eng = _engine()
    s = settings_mod.load(fix=False)
    print("The first column is your own switch for each part in Everglass, on or off; "
          "the rest says whether this PC can use it.")
    for t in eng.targets:
        d = t.detect(eng.env)
        state = "on " if s.target_enabled(t.id) else "off"
        avail = "available" if d.available else f"not available ({d.detail})"
        print(f"{state}  {t.id:<16} {t.name}: {avail}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from . import report
    print(report.build(), end="")
    return 0


def cmd_revert(args: argparse.Namespace) -> int:
    eng = _engine()
    if args.target is not None and _unknown_parts(eng, {args.target}):
        return 2
    changed = _recorded_parts(eng)
    problems = eng.revert(args.target)
    for p in problems:
        print(f"✗ {p}", file=sys.stderr)
    if not problems:
        if args.target is None:
            print("Original look restored." if changed is None or changed else
                  "Nothing to restore: Everglass has not changed anything.")
        elif changed is None or args.target in changed:
            print(f"Restored {args.target}.")
        else:
            print(f"Nothing to restore for {args.target}: Everglass has not changed it.")
    return 1 if problems else 0


class _NoControl:
    """A text stream that passes on no terminal control characters (lines and tabs stay)."""
    # Lone surrogates too: under surrogateescape (no UTF-8 locale) one is written as the raw
    # byte it stands for, and 0x80-0x9f are control characters on an 8-bit terminal.
    _CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]")

    def __init__(self, out):
        self._out = out

    def write(self, text: str) -> int:
        return self._out.write(self._CONTROL.sub("?", text))

    def writelines(self, lines) -> None:
        for line in lines:
            self.write(line)

    def __getattr__(self, name):
        return getattr(self._out, name)


def cmd_on_remove(args: argparse.Namespace) -> int:
    """Run by `dnf remove everglass`, as each person with a look applied (never as root),
    before the app's files go: Restore original, unless they turned that off in the app.
    It reads the settings and changes none of them: a damaged file stays where it is.
    What it says goes to root's terminal (undo-for-users.sh), and a problem can quote this
    person's own files (a name in their backup's manifest): never as control sequences."""
    out, err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _NoControl(out), _NoControl(err)
    try:
        return _on_remove()
    except Exception:  # noqa: BLE001 - told here, while control characters are still taken out
        traceback.print_exc()
        return 1
    finally:
        sys.stdout, sys.stderr = out, err


def _on_remove() -> int:
    s = settings_mod.load(fix=False)
    if not s.undo_on_remove:
        print("Everglass: your look stays as it is (you turned off undo on removal).")
        return 0
    eng = _engine()
    if not eng.is_applied():
        return 0
    problems = eng.revert()
    for p in problems:
        print(f"Everglass: could not restore {p}")
    if problems:
        print("Everglass: the rest of your original look is back. The backup of what could not "
              "be restored is kept in ~/.local/state/liquid-glass.")
        return 1
    print("Everglass: your original look is back. Log out and back in to finish.")
    return 0


def _take_all(q: queue.Queue) -> set:
    """Wait for one item, then take every other one already waiting, so a quick
    run of switches makes one apply instead of one each."""
    got = {q.get()}
    while True:
        try:
            got.add(q.get_nowait())
        except queue.Empty:
            return got


def _settle_wallpaper(q: queue.Queue, got: set, settle_s: float | None = None, max_s: float | None = None,
                      clock=time.monotonic) -> set:
    """A wallpaper change: wait until the wallpaper keys have been quiet for settle_s (but
    no longer than max_s in all), taking whatever else comes meanwhile, so a wallpaper app
    that writes them again and again makes one look at the picture."""
    settle_s = WALLPAPER_SETTLE_S if settle_s is None else settle_s
    max_s = WALLPAPER_SETTLE_MAX_S if max_s is None else max_s
    start = clock()
    quiet_at = start + settle_s
    while True:
        left = min(quiet_at, start + max_s) - clock()
        if left <= 0:
            return got
        try:
            item = q.get(timeout=left)
        except queue.Empty:
            return got
        got.add(item)
        if item is None:
            return got          # a monitor ended: the loop stops the watcher
        if item == WALLPAPER:
            quiet_at = clock() + settle_s


_said: set[str] = set()


def _say_once(line: str, key: str | None = None) -> None:
    """The watcher runs all session: a problem it keeps meeting goes in the log once
    (`key`: lines that word the same problem differently count as one)."""
    if (key or line) not in _said:
        _said.add(key or line)
        print(line, file=sys.stderr)


def _auto_settings():
    """The user's settings for an Apply nobody asked for (the watcher, the upgrade step), or
    None when there is no good settings file to go on: a damaged one stands in as the
    defaults, and applying those would replace the user's look with them."""
    s, problem, usable = settings_mod.load_checked()
    if not usable:
        _say_once(f"everglass watch: not applying anything by itself: {problem}", key="settings")
        return None
    _said.discard("settings")      # good again: a later problem is worth a line of its own
    return s


def _guarded(what: str, fn, *args, **kwargs):
    """Run one step of the watcher; a failure is logged (once) and the watcher goes on.
    Ending it would only have its user service start it again every few seconds, failing
    the same way each time."""
    try:
        return fn(*args, **kwargs)
    except Exception as e:  # noqa: BLE001 - any failure of one step, never the whole watcher
        _say_once(f"everglass watch: {what} failed: {type(e).__name__}: {e}")
        return None


def finish_pending(eng, wait_s: float = 120.0, step_s: float = 0.5, sleep=time.sleep) -> bool:
    """At login, finish the Shell parts an Apply left waiting for the glass extension
    (see engine.WAITING). GNOME starts extensions a little after the session, so wait
    for ours to run. Returns True when there was nothing left to do or it finished."""
    from .engine import read_pending
    if not read_pending() or not eng.look_on():
        return True
    if (s := _auto_settings()) is None:
        return False
    waited = 0.0
    while not eng.glass_running(s):
        if (why := _glass_waits_for_login(eng)):
            # No point waiting: it won't change before the next login.
            _say_once(f"everglass watch: {why}; Shell parts still wait")
            return False
        if waited >= wait_s:
            _say_once("everglass watch: the glass extension isn't running; Shell parts still wait")
            return False
        sleep(step_s)
        waited += step_s
    # The settings as they are now: the user may have pressed Apply in the app while this
    # waited for the glass (up to two minutes), and the look read before would undo that.
    if (s := _auto_settings()) is None:
        return False
    eng.apply(s, only=read_pending() | {"glass"}, if_applied=True)   # glass too: it hands blur over from Blur my Shell
    return not read_pending()


def _glass_waits_for_login(eng) -> str:
    """Why the glass extension won't start running this version by itself now (it only
    changes at the next login, or with the user's help), or ""."""
    env = getattr(eng, "env", None)
    if env is None:
        return ""
    from .render import glass as rg
    from .targets.shell import glass_state
    st = glass_state(env)
    if st.kind == "not-started" and env.extension_path(rg.UUID) is not None and not env.extension_on(rg.UUID):
        # Apply puts the glass on GNOME's list of switched-on extensions with its files, so
        # one that is there but not on it was switched off in the Extensions app: GNOME won't
        # start it at this login or any other until the user switches it on again.
        return "the glass extension is switched off in GNOME's Extensions"
    return {"old": f"GNOME runs the glass of Everglass {st.version} until the next login",
            "off": "extensions are switched off in GNOME",
            "out-of-date": "GNOME says the glass extension doesn't support this GNOME version",
            "error": f"the glass extension failed to start ({st.error or 'no details'})"}.get(st.kind, "")


def installed_glass_version(eng) -> str | None:
    """The version of the glass extension Apply last installed for this user, or None."""
    import json
    from .render import glass as rg
    env = getattr(eng, "env", None)
    if env is None:
        return None
    meta = env.data / "gnome-shell/extensions" / rg.UUID / "metadata.json"
    try:
        if meta.is_symlink() or meta.stat().st_size > 64 * 1024:
            return None
        v = json.loads(meta.read_text(encoding="utf-8")).get("version-name")
    except (OSError, ValueError, AttributeError):
        return None
    return v if isinstance(v, str) else None


def glass_files_current(eng) -> bool:
    """Whether every file of this version's glass extension is in the home folder as this
    version ships it. The version in metadata.json alone can't say: an Apply from a process
    still running the older version (a watcher started before the update) writes the new
    metadata.json with the older version's list of files, so a file only the new version
    has (gcsweep.js in 1.7.2) is missing, and GNOME stops the glass at the next login."""
    from .render import glass as rg
    env = getattr(eng, "env", None)
    if env is None:
        return False
    d = env.data / "gnome-shell/extensions" / rg.UUID
    try:
        for name, text in rg.extension_files().items():
            p = d / name
            if p.is_symlink() or p.read_bytes() != text.encode():
                return False
    except OSError:
        return False
    return True


def update_after_upgrade(eng) -> bool:
    """After `dnf upgrade` the app is new but the look this user applied (the glass
    extension in their home folder, the theme files) is still the old version's. Apply
    it again with the user's own saved settings, the parts they applied and no others.
    Nothing happens after Restore original, or when the versions already match.
    The watcher runs this at login and again a minute after an upgrade, while GNOME still
    runs the old glass extension (it only loads new code at the next login): then the
    Shell parts, which need the new glass behind them, wait for that login (see
    GlassEffects.running and finish_pending). Returns True when it applied."""
    if not eng.look_on():
        return False
    stamped = None
    if getattr(eng, "env", None) is not None:
        from .engine import read_applied_version
        stamped = read_applied_version(eng.env)
    if stamped == __version__:
        # An Apply of every part by this version already ran (Engine._stamp), even if the
        # glass part failed in it twice: applying all again at every login would not help.
        return False
    had = installed_glass_version(eng)
    if had is None or had == __version__:
        # The glass part is off, so there is no extension to ask, or the step before login
        # (update_glass_before_login) already brought the extension up to this version:
        # the other parts still need the new version's look (1.5.2 never updated them),
        # and the stamp says which version they have.
        had = stamped
        if had is None and getattr(eng, "env", None) is not None:
            # The look is on but no Apply of every part ever stamped it (the only one had a
            # part that failed): the other parts may be older, so one update Apply runs. It
            # stamps the version or notes its failures, so the next login leaves it alone.
            from .engine import read_failed_version
            noted = read_failed_version(eng.env)
            had = noted if noted and noted != __version__ else "older"
    if had is None or had == __version__:
        return False
    if (s := _auto_settings()) is None:
        return False
    print(f"everglass watch: updating the applied look from {had} to {__version__}", file=sys.stderr)
    eng.apply(s, if_applied=True, applied_only=True)
    return True


def update_glass_before_login(eng) -> bool:
    """Run before GNOME Shell starts (the fedora-glass-before-login user service). An update
    installed while nobody was logged in (GNOME Software's "Restart & Update", dnf
    offline-upgrade, an update just before a restart) leaves the older glass extension in
    the home folder, and GNOME Shell loads it at this login: the new glass would only run
    after yet another restart. So the glass part alone is brought up to this version here,
    with the user's own saved settings, before the Shell reads it. Files and GNOME settings
    only: the Shell isn't there to ask, and the other parts follow from the watcher once the
    session runs (update_after_upgrade). Nothing happens after Restore original, when the
    glass part is off or not applied, or when the versions already match."""
    if not eng.look_on():
        return False
    from .engine import Backup, BackupUnreadable
    try:
        if "glass" not in Backup(eng.env).targets_with_changes():
            return False
    except BackupUnreadable:
        return False
    had = installed_glass_version(eng)
    if had is None or (had == __version__ and glass_files_current(eng)):
        return False
    if (s := _auto_settings()) is None or not s.target_enabled("glass"):
        return False
    if had == __version__:
        print(f"everglass: the glass extension {had} is missing files or has older ones; "
              "putting them in before GNOME Shell starts", file=sys.stderr)
    else:
        print(f"everglass: bringing the glass from {had} up to {__version__} before GNOME Shell starts", file=sys.stderr)
    eng.apply(s, only={"glass"}, if_applied=True, applied_only=True)
    return installed_glass_version(eng) == __version__ and glass_files_current(eng)


def cmd_before_login(args: argparse.Namespace) -> int:
    """`everglass before-login`: see update_glass_before_login. Never fails the login."""
    if _copy_in_charge():
        return 0
    _guarded("taking an old source install out of the way", drop_source_install)
    _guarded("updating the glass before login", lambda: update_glass_before_login(_engine()))
    return 0


def _copy_in_charge() -> bool:
    """A copy installed next to the package on purpose (`./install.sh --alongside-package`)
    runs the desktop: its own watcher keeps its own glass up to date. This step always runs
    as the package, and would put the package's glass back over the copy's at every login.
    Only while that copy's command and watcher are really in place (leftovers.in_charge):
    a mark left behind without them must not switch this step off."""
    from . import leftovers
    from .env import Env
    try:
        return leftovers.from_package() and leftovers.in_charge(Env())
    except Exception:  # noqa: BLE001 (never a reason to hold up the login)
        return False


def drop_source_install() -> list[str]:
    """After a switch from a source install (install.sh) to the package, the old copy's menu
    entry, command and watcher in the home folder win over the package's: the old app kept
    running, and updates never reached it. The app's banner offering the clean-up could not
    show either, as only the package's app has it. This step always runs as the package, at
    every login, so it takes those files away: only install.sh's own launcher, menu entry and
    unit (see leftovers.py), nothing else, and not the old copy's folder. Returns what went."""
    from . import leftovers
    from .env import Env
    if not leftovers.from_package():
        return []
    env = Env()
    found = leftovers.find(env)
    if not found:
        return []
    for problem in leftovers.clean_up(env, restart=False):
        print(f"everglass: could not remove {problem}", file=sys.stderr)
    gone = [str(p) for p in found if not os.path.lexists(p)]
    if gone:
        print("everglass: an old source install was in the way of the package; removed "
              + ", ".join(gone), file=sys.stderr)
    return gone


def disk_version() -> str | None:
    """The app version on disk now; after `dnf upgrade` it differs from the running one."""
    from .engine import disk_version as on_disk
    return on_disk()


TICK = "tick"
UPGRADE_POLL_S = 60.0
# After the first try at login, the Shell parts that wait for the glass are looked at again
# at each wake-up for this long: on a slow login GNOME starts the extensions late.
PENDING_RETRY_S = 30 * 60.0
# A run of switches this close together makes one Apply.
SETTLE_MS = 150
# Quiet for this long, the watcher rests in little memory until something happens (watchrest.py).
REST_AFTER_S = 15

# A new wallpaper is taken once its keys have been quiet this long: a wallpaper app that
# writes them again and again makes one look at the picture, not one Apply each.
WALLPAPER_SETTLE_S = 2.0
# ... but a wallpaper app that never stops writing still gets looked at this often.
WALLPAPER_SETTLE_MAX_S = 10.0
# A slideshow wallpaper (GNOME changes its picture itself, the keys stay the same): the next
# picture is looked at within a minute of GNOME showing it (at poll), but never sooner than
# this after the last one. Each new colour is an Apply, which every open app restyles for.
SLIDE_MIN_S = 10 * 60.0

SCHEME, CONTRAST, ACCENT, WALLPAPER, GLASS_SWITCH = 0, 1, 2, 3, 4
# The glass switched off or on again in GNOME (menuglass.lens_switched_off): app menus are solid
# without our lens behind them, so GTK 4's style file is written again.
GLASS_SWITCH_KEYS = (("org.gnome.shell", "disabled-extensions"), ("org.gnome.shell", "disable-user-extensions"))
WATCH_KEYS = (("org.gnome.desktop.interface", "color-scheme"), ("org.gnome.desktop.a11y.interface", "high-contrast"))
ACCENT_KEY = ("org.gnome.desktop.interface", "accent-color")
# GNOME's two wallpapers: picture-uri (light style) and picture-uri-dark (GNOME 42 and later).
WALLPAPER_KEYS = (("org.gnome.desktop.background", "picture-uri"), ("org.gnome.desktop.background", "picture-uri-dark"))


def _has_accent_key() -> bool:
    """GNOME 47 and later have an accent colour. On an older one `gsettings monitor` for it
    would end at once, and take the watcher with it."""
    from .env import Env
    try:
        return ACCENT_KEY[1] in Env().gsettings_keys(ACCENT_KEY[0])
    except Exception:
        return False


def _wallpaper_keys() -> tuple[tuple[str, str], ...]:
    """The wallpaper keys this GNOME has (an older one has no picture-uri-dark): a
    `gsettings monitor` of a missing key would end at once, and take the watcher with it."""
    from .env import Env
    try:
        have = Env().gsettings_keys(WALLPAPER_KEYS[0][0])
    except Exception:
        return ()
    return tuple(k for k in WALLPAPER_KEYS if k[1] in have)


class Watcher:
    """What `everglass watch` does, whatever tells it about a change (GSettings signals,
    or `gsettings monitor` where there is no PyGObject)."""

    def __init__(self, eng, clock=time.monotonic):
        self.eng = eng
        self.only = {t.id for t in eng.targets if t.scheme_dependent}
        self.clock = clock
        self.pending_left = True
        self.pending_until = clock() + PENDING_RETRY_S
        # How the wallpaper's picture is decoded: GdkPixbuf, never Qt (see wallcolour.py).
        self.read_pixels = None
        # A slideshow's next picture: when to look at the wallpaper again (wall clock, as GNOME
        # times the slides), or None.
        self.wall_clock = time.time
        self.slide_at: float | None = None
        # The same moment by this process's own clock, which a clock set back (a dual-boot
        # PC put right after login, a time set by hand) doesn't move back.
        self.slide_mono: float | None = None
        self._settings_stamp = self._stamp()
        # Whether the glass was switched off in GNOME, as last seen (see glass_switched).
        self._lens_off: bool | None = None

    def rest_state(self) -> dict | None:
        """What to remember while resting (watchrest.py), or None while there is something to
        do by the minute: the Shell parts still wait for the glass at a slow login."""
        if self.pending_left and self.clock() < self.pending_until:
            return None
        return {"settings": str(settings_mod.settings_path()),
                "stamp": list(self._settings_stamp) if self._settings_stamp else None,
                "slide_at": self.slide_at, "slide_mono": self.slide_mono, "lens_off": self._lens_off}

    def resume(self, state: dict) -> None:
        """Carry on after a rest, in place of start(): nothing was missed (see watchrest.py)."""
        stamp = state.get("stamp")
        self._settings_stamp = tuple(stamp) if stamp else None
        self.slide_at, self.slide_mono = state.get("slide_at"), state.get("slide_mono")
        self._lens_off = state.get("lens_off")
        self.pending_left = False

    def start(self) -> None:
        """At login: take the look for the style GNOME shows now, bring the look up to this
        version, and finish the waiting Shell parts. The style first: with day and night looks
        a switch missed while logged out applies the other look whole (and stamps this
        version), so the upgrade step has nothing left to do, instead of first putting the
        look of the style GNOME no longer shows on every part. And it is not held up by the
        wait for the glass extension."""
        _guarded("taking the look for this style", self.catch_up)
        # A new wallpaper while nobody listened (logged out, the minute after an update, a
        # restart of this service): its colours too. Nothing happens for the same picture.
        _guarded("taking the wallpaper's colours", self.changed, {WALLPAPER}, retry=False)
        _guarded("updating the look after an upgrade", update_after_upgrade, self.eng)
        self.pending_left = _guarded("finishing the Shell parts", finish_pending, self.eng) is not True
        self.pending_until = self.clock() + PENDING_RETRY_S
        # Switched off or on while nobody listened: the app menus follow.
        _guarded("following the glass switch", self.glass_switched)

    def glass_switched(self) -> None:
        """The glass was switched off in GNOME, or on again (GLASS_SWITCH): GTK 4's style file
        is written again, with see-through app menus only where our lens comes behind them. Apps
        started after this take it (GTK reads the file once). Only on a real switch: GNOME
        rewrites its lists of extensions at other times too. The first look (at login) only takes
        out see-through menus left in the file while the glass was switched off unheard."""
        from . import menuglass
        env = self._env()
        off = menuglass.lens_switched_off(env)
        was, self._lens_off = self._lens_off, off
        if was is None:
            try:
                written = (env.config / "gtk-4.0" / "gtk.css").read_text(encoding="utf-8", errors="replace")
            except OSError:
                return
            if not (off and menuglass.import_line() in written):
                return      # nothing see-through without the lens (the other way, Apply puts it back)
        elif off == was:
            return
        if (s := _auto_settings()) is None or not _guarded("checking the look", self.eng.look_on):
            return
        _guarded("Apply", self.eng.apply, s, only={"gtk4"}, if_applied=True, applied_only=True)

    def catch_up(self) -> None:
        """GNOME's dark/light style may have changed while nobody listened (a login, the
        restart after an upgrade): then the desktop still shows the other style's look.
        Switch as a live switch would, but only when GNOME really shows another style than
        the one noted at the last Apply or switch. In the same style there is nothing to
        catch up on, whichever look the user applied in it: no write, no Apply. With no
        note yet (the first login with this version) the style GNOME shows now is noted."""
        s = _auto_settings()
        if s is None or s.scheme != "auto":
            return
        from .engine import note_applied_style, read_applied_style
        env = self._env()
        was = read_applied_style(env)
        if was is None:
            # Not after Restore original: nothing of ours is written then.
            if _guarded("checking the look", self.eng.look_on):
                note_applied_style(env)
        elif was != env.prefers_dark():
            self.changed({SCHEME})

    def retry_pending(self) -> None:
        """At a later wake-up, for a while: the glass may run by now (a slow login)."""
        if self.pending_left and self.clock() < self.pending_until:
            self.pending_left = _guarded("finishing the Shell parts", finish_pending, self.eng,
                                         wait_s=0.0) is not True

    def changed(self, got: set, _tries: int = 2, retry: bool = True) -> None:
        """GNOME switched dark/light (SCHEME), High Contrast (CONTRAST), its accent (ACCENT)
        or the wallpaper (WALLPAPER, once settled). `retry`: also look at the Shell parts
        still waiting for the glass (not at login, where start() does that itself)."""
        from .engine import runs_installed_version
        if GLASS_SWITCH in got:
            got = got - {GLASS_SWITCH}
            if runs_installed_version():
                _guarded("following the glass switch", self.glass_switched)
            if not got:
                return
        if not runs_installed_version():
            # An update is on disk and this process still runs the older version (poll
            # starts the new one within a minute). Its Apply is refused, so nothing is saved
            # or noted either: noting the style here would tell the new watcher's catch-up
            # that this style's look is on, when the desktop still shows the other one.
            return
        if retry:
            self.retry_pending()
        # What this looks at (a save after it shows as a change at the next poll).
        self._settings_stamp = self._stamp()
        if (s := _auto_settings()) is None:
            return
        scheme = SCHEME in got and s.scheme == "auto"
        contrast = CONTRAST in got
        accent = ACCENT in got and getattr(s, "accent", "") == "system"
        # A new picture, or a dark/light switch that shows the other one (GNOME shows the
        # picture of its own style, whatever the look's Style says).
        wall = (WALLPAPER in got or SCHEME in got) and wallcolour.follows(s)
        if not (scheme or contrast or accent or wall):
            return
        # After Restore original, stay out of the way.
        if not _guarded("checking the look", self.eng.look_on):
            return
        # Day and night looks: the user picked a saved look for the style GNOME shows now.
        looked = _guarded("taking the look for this style", self.day_night, s) if scheme else None
        new = looked
        if looked is not None:
            wall = wallcolour.follows(looked)
        was = new or s
        taken = None
        if wall:
            if looked is not None:
                # A look just switched in has the colours of the picture it was saved with, even
                # when that is the picture noted here: match them to the picture shown now.
                was = wallcolour.unmatched(was)
            taken = _guarded("taking the wallpaper's colours", self.rematch, was)
        if wall and taken is not None:
            if (taken.tint, taken.accent) != (was.tint, was.accent):
                accent = True       # a new tint or accent is in every part
            new = taken
        elif wall and looked is not None:
            # The picture shown now couldn't be read (or there is none): the look keeps the
            # colours it was saved with, but not the note of the picture they came from, which
            # would say they are this picture's and stop the next try (and the app's note).
            new = was
        if new is not None:
            if _auto_settings() != s:
                # settings.json changed while the picture was read or the look was picked:
                # the user pressed Apply in the app meanwhile. Saved now, the look worked out
                # from the settings before it would undo that Apply (and be applied over it),
                # so start again from the settings as they are now.
                if _tries:
                    self.changed(got, _tries - 1, retry=False)
                return
            what = "saving the look for this style" if looked is not None else "saving the wallpaper's colours"
            # With nothing to apply after it (the new picture gave the colours the look has,
            # or none), this save only notes the picture: the look keeps the time it was applied.
            kept = None if scheme or contrast or accent else settings_mod.applied_at()
            if _guarded(what, self._save, new, kept) is None:
                return      # not saved: applying a look settings.json doesn't hold would be lost
            s = new
        elif wall and _auto_settings() != s:
            # settings.json changed while the picture was read (the helper can take a while):
            # the user pressed Apply in the app, and the look read before would undo it.
            if _tries:
                self.changed(got, _tries - 1, retry=False)
            return
        if scheme or contrast or accent:
            # Another look changes every part, not only the ones that follow dark and light.
            done = _guarded("Apply", self.eng.apply, s, only=None if contrast or accent or looked is not None else self.only,
                            if_applied=True, applied_only=True)
            if done is None and scheme:
                return      # the Apply broke off: not noted, the next login's catch-up tries again
        if scheme:
            if not runs_installed_version():
                # The update landed while this switch was handled, so its Apply was refused:
                # not noted, the new watcher's catch-up puts this style's look on.
                return
            # The look now on is this style's: the next login has nothing to catch up on.
            from .engine import note_applied_style
            note_applied_style(self._env())

    def _env(self):
        env = getattr(self.eng, "env", None)
        if env is None:
            from .env import Env
            env = Env()
        return env

    def day_night(self, s):
        """The saved look picked for the style GNOME shows now, on the user's settings (as
        picking its tile in the app and pressing Apply would), or None: none picked, Style
        doesn't follow GNOME, the look is gone or unreadable, or it is the look already."""
        from . import cursors, looks
        env = self._env()
        new = looks.day_night(s, env.prefers_dark(), looks.Library(looks.looks_dir()),
                              lambda style: cursors.theme_dir(env, style) is not None)
        if new is None or asdict(new.normalized()) == asdict(s.normalized()):
            return None
        return new

    def rematch(self, s):
        """The look with the colours of the wallpaper GNOME shows now, or None when nothing
        changes (see wallcolour.rematch)."""
        read = self.read_pixels
        if read is None:
            if not wallcolour.can_read_pictures():
                _say_once("everglass watch: GdkPixbuf isn't installed, so the colour follows a new "
                          "wallpaper only when you press Apply in the app", key="pixbuf")
                return None
            read = wallcolour.pixbuf_pixels_apart   # the picture's memory goes with the helper
        env = self._env()
        # The picture GNOME shows: it picks picture-uri-dark by its own style, also when the
        # look's Style is a fixed Dark or Light (Apply doesn't change GNOME's style).
        dark = env.prefers_dark()
        path = wallcolour.wallpaper_path(env, dark)
        self.plan_slide(path)
        return wallcolour.rematch(s, path, dark, read)

    def plan_slide(self, path: str) -> None:
        """A slideshow: when to look at it again, for its next picture (see SLIDE_MIN_S).
        Planned before its picture is read, so a slide that changes meanwhile is not missed."""
        self.slide_at = self.slide_mono = None
        if path.lower().endswith(".xml"):
            now = self.wall_clock()
            _shown, left = wallcolour.slideshow_now(path, now)
            if left is not None:
                wait = max(left + 1.0, SLIDE_MIN_S)
                self.slide_at, self.slide_mono = now + wait, self.clock() + wait

    @staticmethod
    def _save(s, applied_at: float | None = None) -> bool:
        """Into settings.json, as the app saves a look it applies; the app shows it from there.
        `applied_at`: no Apply follows, and the look keeps that time (see settings.applied_at)."""
        settings_mod.save(s, applied_at=applied_at)
        return True

    def poll(self) -> int | None:
        """Every minute. 75 when `dnf upgrade` put a new version on disk: the user service
        then starts the new version's watcher, which brings the look up to date."""
        v = disk_version()
        if v is not None and v != __version__:
            print(f"everglass watch: Everglass {v} was installed; starting it", file=sys.stderr)
            return 75
        self.retry_pending()
        if self.slide_at is not None and (self.wall_clock() >= self.slide_at or self.clock() >= self.slide_mono):
            # The slideshow shows its next picture by now (the time also jumps ahead after a
            # suspend; after a clock set back, the wait is over by this process's own clock).
            # Looking at it plans the next one.
            self.slide_at = self.slide_mono = None
            _guarded("taking the wallpaper's colours", self.changed, {WALLPAPER}, retry=False)
        elif self.slide_at is None and self._stamp() != self._settings_stamp:
            # settings.json was saved since (the app's Apply turned "match my wallpaper" on,
            # say): a slideshow shown now is followed from here, not from the next login. A
            # picture already taken is not read again.
            _guarded("taking the wallpaper's colours", self.changed, {WALLPAPER}, retry=False)
        return None

    @staticmethod
    def _stamp():
        """settings.json as it is now, by a stat: (change time, size, inode), or None."""
        try:
            st = settings_mod.settings_path().stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size, st.st_ino


def _gio():
    """PyGObject's Gio and GLib, or None (then the watcher falls back to `gsettings monitor`)."""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        gi.require_version("GLib", "2.0")
        from gi.repository import Gio, GLib
    except (ImportError, ValueError):
        return None
    return Gio, GLib


def cmd_watch(args: argparse.Namespace) -> int:
    """Follow GNOME's dark/light switch, its High Contrast switch and its accent colour.
    A dark/light switch only needs the parts that can't switch by themselves (Shell theme,
    GTK 3, terminal, Qt); High Contrast changes every part (glass goes opaque). The accent
    colour is written into every part, so a new one changes them all, when the look the
    user applied says "follow the system" (Apply turned that on, so this is no surprise).
    A look whose tint or accent matches the wallpaper takes the new picture's colours when
    the wallpaper changes (or a dark/light switch shows the other picture), saves them in
    settings.json as the app would, and applies them.
    Day and night looks: when the user picked a saved look for the style GNOME switches
    to (Style following GNOME), that look goes into settings.json and is applied whole.
    Exits 75 when a new version is installed, 1 when it can no longer watch."""
    mods = _gio()
    if mods is not None:
        return _watch_gio(*mods)
    return _watch_monitors()


def _rested() -> dict | None:
    """What this watcher knew before it rested (watchrest.py), once; None at a fresh start."""
    from .watchrest import STATE
    text = os.environ.pop(STATE, None)      # not for the programs an Apply starts
    if not text:
        return None
    try:
        state = json.loads(text)
        keys = {(schema, key): value for _i, schema, key, value in state["keys"]}
        _said.update(state["said"])
        return {**state, "keys": keys, "got": set(state.get("got", ()))}
    except (ValueError, KeyError, TypeError):
        return None         # a fresh start looks at everything again


def _rest(state: dict) -> None:
    """Become the resting half of the watcher. Returns only when that isn't possible."""
    from pathlib import Path
    from . import watchrest
    here = Path(__file__).resolve().parent
    if not sys.executable or not sys.orig_argv[1:]:
        return
    try:
        watchrest.GSettings()       # what it will need, tried while this can still go on without it
    except (ImportError, OSError, AttributeError) as e:
        _say_once(f"everglass watch: staying awake: {e}")
        return
    if (e := watchrest.become([sys.executable, "-I", "-B", str(here / "watchrest.py"), "everglass", "watch"],
                              {**state, "argv": [sys.executable, *sys.orig_argv[1:]], "version": __version__,
                               "init": str(here / "__init__.py"), "said": sorted(_said)})) is not None:
        _say_once(f"everglass watch: staying awake: {e}")


def _watch_gio(Gio, GLib) -> int:
    """Settings' own change signals, in this process: no `gsettings monitor` children
    running all session, and the process sleeps until something changes. After a while
    with nothing to do it rests in a fraction of the memory (watchrest.py)."""
    rested = _rested()
    source = Gio.SettingsSchemaSource.get_default()

    def has(schema: str, key: str) -> bool:
        found = source.lookup(schema, True) if source is not None else None
        return found is not None and found.has_key(key)
    keys = [(SCHEME, *WATCH_KEYS[0]), (CONTRAST, *WATCH_KEYS[1])]
    if has(*ACCENT_KEY):
        keys.append((ACCENT, *ACCENT_KEY))
    # Only the ones there: Gio.Settings would abort the process on a key that isn't.
    keys += [(WALLPAPER, *k) for k in WALLPAPER_KEYS if has(*k)]
    keys += [(GLASS_SWITCH, *k) for k in GLASS_SWITCH_KEYS if has(*k)]
    for schema, key in WATCH_KEYS:
        if not has(schema, key):
            # Gio.Settings would abort the process on a schema that isn't there.
            print(f"everglass watch: GNOME has no setting {schema} {key}", file=sys.stderr)
            return 1
    loop = GLib.MainLoop()
    got: set[int] = set()
    state = {"code": 0, "settle": 0, "wall": 0, "wall_first": 0.0, "rest": 0}

    def rest_later() -> None:
        """(Again) REST_AFTER_S from now, when nothing else happens until then."""
        if state["rest"]:
            GLib.source_remove(state["rest"])
        state["rest"] = GLib.timeout_add_seconds(REST_AFTER_S, rest)

    def rest() -> bool:
        if state["settle"] or state["wall_first"]:
            return True
        know = watcher.rest_state()
        if know is None:
            return True         # looked at again after as long
        state["rest"] = 0
        # The values as last told of, not as they are now: a change whose signal is still on
        # its way here is then a difference the resting half finds at once.
        _rest({**know, "keys": [[i, schema, key, seen[schema, key]] for i, schema, key in keys]})
        return False            # still here: it can't rest, so it doesn't try again

    def settle() -> bool:
        state["settle"] = 0
        which = set(got)
        got.clear()
        watcher.changed(which)
        rest_later()
        return False

    def now() -> float:
        return GLib.get_monotonic_time() / 1e6

    def wall_settle(gen: int) -> bool:
        if not state["wall_first"]:
            return False        # already taken
        # Only the timer of the last change counts, unless the changes have gone on too long.
        if gen != state["wall"] and now() - state["wall_first"] < WALLPAPER_SETTLE_MAX_S:
            return False
        state["wall_first"] = 0.0
        watcher.changed({WALLPAPER})
        rest_later()
        return False

    seen: dict[tuple[str, str], str] = {}       # each key's value when its change came

    def on_change(i: int, name: tuple[str, str] | None = None):
        def changed(settings, key) -> None:
            if name is not None:
                seen[name] = settings.get_value(key).print_(True)
            if i == WALLPAPER:
                state["wall"] += 1
                if not state["wall_first"]:
                    state["wall_first"] = now() or 1e-6
                gen = state["wall"]
                GLib.timeout_add(round(WALLPAPER_SETTLE_S * 1000), lambda: wall_settle(gen))
                return
            got.add(i)
            if not state["settle"]:
                state["settle"] = GLib.timeout_add(SETTLE_MS, settle)
        return changed

    held = []                   # kept, or they would be collected and stop signalling
    missed = set(rested["got"]) if rested else set()
    for i, schema, key in keys:
        gs = Gio.Settings.new(schema)
        gs.connect(f"changed::{key}", on_change(i, (schema, key)))
        # GSettings only reports changes to a key once it was read.
        value = seen[schema, key] = gs.get_value(key).print_(True)
        if rested and rested["keys"].get((schema, key)) != value:
            missed.add(i)       # changed while the watcher woke up
        held.append(gs)
    # Created before the first Apply, so a switch during it is not missed: it waits in the loop.
    watcher = Watcher(_engine())
    if rested:
        watcher.resume(rested)
        for i in sorted(missed):
            on_change(i)(None, None)
    else:
        watcher.start()

    def tick() -> bool:
        code = watcher.poll()
        if code is None:
            return True
        state["code"] = code
        loop.quit()
        return False
    # Woken by the clock or a saved look: what poll looks at is waiting.
    if rested and not missed and not tick():
        return state["code"]
    GLib.timeout_add_seconds(max(1, round(UPGRADE_POLL_S)), tick)
    rest_later()
    loop.run()
    return state["code"]


def _watch_monitors() -> int:
    """Without PyGObject: one `gsettings monitor` per key."""
    keys = [(SCHEME, *WATCH_KEYS[0]), (CONTRAST, *WATCH_KEYS[1])]
    if _has_accent_key():
        keys.append((ACCENT, *ACCENT_KEY))
    keys += [(WALLPAPER, *k) for k in _wallpaper_keys()]
    # Not the glass switch (GLASS_SWITCH_KEYS): two more programs for something rare, and the
    # next login's start() follows it.
    procs: list[subprocess.Popen] = []

    def stop_all() -> None:
        for p in procs:
            if p.poll() is None:
                p.kill()
            p.wait()

    try:
        for _i, schema, key in keys:
            procs.append(subprocess.Popen(["gsettings", "monitor", schema, key], stdout=subprocess.PIPE, text=True))
    except OSError as e:
        stop_all()              # never leave the first monitor running on its own
        print(f"gsettings not available: {e}", file=sys.stderr)
        return 1
    watcher = Watcher(_engine())
    watcher.start()
    changes: queue.Queue[int | str | None] = queue.Queue()

    def follow(i: int, p: subprocess.Popen) -> None:
        assert p.stdout is not None
        for _line in p.stdout:
            changes.put(i)
        changes.put(None)       # that monitor ended

    def poll() -> None:
        while True:
            time.sleep(UPGRADE_POLL_S)
            changes.put(TICK)

    for (i, _schema, _key), p in zip(keys, procs):
        threading.Thread(target=follow, args=(i, p), daemon=True).start()
    threading.Thread(target=poll, daemon=True).start()
    try:
        while True:
            got = _take_all(changes)
            if WALLPAPER in got:
                got = _settle_wallpaper(changes, got)
            if TICK in got and (code := watcher.poll()) is not None:
                return code
            if None in got:
                # Half a watcher would miss switches: stop, and let the user service start a fresh one.
                print("everglass watch: a gsettings monitor stopped", file=sys.stderr)
                return 1
            if got - {TICK}:
                watcher.changed(got - {TICK})
    finally:
        stop_all()


LOGIN_HELPER = "/usr/libexec/fedora-glass-login"

LOGIN_STOPPED = {
    "no-login": "nobody logged in through it during its trial",
    "crash": "the login screen did not start properly with it",
    "silent": "the login screen did not show it for three starts in a row",
    "kernel-arg": "the computer was started with fedora-glass-login=off",
    "gnome-version": "this version of GNOME is not supported by it yet",
    "error": "something on the system did not let it work",
}
LOGIN_WHY = {
    "no-gdm": "this system does not use GNOME's login screen (GDM)",
    "not-gdm": "another login screen than GDM is in use",
    "no-addon": "its add-on is not installed",
    "no-dconf": "dconf is not installed",
    "gnome-version": "this version of GNOME is not supported yet",
    "policy": "a system setting does not allow login screen add-ons",
}


def cmd_login_screen(args: argparse.Namespace) -> int:
    """`everglass login-screen status|off`: the glass login screen from a text console,
    for when the login screen itself is no way in."""
    import os
    if args.action == "off":
        if os.geteuid() != 0:
            print("Run: sudo everglass login-screen off")
            return 1
        if not os.path.exists(LOGIN_HELPER):
            print(f"everglass: {LOGIN_HELPER} is not installed", file=sys.stderr)
            return 1
        os.execv(LOGIN_HELPER, [LOGIN_HELPER, "off"])
        return 1                                  # only reached if exec returned (a test)
    from . import login_glass
    s = login_glass.status(login_glass.Paths("/"))
    state = {"on": "on", "trial": "on trial (it turns itself off again if nobody logs in through it)",
             "off": "off"}.get(s.get("state"), "off")
    if s.get("leaving"):
        # Whatever state.json still says: an off was asked for, and only finishing it is left.
        print("Glass login screen: not fully off yet (an earlier off did not finish)")
        print("To finish it: sudo everglass login-screen off (it says what is in the way)")
        return 0
    print(f"Glass login screen: {state}")
    if s.get("stopped") in LOGIN_STOPPED and s.get("state") == "off":
        print(f"It turned itself off because {LOGIN_STOPPED[s['stopped']]}.")
    if not s.get("available"):
        print(f"Not available here: {LOGIN_WHY.get(s.get('why'), 'unknown reason')}.")
    if s.get("state") in ("on", "trial"):
        print("To turn it off: sudo everglass login-screen off")
    return 0


NO_DESKTOP = "Everglass needs a desktop session to open its window. Without one, use: everglass apply | plan | status | revert"


def _no_desktop(qt_args: list[str]) -> bool:
    """Qt aborts with a plugin error when there is no screen to open a window on (an SSH
    session, a text console). Screenshot runs set QT_QPA_PLATFORM themselves; --help needs none."""
    if "-h" in qt_args or "--help" in qt_args:
        return False
    return not any(os.environ.get(v) for v in ("WAYLAND_DISPLAY", "DISPLAY", "QT_QPA_PLATFORM"))


def cmd_gui(args: argparse.Namespace) -> int:
    if _no_desktop(args.qt_args):
        print(NO_DESKTOP, file=sys.stderr)
        return 1
    try:
        from .gui.app import main
    except ImportError as e:
        from . import distro
        print(f"The customizer needs PySide6: {distro.hint('pyside6', 'install PySide6')} ({e})", file=sys.stderr)
        return 1
    return main(args.qt_args)


# Commands that write the user's own look: as root in the user's home (`sudo -E everglass
# apply`) they would leave root-owned files there, which the user's own Apply then can't change.
USER_ONLY = {"apply", "revert", "watch", "before-login", "gui"}


def _raised_from_user() -> bool:
    """Root through sudo or pkexec by a person (not root itself): `sudo everglass apply`.
    Fedora's sudo sets HOME to /root, so this would theme root's home, not theirs."""
    import os
    return any((v := os.environ.get(name, "").strip()) and v != "0" for name in ("SUDO_UID", "PKEXEC_UID"))


def _is_root() -> bool:
    """Root in somebody else's home (sudo that keeps HOME), or root that a person became
    with sudo or pkexec. Root in root's own home, logged in as root (a container, a person
    using the desktop as root), is left alone."""
    import os
    from pathlib import Path
    if os.geteuid() != 0:
        return False
    if _raised_from_user():
        return True
    try:
        return Path.home().stat().st_uid != 0
    except OSError:
        return False


def _refuse_root(cmd: str | None) -> int | None:
    if not _is_root() or (cmd is not None and cmd not in USER_ONLY):
        return None
    if _raised_from_user():
        print("everglass: run this without sudo, as yourself (with sudo it would change root's look, "
              "not yours).", file=sys.stderr)
    else:
        print("everglass: run this as your own user, without sudo (root would leave files in your "
              "home folder that you can't change afterwards).", file=sys.stderr)
    return 1


def _frost(text: str) -> float:
    """--frost: a number from 0 to 1. Outside that, refused (it was quietly clamped, so a
    typo such as 40 for 0.4 applied full frost and saved it)."""
    import math
    try:
        v = float(text)
    except ValueError:
        v = math.nan
    if not 0.0 <= v <= 1.0:
        raise argparse.ArgumentTypeError(f"must be a number between 0 (liquid) and 1 (frosted), not {text}")
    return v


HELP_EPILOG = """\
examples:
  everglass apply --preset Frosted   apply the Frosted look
  everglass apply --look "My look"   apply one of your saved looks
  everglass apply --back             put the look before your last Apply back on
  everglass revert                   put your original look back
  everglass status                   see which parts this PC has

Used by the system, not typed by you: watch, before-login, on-remove.

Without a desktop session (over SSH, on a text console) the app can't open;
apply, plan, status and revert still work."""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="everglass", description="Glass theme for GNOME. "
                                "Without a command, the app opens.",
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=HELP_EPILOG)
    p.add_argument("--version", action="version", version=f"everglass {__version__}")
    # The commands the system runs by itself (watch, before-login, on-remove) have no help
    # line: the epilog names them apart, so the list shows only what a person types.
    sub = p.add_subparsers(dest="cmd", metavar="COMMAND", title="commands")

    a = sub.add_parser("apply", help="apply the theme with saved settings")
    a.add_argument("--frost", type=_frost, metavar="0-1", help="0 = liquid, 1 = frosted (0.4 is in between)")
    a.add_argument("--preset", choices=sorted(settings_mod.PRESETS))
    a.add_argument("--scheme", choices=settings_mod.SCHEMES)
    a.add_argument("--only", help="comma-separated part ids; `everglass status` lists them")
    whole = a.add_mutually_exclusive_group()
    whole.add_argument("--look", metavar="NAME", help="apply one of your saved looks, by its name or id "
                       "(`everglass looks` lists them)")
    whole.add_argument("--back", action="store_true", help="apply the look you had before your last Apply")
    whole.add_argument("--forward", action="store_true", help="apply the look you went back from")
    a.add_argument("--json", action="store_true", help=argparse.SUPPRESS)     # for the Glass menu in Quick Settings
    a.set_defaults(func=cmd_apply)
    lk = sub.add_parser("looks", help="list your saved looks and the presets (✓ is on the desktop)")
    lk.add_argument("--json", action="store_true", help=argparse.SUPPRESS)    # for the Glass menu in Quick Settings
    lk.set_defaults(func=cmd_looks)

    sub.add_parser("plan", help="show what apply would change").set_defaults(func=cmd_plan)
    sub.add_parser("status", help="list the parts and whether they are available").set_defaults(func=cmd_status)
    sub.add_parser("report", help="print a bug report to paste into an issue (no user name, host name, e-mail or paths)").set_defaults(func=cmd_report)
    r = sub.add_parser("revert", help="restore the original look")
    r.add_argument("target", nargs="?", metavar="PART")
    r.set_defaults(func=cmd_revert)
    # Used by the system (see HELP_EPILOG): no help line in the list.
    sub.add_parser("watch", description="Follow dark/light, High Contrast and accent colour switches "
                   "(run by a user service).").set_defaults(func=cmd_watch)
    sub.add_parser("before-login", description="Bring the glass up to date before GNOME Shell starts "
                   "(run by the user service at login).").set_defaults(func=cmd_before_login)
    sub.add_parser("on-remove", description="Restore the original look before the app is removed "
                   "(run by dnf, apt or pacman).").set_defaults(func=cmd_on_remove)
    ls = sub.add_parser("login-screen", help="the glass login screen: status, or off (with sudo)")
    ls.add_argument("action", choices=("status", "off"))
    ls.set_defaults(func=cmd_login_screen)
    g = sub.add_parser("gui", help="open the customizer")
    g.add_argument("qt_args", nargs=argparse.REMAINDER)
    g.set_defaults(func=cmd_gui)

    raw = sys.argv[1:] if argv is None else list(argv)
    if raw[:1] == ["gui"] and (refused := _refuse_root("gui")) is not None:
        return refused
    if raw[:1] == ["gui"]:
        # argparse's REMAINDER drops leading options (gui --screenshot ...), so hand them over as-is.
        return cmd_gui(argparse.Namespace(qt_args=raw[1:]))
    args = p.parse_args(raw)
    if (refused := _refuse_root(args.cmd)) is not None:
        return refused
    if not args.cmd:
        return cmd_gui(argparse.Namespace(qt_args=raw))
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
