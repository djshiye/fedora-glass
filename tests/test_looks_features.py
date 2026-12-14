"""Feature stream "looks", the parts without Qt: saved and shared look files (untrusted
input), plain-language changes, the look before the last Apply, and the wallpaper colour."""

from __future__ import annotations

import json
import os
import stat
from dataclasses import asdict
from pathlib import Path

import pytest

from fedoraglass import settings as sm
from fedoraglass.gui import changes, looks, wallcolour
from fedoraglass.settings import Settings


# ---------------------------------------------------------------- 1. saved and shared looks

def _mode(p: Path) -> int:
    return stat.S_IMODE(p.stat().st_mode)


def test_a_look_holds_only_the_appearance_never_this_pcs_own_settings():
    s = Settings(frost=0.8, accent="purple", targets={"firefox": False}, undo_on_remove=False,
                 start_on_desktop=True, overview_off=True, glass_quality="lightest", lock_message="call me",
                 lock_widget_weather=True, terminal_colors=True, qt_gnome_titlebars=True)
    kept = looks.pick(s)
    assert kept["frost"] == 0.8 and kept["accent"] == "purple"
    for private in ("targets", "undo_on_remove", "start_on_desktop", "overview_off", "glass_quality",
                    "lock_message", "lock_widget_weather", "lock_weather_place", "lock_greeting",
                    "terminal_colors", "qt_gnome_titlebars", "tint_own", "accent_own", "wallpaper_match"):
        assert private not in kept, private


def test_saved_looks_are_private_files_written_whole(tmp_path):
    lib = looks.Library(tmp_path / "liquid-glass/looks")
    look_id = lib.save("Evening blue", Settings(frost=0.2, tint="#6f9be0"))
    assert look_id == "evening-blue"
    f = tmp_path / "liquid-glass/looks/evening-blue.json"
    assert _mode(f) == 0o600 and _mode(f.parent) == 0o700
    data = json.loads(f.read_text())
    assert data["format"] == "fedora-glass-look" and data["version"] == 1 and data["name"] == "Evening blue"
    assert data["settings"]["tint"] == "#6f9be0"
    assert not [p for p in f.parent.iterdir() if p.name.startswith(".")]     # no temp file left behind
    # Same name again: a second file, not an overwrite.
    assert lib.save("Evening blue", Settings()) == "evening-blue-2"
    assert [x["name"] for x in lib.list()] == ["Evening blue", "Evening blue"]


def test_rename_delete_and_export(tmp_path):
    lib = looks.Library(tmp_path / "looks")
    look_id = lib.save("Mint", Settings(frost=0.5, tint="#a0d0a0"))
    new_id = lib.rename(look_id, "Mint tea")
    assert new_id == "mint-tea" and not (tmp_path / "looks/mint.json").exists()
    assert lib.get("mint-tea")["settings"]["tint"] == "#a0d0a0"
    with pytest.raises(looks.LookError):
        lib.rename("mint-tea", "   ")
    out = tmp_path / "Documents/mint.json"
    out.parent.mkdir()
    lib.export("mint-tea", out)
    assert json.loads(out.read_text())["name"] == "Mint tea" and _mode(out) == 0o644
    lib.delete("mint-tea")
    assert lib.list() == []
    lib.delete("../../etc/passwd")      # never a path outside the folder
    with pytest.raises(looks.LookError, match="isn't there"):
        lib.export("mint-tea", out)


def _file(tmp_path, data, name="look.json") -> Path:
    p = tmp_path / name
    p.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
    return p


@pytest.mark.parametrize("data, words", [
    (b"\xff\xfe not text", "isn't text"),
    (b"{nope", "readable JSON"),
    ([1, 2, 3], "holds no settings"),
    ({"format": "something-else", "version": 1, "settings": {"frost": 1}}, "isn't a Fedora Glass look"),
    ({"format": "fedora-glass-look", "settings": {"frost": 1}}, "no version"),
    ({"format": "fedora-glass-look", "version": "1", "settings": {"frost": 1}}, "no version"),
    ({"format": "fedora-glass-look", "version": 1, "settings": [1]}, "holds no settings"),
    ({"format": "fedora-glass-look", "version": 1, "settings": {"targets": {"x": False}, "evil": 1}}, "none of the settings"),
    (b"[" * 100000 + b"]" * 100000, "too big"),
    # Deep nesting is refused either way: as unreadable where json gives up (RecursionError),
    # or as no settings where a newer Python parses it (3.14 on Fedora 44).
    (b"[" * 30000 + b"]" * 30000, "readable JSON|holds no settings"),
])
def test_a_bad_look_file_says_what_is_wrong(tmp_path, data, words):
    with pytest.raises(looks.LookError, match=words):
        looks.read_file(_file(tmp_path, data))


def test_an_imported_look_takes_only_known_keys_and_normalized_values(tmp_path):
    data = {"format": "fedora-glass-look", "version": 7, "name": "Hacker\n\x00look" + "x" * 200,
            "settings": {"frost": 99, "accent": "javascript:alert(1)", "tint": "#12345g", "radius": "lots",
                         "lock_slide_ms": 1e308, "motion": {"open": {"preset": "rm -rf", "speed": 50}},
                         "parts": {"panel": {"tint": "#ff0000", "radius": 900}, "../../x": {"tint": "#000000"}},
                         "targets": {"glass": False}, "undo_on_remove": False, "lock_message": "pwned",
                         "cursor_theme": "../../evil", "newer_setting": True}}
    name, values = looks.read_file(_file(tmp_path, data))
    assert "\n" not in name and "\x00" not in name and len(name) <= looks.NAME_MAX
    assert set(values) <= set(looks.LOOK_KEYS)
    lib = looks.Library(tmp_path / "looks")
    look_id = lib.add(name, values)
    kept = lib.get(look_id)["settings"]
    assert kept["frost"] == 1.0 and kept["accent"] == "system" and kept["tint"] == Settings.tint
    assert kept["radius"] == Settings.radius and kept["lock_slide_ms"] == 1200
    assert kept["parts"] == {"panel": {"tint": "#ff0000", "radius": 32}}
    assert kept["motion"] == {"open": {"speed": 2.0}} and kept["cursor_theme"] == "keep"
    # Picked: the user's own apps, removal choice and lock message stay theirs.
    mine = Settings(targets={"firefox": False}, undo_on_remove=True, lock_message="mine")
    s = looks.apply_look(mine, kept)
    assert s.targets == {"firefox": False} and s.undo_on_remove and s.lock_message == "mine"


def test_a_pointer_style_this_pc_does_not_have_keeps_the_users_own():
    look = {"cursor_theme": "fedora-glass-banana", "frost": 0.3}
    s = looks.apply_look(Settings(cursor_theme="fedora-glass-dark"), look, cursor_installed=lambda _id: False)
    assert s.cursor_theme == "fedora-glass-dark" and s.frost == 0.3
    s = looks.apply_look(Settings(), look, cursor_installed=lambda _id: True)
    assert s.cursor_theme == "fedora-glass-banana"


@pytest.mark.parametrize("editor", [
    Settings(), Settings(frost=0.3), Settings(frost=0.3004, scheme="dark"), Settings(frost=0.31),
    Settings(frost=0.3, cursor_theme="fedora-glass-dark"), Settings(frost=0.3, motion={"open": {"speed": 2.0}}),
])
@pytest.mark.parametrize("look", [
    {"frost": 0.3}, {"frost": "0.3", "scheme": "bogus", "radius": "x"}, {"frost": 0.3, "motion": {"open": {"speed": 2.0}}},
    {"frost": 0.3, "cursor_theme": "fedora-glass-banana"}, {},
])
def test_holding_a_look_worked_out_once_says_what_same_look_says(editor, look):
    for installed in (True, False):
        def has(_id, installed=installed):
            return installed
        want = looks.same_look(editor, looks.apply_look(editor, look, has))
        assert looks.holds(looks.look_values(look, has), editor) is want


def test_a_look_that_follows_the_wallpaper_is_held_whatever_colour_the_picture_gives_now():
    look = {"frost": 0.3, "tint": "#8a2be2", "tint_from_wallpaper": True,
            "accent": "#aa44ff", "accent_from_wallpaper": True}
    values = looks.look_values(look)
    assert "tint" not in values and "accent" not in values
    assert values["tint_from_wallpaper"] and values["accent_from_wallpaper"]
    now = Settings(frost=0.3, tint="#2e8b57", accent="#33aa66", tint_from_wallpaper=True,
                   accent_from_wallpaper=True)
    assert looks.holds(values, now)
    # Not when the editor does not follow the wallpaper, or something else differs.
    assert not looks.holds(values, Settings(frost=0.3, tint="#2e8b57", accent="#33aa66"))
    assert not looks.holds(values, Settings(frost=0.4, tint="#2e8b57", accent="#33aa66",
                                            tint_from_wallpaper=True, accent_from_wallpaper=True))


def test_each_colour_of_a_look_is_held_by_its_own_wallpaper_switch():
    look = {"tint": "#8a2be2", "tint_from_wallpaper": True, "accent": "#aa44ff"}
    values = looks.look_values(look)
    assert "tint" not in values and values["accent"] == "#aa44ff"
    assert looks.holds(values, Settings(tint="#2e8b57", accent="#aa44ff", tint_from_wallpaper=True))
    assert not looks.holds(values, Settings(tint="#2e8b57", accent="#33aa66", tint_from_wallpaper=True))
    # A look that keeps its own tint still needs that same tint.
    fixed = looks.look_values({"tint": "#8a2be2"})
    assert not looks.holds(fixed, Settings(tint="#2e8b57"))
    assert looks.holds(fixed, Settings(tint="#8a2be2"))


def test_each_own_colour_is_kept_by_its_own_wallpaper_switch():
    mine = Settings(accent_from_wallpaper=True, accent_own="teal", tint_from_wallpaper=False, tint_own="#112233")
    s = looks.apply_look(mine, {"frost": 0.3})
    assert s.accent_own == "teal" and s.tint_own == ""
    mine = Settings(tint_from_wallpaper=True, tint_own="#112233", accent_own="teal")
    s = looks.apply_look(mine, {"frost": 0.3})
    assert s.tint_own == "#112233" and s.accent_own == ""


def test_a_look_name_loses_bidi_overrides_and_zero_width_characters():
    assert looks.clean_name("Evil\u202egpj.exe") == "Evilgpj.exe"
    assert looks.clean_name("\u200bNi\u200dght\ufeff \u2066blue\u2069") == "Night blue"
    assert looks.clean_name("\u200b\u200e") == ""
    assert looks.clean_name("Café 🌙") == "Café 🌙"


def test_reading_a_look_never_hangs_on_a_pipe_or_reads_a_device(tmp_path):
    fifo = tmp_path / "pipe.json"
    os.mkfifo(fifo)
    with pytest.raises(looks.LookError, match="isn't a file"):
        looks.read_file(fifo)
    with pytest.raises(looks.LookError, match="isn't there"):
        looks.read_file(tmp_path / "missing.json")


def test_files_in_the_looks_folder_that_are_not_looks_are_left_out(tmp_path):
    d = tmp_path / "looks"
    lib = looks.Library(d)
    lib.save("Good", Settings())
    (d / "broken.json").write_text("{")
    (d / "Upper Case.json").write_text(json.dumps(looks.look_data("x", Settings())))
    (d / "link.json").symlink_to(d / "good.json")
    assert [x["id"] for x in lib.list()] == ["good"]


# ---------------------------------------------------------------- 2. changes in plain words

def test_changes_read_as_plain_words_with_the_page_and_control():
    rows = changes.change_rows(Settings(frost=0.6, accent="purple", blur_app_windows=False),
                               Settings(accent="blue"), system_accent="blue")
    said = {r["label"]: (r["before"], r["after"], r["page"], r["name"]) for r in rows}
    assert said["Frost"] == ("45%", "60%", "glass", "glassFrost")
    assert said["Accent"] == ("Blue", "Purple", "colour", "accentRow")
    assert said["Window glass"] == ("On", "Off", "glass", "glassAppWindows")
    assert [r["page"] for r in rows] == ["colour", "glass", "glass"]     # in sidebar order
    sys_row = changes.change_rows(Settings(accent="system"), Settings(accent="#123456"), system_accent="teal")[0]
    assert (sys_row["before"], sys_row["after"]) == ("Custom (#123456)", "System (Teal)")


def test_every_difference_is_listed_even_a_tiny_one_or_an_unknown_setting():
    rows = changes.change_rows(Settings(frost=0.4501), Settings(frost=0.45))
    assert len(rows) == 1 and rows[0]["before"] != rows[0]["after"]
    # Every Settings field is either named in the table or hidden on purpose.
    from dataclasses import fields
    for f in fields(Settings):
        assert f.name in changes.FIELDS or f.name in changes.HIDDEN or f.name in ("motion", "parts", "targets"), f.name


def test_motion_parts_and_apps_changes():
    now = Settings(motion={ev: {"preset": p, "intensity": i} for ev, (p, i) in sm.MOTION_STYLES["playful"].items()},
                   parts={"panel": {"tint": "#ff0000"}}, targets={"firefox": False})
    rows = changes.change_rows(now, Settings(), target_names={"firefox": "Firefox"})
    said = {r["label"]: (r["before"], r["after"]) for r in rows}
    assert said["Motion style"] == ("Lively", "Playful")
    assert said["Panel: tint"] == ("Same as everywhere", "#FF0000")
    assert said["Firefox"] == ("Themed", "Left alone")
    one = Settings(motion={"open": {"preset": "bounce"}})
    assert {r["label"] for r in changes.change_rows(one, Settings())} == {"Open animation"}


# ---------------------------------------------------------------- 3. the look before the last Apply

def test_previous_look_is_its_own_private_file_and_leaves_the_backup_alone(tmp_path):
    path = tmp_path / "liquid-glass/settings.json"
    sm.save(Settings(frost=0.2), path)
    sm.save(Settings(frost=0.3), path)
    bak = (tmp_path / "liquid-glass/settings.json.bak").read_bytes()
    sm.save_previous(Settings(frost=0.2), 1_700_000_000.0, forward=False, path=path)
    prev = sm.load_previous(path)
    assert prev.settings.frost == 0.2 and prev.applied_at == 1_700_000_000.0 and not prev.forward
    p = tmp_path / "liquid-glass/settings.previous.json"
    assert _mode(p) == 0o600
    assert (tmp_path / "liquid-glass/settings.json.bak").read_bytes() == bak
    assert sm.load_checked(path).settings.frost == 0.3
    # Damaged or odd files are no way back, not a crash.
    p.write_text("{")
    assert sm.load_previous(path) is None
    p.write_text(json.dumps({"settings": {"frost": "x"}, "applied_at": "soon", "forward": "yes"}))
    prev = sm.load_previous(path)
    assert prev.settings.frost == Settings.frost and prev.applied_at == 0 and prev.forward is False


def _aged(path: Path, days: float = 3) -> float:
    """settings.json as if its look had been applied `days` ago."""
    import time
    t = float(int(time.time() - days * 86400))
    os.utime(path, (t, t))
    return t


def test_a_save_that_is_no_apply_keeps_the_time_the_look_was_applied(tmp_path):
    path = tmp_path / "liquid-glass/settings.json"
    note = tmp_path / "liquid-glass/settings.applied.json"
    assert sm.applied_at(path) == 0.0                       # no file: nothing was applied
    sm.save(Settings(frost=0.3), path)
    assert not note.exists()
    applied = _aged(path)
    assert sm.applied_at(path) == applied                   # an Apply's save: the file's own time
    # "Remove only" and the like: the file is written now, its look was applied three days ago.
    sm.save(Settings(frost=0.3, undo_on_remove=False), path, applied_at=sm.applied_at(path))
    assert path.stat().st_mtime > applied + 86400
    assert sm.applied_at(path) == applied
    assert _mode(note) == 0o600 and sm.applied_path(path) == note
    assert set(json.loads(note.read_text())) == {"version", "applied_at", "for_mtime_ns"}
    sm.save(Settings(frost=0.3, look_for_dark="evening"), path, applied_at=sm.applied_at(path))
    assert sm.applied_at(path) == applied                   # and a second one after it
    # The next Apply's save takes the note away: the file's time counts again.
    sm.save(Settings(frost=0.6), path)
    assert not note.exists() and sm.applied_at(path) == path.stat().st_mtime > applied + 86400


def test_a_note_for_another_save_of_the_file_does_not_count(tmp_path):
    """A version that knows nothing of the note (the old watcher during an update, the app
    after a downgrade) saves settings.json and leaves the note: it is for the file before."""
    path = tmp_path / "liquid-glass/settings.json"
    sm.save(Settings(frost=0.3), path)
    applied = _aged(path, 9)
    sm.save(Settings(frost=0.3), path, applied_at=applied)
    assert sm.applied_at(path) == applied
    raw = path.read_bytes()
    later = _aged(path, 2)                                  # written again, by someone else
    assert sm.applied_path(path).exists() and sm.applied_at(path) == later
    path.write_bytes(raw)
    assert sm.applied_at(path) == path.stat().st_mtime


def test_a_look_that_was_never_applied_stays_never_applied(tmp_path):
    path = tmp_path / "liquid-glass/settings.json"
    sm.save(Settings(undo_on_remove=False), path, applied_at=0.0)       # a first start's switch
    assert path.exists() and sm.applied_at(path) == 0.0
    sm.save(Settings(undo_on_remove=False, frost=0.4), path)            # the first Apply
    assert sm.applied_at(path) == path.stat().st_mtime > 0


def test_put_back_keeps_the_time_too_and_no_file_has_no_note(tmp_path):
    path = tmp_path / "liquid-glass/settings.json"
    sm.save(Settings(frost=0.3), path)
    applied = _aged(path)
    before = sm.read_raw(path)
    sm.save(Settings(frost=0.9), path)                      # an Apply saves first, then stops
    sm.put_back(before, path, applied_at=applied)
    assert sm.load(path).frost == 0.3 and sm.applied_at(path) == applied
    sm.put_back(before, path)                               # nobody says when: the file's time
    assert not sm.applied_path(path).exists() and sm.applied_at(path) == path.stat().st_mtime
    sm.save(Settings(frost=0.3), path, applied_at=applied)
    sm.put_back(None, path)                                 # no file before: none after, and no note
    assert not path.exists() and not sm.applied_path(path).exists() and sm.applied_at(path) == 0.0


@pytest.mark.parametrize("note", [
    "{", "[]", '"soon"', "{}",
    '{"applied_at": "soon", "for_mtime_ns": NS}', '{"applied_at": true, "for_mtime_ns": NS}',
    '{"applied_at": NaN, "for_mtime_ns": NS}', '{"applied_at": Infinity, "for_mtime_ns": NS}',
    '{"applied_at": -5, "for_mtime_ns": NS}', '{"applied_at": 1' + "0" * 400 + ', "for_mtime_ns": NS}',
    '{"applied_at": 1e18, "for_mtime_ns": NS}', '{"applied_at": 253402300800, "for_mtime_ns": NS}',
    '{"applied_at": 1700000000.0}', '{"applied_at": 1700000000.0, "for_mtime_ns": "NS"}',
    '{"applied_at": 1700000000.0, "for_mtime_ns": NS.0}', '{"applied_at": 1700000000.0, "for_mtime_ns": true}',
    '{"applied_at": 1700000000.0, "for_mtime_ns": NS, "pad": "' + "x" * 5000 + '"}',
    "[" * 100_000,
])
def test_a_note_that_is_damaged_or_odd_is_no_time(tmp_path, note):
    path = tmp_path / "liquid-glass/settings.json"
    sm.save(Settings(frost=0.3), path)
    mtime = _aged(path)
    sm.applied_path(path).write_text(note.replace("NS", str(path.stat().st_mtime_ns)))
    assert sm.applied_at(path) == mtime                     # the file's own time, and no crash


@pytest.mark.parametrize("when", ["1e18", "1e17", "253402300800", "NaN", "-1"])
def test_a_time_no_clock_can_show_is_no_time_in_the_kept_look_either(tmp_path, when):
    """time.localtime raises beyond the year 2 billion or so: About would show nothing at all."""
    path = tmp_path / "liquid-glass/settings.json"
    sm.save_previous(Settings(frost=0.3), 1_700_000_000.0, path=path)
    p = sm.previous_path(path)
    p.write_text(p.read_text().replace("1700000000.0", when))
    prev = sm.load_previous(path)
    assert prev is not None and prev.applied_at == 0.0 and prev.settings.frost == 0.3
    p.write_text(p.read_text().replace(when, "253402300799"))       # the last second of 9999 still is one
    assert sm.load_previous(path).applied_at == 253402300799.0


def test_the_note_is_never_read_or_written_through_a_link(tmp_path):
    path = tmp_path / "liquid-glass/settings.json"
    sm.save(Settings(frost=0.3), path)
    mtime = _aged(path)
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text(json.dumps({"version": 1, "applied_at": 1_700_000_000.0, "for_mtime_ns": path.stat().st_mtime_ns}))
    kept = elsewhere.read_bytes()
    note = sm.applied_path(path)
    note.symlink_to(elsewhere)
    assert sm.applied_at(path) == mtime                     # not what the link points at
    sm.save(Settings(frost=0.3), path, applied_at=mtime)    # the note takes the link's place
    assert not note.is_symlink() and sm.applied_at(path) == mtime and elsewhere.read_bytes() == kept
    note.unlink()
    note.symlink_to(elsewhere)
    sm.save(Settings(frost=0.5), path)                      # an Apply: the link goes, not its target
    assert not note.is_symlink() and not note.exists() and elsewhere.read_bytes() == kept


def test_a_note_that_cannot_be_written_never_fails_the_save(tmp_path):
    path = tmp_path / "liquid-glass/settings.json"
    sm.save(Settings(frost=0.3), path)
    applied = _aged(path)
    sm.applied_path(path).mkdir()                           # in the note's way
    sm.save(Settings(frost=0.3, undo_on_remove=False), path, applied_at=applied)
    assert sm.load(path).undo_on_remove is False            # saved all the same
    assert sm.applied_at(path) == path.stat().st_mtime      # only the time is the file's own
    sm.save(Settings(frost=0.6), path)                      # and an Apply's save is not held up either
    assert sm.load(path).frost == 0.6


# ---------------------------------------------------------------- 4. colour from the wallpaper

def test_the_wallpaper_colour_skips_black_white_and_grey_and_prefers_saturated():
    pixels = [(5, 5, 8)] * 500 + [(250, 250, 250)] * 300 + [(128, 128, 130)] * 300 \
        + [(120, 60, 200)] * 80 + [(200, 120, 110)] * 20
    r, g, b = wallcolour.dominant(pixels)
    assert b > r > g        # the purple, not the black, white, grey or the dull pink
    assert wallcolour.dominant([(0, 0, 0), (255, 255, 255), (90, 90, 90)]) is None


def test_the_tint_is_soft_and_the_accent_clear():
    import colorsys
    tint = wallcolour.as_tint((255, 0, 0))
    accent = wallcolour.as_accent((255, 0, 0))
    rgb = lambda h: tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))    # noqa: E731
    _h, l, s = colorsys.rgb_to_hls(*rgb(tint))
    assert 0.6 < l < 0.72 and s <= 0.51
    _h, l, s = colorsys.rgb_to_hls(*rgb(accent))
    assert 0.4 <= l <= 0.52 and s >= 0.5
    assert sm._is_hex(tint) and sm._is_hex(accent)


def test_a_slideshow_gives_only_a_plain_picture_file(tmp_path):
    pic = tmp_path / "a.png"
    pic.write_bytes(b"x")
    show = tmp_path / "s.xml"
    show.write_text(f"<background><static><file> {pic} </file></static></background>")
    assert wallcolour.slideshow_picture(str(show)) == str(pic)
    show.write_text(f"<background><static><file>{show}</file></static></background>")
    assert wallcolour.slideshow_picture(str(show)) == ""            # never another slideshow
    show.write_text("<background><static><file>a.png</file></static></background>")
    assert wallcolour.slideshow_picture(str(show)) == ""            # only a full path
    show.write_text("<background><static><file>")
    assert wallcolour.slideshow_picture(str(show)) == ""
    show.write_text("<b>" + "x" * (wallcolour.SLIDESHOW_MAX + 1) + "</b>")
    assert wallcolour.slideshow_picture(str(show)) == ""


def test_wallpaper_settings_are_normalized():
    s = Settings(tint_from_wallpaper="yes", accent_from_wallpaper=1, tint_own="red", accent_own="javascript:",
                 wallpaper_match="/a\nb|1|2" + "x" * 9000).normalized()
    assert s.tint_from_wallpaper is True and s.accent_from_wallpaper is True
    assert s.tint_own == "" and s.accent_own == ""
    assert "\n" not in s.wallpaper_match and len(s.wallpaper_match) == 8192
    assert asdict(Settings().normalized())["tint_from_wallpaper"] is False


def test_the_key_of_a_picture_with_the_longest_path_is_kept_whole(tmp_path):
    """A path can be 4096 bytes long: its key (path, change time, size) must survive a save,
    or the watcher would read the picture anew on every event and never see it as matched."""
    deep = tmp_path
    while len(str(deep)) + 201 < 4070:
        deep = deep / ("d" * 200)
    deep = deep / ("d" * (4070 - len(str(deep)) - 1))
    deep.mkdir(parents=True)
    pic = deep / "picture.png"        # 4082 bytes: the key is longer than 4096
    pic.write_bytes(b"x")
    key = wallcolour.picture_key(str(pic))
    assert len(key) > 4096
    assert Settings(wallpaper_match=key).normalized().wallpaper_match == key


def test_a_picture_key_holds_no_character_a_save_would_drop(tmp_path):
    pic = tmp_path / "line\nbreak\u2028.png"
    pic.write_bytes(b"x")
    key = wallcolour.picture_key(str(pic))
    assert key and "\n" not in key and "\u2028" not in key
    assert Settings(wallpaper_match=key).normalized().wallpaper_match == key


def test_export_works_where_chmod_is_refused(tmp_path, monkeypatch):
    """A FAT/exFAT stick refuses chmod with EPERM: the export still has to work."""
    lib = looks.Library(tmp_path / "looks")
    look_id = lib.save("Mint", Settings(frost=0.5))
    out = tmp_path / "stick/mint.json"
    out.parent.mkdir()

    def no_chmod(*a, **k):
        raise PermissionError(1, "Operation not permitted")
    with monkeypatch.context() as m:
        m.setattr(os, "chmod", no_chmod)
        lib.export(look_id, out)
    assert json.loads(out.read_text())["name"] == "Mint"
    assert [p.name for p in out.parent.iterdir()] == ["mint.json"]     # no temp file left


def test_a_look_name_of_a_lone_surrogate_is_empty(tmp_path):
    assert looks.clean_name("\ud800") == ""
    assert looks.clean_name("Ni\udfffght") == "Night"


def test_a_slideshow_file_with_sizes_gives_the_largest_picture(tmp_path):
    small, big = tmp_path / "s.png", tmp_path / "b.png"
    small.write_bytes(b"x")
    big.write_bytes(b"x")
    show = tmp_path / "show.xml"
    show.write_text(f'<background><static><duration>5</duration><file>\n'
                    f'<size width="800" height="600">{small}</size>\n'
                    f'<size width="3840" height="2160">{big}</size>\n'
                    f'</file></static></background>')
    assert wallcolour.slideshow_picture(str(show)) == str(big)


def test_a_picture_qt_cannot_read_is_read_through_gdkpixbuf(tmp_path, monkeypatch):
    import importlib.util
    import sys
    import types
    pic = tmp_path / "wall.jxl"
    pic.write_bytes(b"not a picture qt knows")
    calls = {}

    class Pb:
        def get_width(self): return 2
        def get_height(self): return 1
        def get_rowstride(self): return 8
        def get_n_channels(self): return 4
        def get_pixels(self): return bytes([200, 40, 40, 255, 10, 20, 30, 255, 0, 0, 0, 0])

    class GLibError(Exception):
        pass

    class Pixbuf:
        @staticmethod
        def get_file_info(path): return (object(), 4000, 2000)
        @staticmethod
        def new_from_file_at_scale(path, w, h, keep):
            calls["scale"] = (w, h, keep)
            return Pb()

    gi = types.ModuleType("gi")
    gi.require_version = lambda *a: None
    repo = types.ModuleType("gi.repository")
    repo.GdkPixbuf = types.SimpleNamespace(Pixbuf=Pixbuf)
    repo.GLib = types.SimpleNamespace(Error=GLibError)
    gi.repository = repo
    # read_pixels needs Qt (the quick tests run without it); the GdkPixbuf part doesn't.
    read = wallcolour.read_pixels if importlib.util.find_spec("PySide6") else wallcolour._pixbuf_pixels
    with monkeypatch.context() as m:
        m.setitem(sys.modules, "gi", gi)
        m.setitem(sys.modules, "gi.repository", repo)
        assert read(str(pic)) == [(200, 40, 40), (10, 20, 30)]
    assert calls["scale"] == (64, 32, True)          # scaled down while decoding
    with monkeypatch.context() as m:                   # no gi at all: unreadable, not a crash
        m.setitem(sys.modules, "gi", None)
        assert read(str(pic)) is None
