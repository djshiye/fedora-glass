"""The login and lock screen's look since 1.8.0 (a soft sky, a thin clock, a big picture): what of it
lives outside the Shell. The app's preview shows the real numbers, a bold clock from before becomes
thin once, and the preview knows the user's name and picture."""
import json
import re
from pathlib import Path

import pytest

from fedoraglass import looks
from fedoraglass import settings as sm

ROOT = Path(__file__).resolve().parent.parent / "fedoraglass"
JS = (ROOT / "data/extension/liquid-glass@djshiye.github.io/locklook.js").read_text()
QML = (ROOT / "gui/qml/FedoraGlass/LockPreview.qml").read_text()


def _js(name: str) -> float:
    """The number behind `const NAME = ...` in locklook.js."""
    m = re.search(rf"^(?:export )?const (?:\w+ = [\d.]+, )*{name} = ([\d.]+)", JS, re.M)
    assert m, name
    return float(m[1])


def _qml(prop: str) -> dict[str, float]:
    """The numbers of `readonly property var PROP: ({ NAME: number, ... })` in the preview."""
    body = re.search(rf"readonly property var {prop}: \(\{{(.*?)\}}\)", QML, re.S)[1]
    return {k: float(v) for k, v in re.findall(r"(\w+): (-?[\d.]+)", body)}


# ---- the app's preview -------------------------------------------------------------------

def test_the_preview_puts_everything_where_the_real_screens_have_it():
    at = _qml("at")
    assert len(at) == 15 and at == {name: _js(name) for name in at}


def test_the_previews_small_panes_are_the_real_glass():
    real = re.search(r"const slab = \(top = ([\d.]+), bottom = ([\d.]+), line = ([\d.]+), light = ([\d.]+)\)", JS)
    assert _qml("slab") == dict(zip(("top", "bottom", "line", "light"), map(float, real.groups()), strict=True))
    # The sum that takes some of the sky away first, in both languages.
    assert "const all = 1 - (1 - SMOKE) * (1 - white), grey = Math.round(255 * white / all);" in JS
    assert "const all = 1 - (1 - root.at.SMOKE) * (1 - white), grey = white / all" in QML


@pytest.mark.parametrize("cut", ["thin", "bold"])
def test_the_previews_clock_is_as_big_as_on_a_1080_px_screen(cut):
    size = float(re.search(rf"^    {cut}: \{{time: .*, size: (\d+)\}},$", JS, re.M)[1])
    share = max(0.65, min(1.25, 1080 / 1152))
    assert "Math.max(0.65, Math.min(1.25, (Number.isFinite(screen) ? screen : 1080) / 1152))" in JS
    shown = float(re.search(rf"\b{cut}:\s+\{{ time: ([\d.]+)", QML)[1])
    assert shown == round(size * share)


def test_the_previews_sheet_darkens_and_tints_as_the_real_one():
    assert "brightness: 1 - 0.94 * dark * dark, tint: [r, g, b, 2.5 * a * a]" in JS
    assert "function sheetBright(dim) { return 1 - 0.94 * dim * dim }" in QML
    assert "function sheetTint(tint) { return 2.5 * Math.pow(tint * 0.4, 2) }" in QML


# ---- the bold clock was only the old default ----------------------------------------------

def _file(tmp_path, data: dict) -> Path:
    p = tmp_path / "liquid-glass/settings.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data))
    return p


def test_a_bold_clock_from_before_becomes_thin_once(tmp_path):
    p = _file(tmp_path, {"lock_clock": "bold", "login_clock": "bold", "lock_blur": 40})
    s = sm.load(p)
    assert (s.lock_clock, s.login_clock, s.lock_blur) == ("thin", "thin", 40)
    # Picked again after the update, it is a choice and stays.
    s.lock_clock = "bold"
    sm.save(s, p)
    assert json.loads(p.read_text())["defaults"] == sm.DEFAULTS_NOW
    again = sm.load(p)
    assert (again.lock_clock, again.login_clock) == ("bold", "thin")


@pytest.mark.parametrize("clock", ["gnome", "thin"])
def test_another_clock_from_before_was_a_choice_and_stays(tmp_path, clock):
    s = sm.load(_file(tmp_path, {"lock_clock": clock, "login_clock": clock}))
    assert (s.lock_clock, s.login_clock) == (clock, clock)


@pytest.mark.parametrize("mark, clock", [(sm.DEFAULTS_NOW, "bold"), (sm.DEFAULTS_NOW + 5, "bold"),
                                         (1, "thin"), ("2", "thin"), (True, "thin"), (None, "thin")])
def test_only_a_real_mark_says_which_defaults_a_file_knew(tmp_path, mark, clock):
    p = _file(tmp_path, {"lock_clock": "bold", "defaults": mark})
    assert sm.load(p).lock_clock == clock
    # A newer version's mark is written back with its settings.
    sm.save(sm.load(p), p)
    assert json.loads(p.read_text())["defaults"] == (mark if mark == sm.DEFAULTS_NOW + 5 else sm.DEFAULTS_NOW)


def test_go_back_after_the_update_brings_a_picked_bold_clock_back(tmp_path):
    p = tmp_path / "liquid-glass/settings.json"
    sm.save_previous(sm.Settings(lock_clock="bold"), 1.0, path=p)
    assert sm.load_previous(p).settings.lock_clock == "bold"


def test_a_look_saved_with_the_old_default_says_nothing_about_the_clock():
    def file(**more):
        return json.dumps({"format": looks.FORMAT, "version": looks.VERSION, "name": "Mine",
                           "settings": {"lock_clock": "bold", "frost": 0.4}, **more}).encode()
    assert looks.parse(file())[1] == {"frost": 0.4}
    assert looks.parse(file(defaults=sm.DEFAULTS_NOW))[1] == {"lock_clock": "bold", "frost": 0.4}


# ---- the user's name and picture -----------------------------------------------------------

@pytest.fixture
def backend(tmp_path, monkeypatch):
    # No application object here: these two only read files and a name, and a QCoreApplication left
    # behind makes the next window test in the same process stop hard (Qt wants its own kind).
    pytest.importorskip("PySide6")
    from fedoraglass.gui import backend as bk
    monkeypatch.setattr(bk, "USER_PICTURES", tmp_path / "icons")

    class Env:
        home = tmp_path / "home"
    b = bk.Backend.__new__(bk.Backend)
    b._env = Env()
    monkeypatch.setattr(bk.Backend, "userName", "dino/../x")
    return b


def test_the_preview_shows_the_picture_gnome_shows(backend, tmp_path):
    picture = type(backend).userPicture.fget
    assert picture(backend) == ""
    (tmp_path / "home").mkdir()
    (tmp_path / "home/.face").write_bytes(b"x")
    assert picture(backend).endswith("/home/.face") and picture(backend).startswith("file://")
    # The one chosen in GNOME's Settings wins, and a login name is never a way out of its folder.
    (tmp_path / "icons").mkdir()
    (tmp_path / "icons/dino_.._x").write_bytes(b"x")
    assert picture(backend).endswith("/icons/dino_.._x")


@pytest.mark.parametrize("gecos, shown", [("Dino,,,", "Dino"), ("Ana Example,room 4", "Ana Example"), ("", "login"), (" ,x", "login")])
def test_the_preview_shows_the_name_gnome_shows(backend, monkeypatch, gecos, shown):
    import pwd
    monkeypatch.setattr(type(backend), "userName", "login")
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: type("P", (), {"pw_gecos": gecos})())
    assert type(backend).fullName.fget(backend) == shown

    def nobody(uid):
        raise KeyError(uid)
    monkeypatch.setattr(pwd, "getpwuid", nobody)
    assert type(backend).fullName.fget(backend) == "login"
