"""Bug hunt 3, the watcher: a slideshow wallpaper is still followed after the clock is set
back (a dual-boot PC whose clock is put right after login, or a hand-set time)."""
from __future__ import annotations

from fedoraglass import settings as settings_mod
from fedoraglass import wallcolour
from tests.test_slideshow_follow import slideshow  # noqa: F401 - the fixture
from tests.test_watch_wallpaper import BLUE, RED


class Mono:
    """The watcher's own clock (time.monotonic): it only moves on while the PC runs."""
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _tint() -> str:
    return settings_mod.load_checked().settings.tint


def test_a_slideshow_is_followed_after_the_clock_is_set_back(slideshow):  # noqa: F811
    clock, eng, w = slideshow
    mono = Mono()
    w.clock = mono
    w.start()
    assert _tint() == wallcolour.as_tint(RED)
    # The clock goes back a day (two hours a loop: GNOME shows the same slide as before).
    clock.now -= 86400
    for _ in range(31):                 # half an hour of polls, a minute apart
        clock.now += 60
        mono.now += 60
        w.poll()
    assert _tint() == wallcolour.as_tint(BLUE), "blue shows by now, as GNOME times it by the clock"


def test_after_a_suspend_the_wall_clock_still_counts(slideshow):  # noqa: F811
    """Suspended, the watcher's own clock stands still and the wall clock moves on."""
    clock, eng, w = slideshow
    mono = Mono()
    w.clock = mono
    w.start()
    clock.now += 1900                   # a suspend of half an hour
    mono.now += 1
    w.poll()
    assert _tint() == wallcolour.as_tint(BLUE)
