"""A slideshow wallpaper (.xml): GNOME shows its pictures in turn without touching the
wallpaper keys, so the glass colour followed only the first picture. The picture shown now
is worked out as GNOME does, and the watcher looks again when the next one is due."""
from __future__ import annotations

import time
import types

import pytest

from fedoraglass import __main__ as cli
from fedoraglass import settings as settings_mod
from fedoraglass import wallcolour
from fedoraglass.settings import Settings
from tests.test_watch_wallpaper import BLUE, RED, Eng, _pic, _reader

START = (2020, 1, 1, 0, 0, 0)


def _start_xml(fields=START) -> str:
    return "<starttime>" + "".join(
        f"<{k}>{v}</{k}>" for k, v in zip(("year", "month", "day", "hour", "minute", "second"), fields)) + "</starttime>"


def _static(secs, pic) -> str:
    return f"<static><duration>{secs}</duration><file>{pic}</file></static>"


def _fade(secs, a, b) -> str:
    return f'<transition type="overlay"><duration>{secs}</duration><from>{a}</from><to>{b}</to></transition>'


def _show(path, *slides, start=START):
    path.write_text("<background>" + _start_xml(start) + "".join(slides) + "</background>")
    return str(path)


@pytest.fixture
def pics(tmp_path):
    red, blue = tmp_path / "red.png", tmp_path / "blue.png"
    red.write_bytes(b"red")
    blue.write_bytes(b"blue")
    return tmp_path, str(red), str(blue)


def at(secs: float) -> float:
    return time.mktime((*START, 0, 0, -1)) + secs


def test_the_picture_shown_now_and_when_the_next_one_comes(pics):
    d, red, blue = pics
    xml = _show(d / "show.xml", _static(100, red), _fade(20, red, blue), _static(100, blue), _fade(20, blue, red))
    assert wallcolour.slideshow_now(xml, at(50)) == (red, 60), "red until half way through the fade"
    assert wallcolour.slideshow_now(xml, at(109)) == (red, 1)
    assert wallcolour.slideshow_now(xml, at(115)) == (blue, 115)
    assert wallcolour.slideshow_now(xml, at(240 * 7 + 50)) == (red, 60), "the slides loop"
    assert wallcolour.slideshow_now(xml, at(-10)) == (red, 120), "before the start: as GNOME, from the end"


def test_a_slideshow_with_one_picture_never_changes(pics):
    d, red, _ = pics
    xml = _show(d / "one.xml", _static(100, red), _fade(5, red, red), _static(50, red))
    assert wallcolour.slideshow_now(xml, at(10)) == (red, None)


def test_the_largest_size_of_a_slide_is_taken(pics):
    d, red, blue = pics
    sized = (f'<static><duration>60</duration><file><size width="640" height="480">{blue}</size>'
             f'<size width="3840" height="2160">{red}</size></file></static>')
    xml = _show(d / "sized.xml", sized, _static(60, blue))
    assert wallcolour.slideshow_now(xml, at(5)) == (red, 55)


def test_slideshows_that_say_nothing_useful(pics, tmp_path):
    d, red, blue = pics
    assert wallcolour.slideshow_now(str(tmp_path / "missing.xml")) == ("", None)
    broken = tmp_path / "broken.xml"
    broken.write_text("<background><static>")
    assert wallcolour.slideshow_now(str(broken)) == ("", None)
    no_time = _show(d / "zero.xml", _static(0, red), _static(0, blue))
    assert wallcolour.slideshow_now(no_time, at(5)) == (red, None), "no durations: the first picture"
    gone = _show(d / "gone.xml", _static(60, str(d / "deleted.png")), _static(60, blue))
    assert wallcolour.slideshow_now(gone, at(5)) == ("", 55)
    nested = _show(d / "nested.xml", _static(60, str(d / "other.xml")), _static(60, blue))
    (d / "other.xml").write_text("<background/>")
    assert wallcolour.slideshow_now(nested, at(5)) == ("", 55), "never another slideshow"
    relative = _show(d / "rel.xml", _static(60, "red.png"), _static(60, blue))
    assert wallcolour.slideshow_now(relative, at(5))[0] == ""
    assert wallcolour.slideshow_picture(_show(d / "first.xml", _static(60, red), _static(60, blue))) == red


def test_each_slide_is_a_new_picture_and_its_colours_are_taken(pics):
    d, red, blue = pics
    xml = _show(d / "show.xml", _static(100, red), _static(100, blue))
    assert wallcolour.picture_key(xml, at(10)) == wallcolour.picture_key(xml, at(90))
    assert wallcolour.picture_key(xml, at(10)) != wallcolour.picture_key(xml, at(110))
    assert wallcolour.picture_key(red) in wallcolour.picture_key(xml, at(10))
    read = _reader({"red.png": RED, "blue.png": BLUE})
    now = time.time()
    shown, _ = wallcolour.slideshow_now(xml, now)
    c = wallcolour.colours_of(xml, read)
    assert c["tint"] == wallcolour.as_tint(RED if shown == red else BLUE)


# ---- the watcher follows the slides ------------------------------------------------------
class Clock:
    def __init__(self):
        self.now = time.time()

    def time(self):
        return self.now


@pytest.fixture
def slideshow(fake_env, monkeypatch):
    """GNOME shows a slideshow: red for 30 more minutes, then blue for an hour, and so on."""
    clock = Clock()
    monkeypatch.setattr(wallcolour, "time", types.SimpleNamespace(time=clock.time, mktime=time.mktime))
    monkeypatch.setattr(cli, "disk_version", lambda: None)
    red, blue = _pic(fake_env.home, "red.png"), _pic(fake_env.home, "blue.png")
    begun = time.localtime(clock.now - 1800)        # red began half an hour ago
    xml = _show(fake_env.home / "Pictures/show.xml", _static(3600, red), _static(3600, blue),
                start=begun[:6])
    fake_env.gs[("org.gnome.desktop.background", None)] = {
        "picture-uri": f"'file://{xml}'", "picture-uri-dark": f"'file://{xml}'"}
    settings_mod.save(Settings(tint_from_wallpaper=True))
    monkeypatch.setattr(cli, "update_after_upgrade", lambda *a, **k: False)
    monkeypatch.setattr(cli, "finish_pending", lambda *a, **k: True)
    eng = Eng(fake_env)
    w = cli.Watcher(eng)
    w.wall_clock = clock.time
    w.read_pixels = _reader({"red.png": RED, "blue.png": BLUE})
    return clock, eng, w


def _tint() -> str:
    return settings_mod.load_checked().settings.tint


def test_the_watcher_follows_each_picture_of_a_slideshow(slideshow):
    clock, eng, w = slideshow
    w.start()
    assert _tint() == wallcolour.as_tint(RED)
    assert w.slide_at == pytest.approx(clock.now + 1801)
    clock.now += 1700
    w.poll()
    assert len(eng.applied) == 1, "red still shows: nothing to do yet"
    clock.now += 101                    # GNOME shows blue now; the next minute's poll sees it
    w.poll()
    assert _tint() == wallcolour.as_tint(BLUE)
    assert [a["tint"] for a in eng.applied] == [wallcolour.as_tint(RED), wallcolour.as_tint(BLUE)]
    assert w.slide_at == pytest.approx(clock.now + 3600)
    clock.now += 3600
    w.poll()
    assert _tint() == wallcolour.as_tint(RED), "and round again"


def test_a_quick_slideshow_is_followed_at_most_every_ten_minutes(fake_env, monkeypatch, slideshow):
    clock, eng, w = slideshow
    red, blue = fake_env.home / "Pictures/red.png", fake_env.home / "Pictures/blue.png"
    xml = _show(fake_env.home / "Pictures/show.xml", _static(60, red), _static(60, blue),
                start=time.localtime(clock.now - 30)[:6])
    w.plan_slide(xml)
    assert w.slide_at == pytest.approx(clock.now + cli.SLIDE_MIN_S)


def test_no_slideshow_no_timer(slideshow, fake_env):
    clock, eng, w = slideshow
    w.start()
    plain = _pic(fake_env.home, "blue.png")
    fake_env.gs[("org.gnome.desktop.background", None)] = {
        "picture-uri": f"'file://{plain}'", "picture-uri-dark": f"'file://{plain}'"}
    w.changed({cli.WALLPAPER})
    assert w.slide_at is None and _tint() == wallcolour.as_tint(BLUE)


def test_after_restore_original_the_slides_are_left_alone(slideshow):
    clock, eng, w = slideshow
    w.start()
    eng.on = False
    clock.now += 1801
    w.poll()
    assert _tint() == wallcolour.as_tint(RED) and len(eng.applied) == 1
    assert w.slide_at is None, "no more looks until something changes"


def test_matching_turned_on_in_the_app_follows_the_slideshow_from_then_on(slideshow):
    """The watcher started with a look that didn't follow the wallpaper, so it planned
    nothing. Then the app's Apply turns "match my wallpaper" on (and takes the picture
    shown then): the slides are followed from the next poll, not from the next login."""
    from dataclasses import replace
    clock, eng, w = slideshow
    settings_mod.save(replace(settings_mod.load_checked().settings, tint_from_wallpaper=False))
    w = cli.Watcher(eng)
    w.wall_clock = clock.time
    w.read_pixels = _reader({"red.png": RED, "blue.png": BLUE})
    w.start()
    assert w.slide_at is None and eng.applied == []
    on = replace(settings_mod.load_checked().settings, tint_from_wallpaper=True)
    settings_mod.save(replace(on, tint=wallcolour.as_tint(RED),
                              wallpaper_match=wallcolour.mark(wallcolour.picture_key(
                                  wallcolour.wallpaper_path(eng.env, True)), True)))
    w.poll()
    assert eng.applied == [], "the app took the picture shown: nothing to read or apply"
    assert w.slide_at == pytest.approx(clock.now + 1801)
    clock.now += 1801
    w.poll()
    assert _tint() == wallcolour.as_tint(BLUE)


def test_a_poll_with_nothing_saved_reads_nothing(slideshow, monkeypatch):
    clock, eng, w = slideshow
    plain = settings_mod.load_checked().settings
    settings_mod.save(plain.__class__(**{**plain.__dict__, "tint_from_wallpaper": False}))
    w = cli.Watcher(eng)
    w.start()
    looked = []
    monkeypatch.setattr(w, "changed", lambda got, **k: looked.append(got))
    for _ in range(5):
        w.poll()
    assert looked == [], "a stat a minute, nothing more"
