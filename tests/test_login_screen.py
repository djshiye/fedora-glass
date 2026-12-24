"""Glass on the login screen (fedoraglass/login_screen.py), the only part that runs as root.

The apply/undo tests build a small theme file with the real GLib tools in a temporary
folder that stands in for /usr/share/gnome-shell, so nothing outside it is touched.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from fedoraglass import login_screen as ls
from tests.ci_guard import required

TOOLS = shutil.which("gresource") and shutil.which("glib-compile-resources")
needs_tools = pytest.mark.skipif(not TOOLS, reason="needs gresource and glib-compile-resources")


def test_ci_has_the_glib_tools_so_the_tests_below_do_not_skip():
    """Where CI says the tools are installed (FEDORAGLASS_REQUIRE=glib: Ubuntu libglib2.0-bin
    and libglib2.0-dev-bin, Fedora glib2-devel), their absence is a failure, not a skip."""
    if not required("glib"):
        pytest.skip("not a CI run that installs the GLib tools")
    assert shutil.which("gresource"), "gresource is missing: install libglib2.0-bin / glib2"
    assert shutil.which("glib-compile-resources"), "glib-compile-resources is missing: install libglib2.0-dev-bin / glib2-devel"

GDM = "#lockDialogGroup { background-color: #222226; }\n"
OTHER = b"<svg xmlns='http://www.w3.org/2000/svg'/>"


DARK = ".login-dialog { color: #ffffff; }\n#lockDialogGroup { background-color: #222226; }\n"
LIGHT = ".login-dialog { color: #000000; }\n"


def make_theme(path: Path, gdm: str | None = GDM) -> None:
    """A theme file like Ubuntu's (with gdm.css), or like upstream GNOME 49+ and Fedora
    (gdm=None: the login screen reads gnome-shell-dark.css or -light.css)."""
    src = path.parent / "src"
    (src / "org/gnome/shell/theme").mkdir(parents=True, exist_ok=True)
    css = {"gdm.css": gdm} if gdm is not None else {"gnome-shell-dark.css": DARK, "gnome-shell-light.css": LIGHT}
    for name, text in css.items():
        (src / "org/gnome/shell/theme" / name).write_text(text)
    (src / "org/gnome/shell/theme/icon.svg").write_bytes(OTHER)
    xml = src / "t.xml"
    files = "".join(f"<file>org/gnome/shell/theme/{n}</file>" for n in css)
    xml.write_text(f'<gresources><gresource prefix="/">{files}'
                   '<file compressed="true">org/gnome/shell/theme/icon.svg</file></gresource></gresources>')
    subprocess.run(["glib-compile-resources", f"--sourcedir={src}", f"--target={path}", str(xml)], check=True)


@pytest.fixture
def dirs(tmp_path):
    shell, state = tmp_path / "gnome-shell", tmp_path / "state"
    shell.mkdir()
    make_theme(shell / "gnome-shell-theme.gresource")
    return str(shell), str(state)


def gdm_css(shell_dir: str) -> str:
    return ls.extract(ls.target(shell_dir), ls.GDM_CSS).decode()


# ---- values and the look ------------------------------------------------------------
@pytest.mark.parametrize("bad", [("3584e4", "#203050", 0.5), ("#3584e4", "#20305", 0.5), ("#3584e4", "#203050", 1.5),
                                 ("#3584e4", "#203050", "nan"), ("#3584e4}", "#203050", 0.5),
                                 ("#3584e4", "#203050; } * { color: red", 0.5), ("#3584e4", "#203050", -0.1)])
def test_only_checked_colours_and_numbers_reach_the_css(bad):
    with pytest.raises(ls.LoginScreenError):
        ls.css(*bad)


@pytest.mark.parametrize("frost", [0, 0.45, 1])
def test_css_is_one_marked_block_of_plain_rules(frost):
    text = ls.css("#3584E4", "#6a3fb5", frost)
    assert text.count(ls.MARK_START) == 1 and text.count(ls.MARK_END) == 1
    assert text.count("{") == text.count("}")
    assert "#3584e4" in text and "url(" not in text and "@import" not in text
    # Every pane stays faint white glass, so GNOME's white text keeps its contrast.
    alphas = [float(a) for a in __import__("re").findall(r"rgba\(255, 255, 255, ([0-9.]+)\)", text)]
    assert alphas and max(alphas) <= 0.30


def test_an_old_block_is_replaced_not_stacked():
    once = GDM + ls.css("#3584e4", "#6a3fb5", 0.4)
    assert ls.strip_block(once) == GDM
    assert ls.strip_block(GDM) == GDM


def test_the_theme_file_must_stay_in_the_shell_folder(tmp_path):
    shell = tmp_path / "gnome-shell"
    shell.mkdir()
    (shell / "gdm-theme.gresource").symlink_to(tmp_path / "elsewhere.gresource")
    with pytest.raises(ls.LoginScreenError):
        ls.target(str(shell))
    (shell / "gdm-theme.gresource").unlink()
    (shell / "gdm-theme.gresource").symlink_to("gnome-shell-theme.gresource")    # Ubuntu's way
    assert ls.target(str(shell)) == str((shell / "gnome-shell-theme.gresource").resolve())


def test_needs_root_and_takes_no_paths(capsys):
    if os.geteuid() == 0:
        pytest.skip("running as root")
    assert ls.main(["x", "apply", "#3584e4", "#6a3fb5", "0.4"]) == 77
    assert ls.main(["x", "undo"]) == 77
    assert ls.main(["x", "refresh"]) == 77
    assert ls.main(["x", "status", "/etc/shadow"]) == 77      # no extra arguments, ever
    assert ls.main(["x", "status"]) == 0


def test_runs_with_only_the_standard_library():
    """pkexec runs it as root with python3 -I -S: no fedoraglass, no site packages."""
    src = Path(ls.__file__).read_text()
    assert src.startswith("#!/usr/bin/python3 -IS\n")
    imports = {l.split()[1].split(".")[0] for l in src.splitlines() if l.startswith(("import ", "from "))}
    assert imports <= {"__future__", "fcntl", "hashlib", "json", "os", "re", "shutil", "subprocess", "sys", "tempfile", "time"}


# ---- apply and undo -------------------------------------------------------------------
@needs_tools
def test_apply_changes_only_gdm_css_and_undo_restores_every_byte(dirs):
    shell, state = dirs
    path = ls.target(shell)
    before = Path(path).read_bytes()
    assert ls.status(shell, state) == "off"
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    assert ls.status(shell, state) == "on"
    assert gdm_css(shell).startswith(GDM) and ls.MARK_START in gdm_css(shell)
    assert ls.extract(path, "/org/gnome/shell/theme/icon.svg") == OTHER
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o644
    # Turning it on again with other colours starts from the original: one block.
    ls.apply("#e62d42", "#203050", 1, shell, state)
    assert gdm_css(shell).count(ls.MARK_START) == 1 and "#e62d42" in gdm_css(shell)
    assert ls.undo(shell, state) == "the normal login screen is back"
    assert Path(path).read_bytes() == before
    assert ls.status(shell, state) == "off" and not os.listdir(state)
    assert ls.undo(shell, state) == "it was already off"


@needs_tools
def test_after_a_gnome_update_undo_leaves_the_new_file_alone(dirs, tmp_path):
    shell, state = dirs
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    make_theme(tmp_path / "new.gresource", gdm=GDM + "/* GNOME 50.2 */\n")
    shutil.copyfile(tmp_path / "new.gresource", ls.target(shell))      # what dnf does
    new = Path(ls.target(shell)).read_bytes()
    assert ls.status(shell, state) == "undone"
    assert "already" in ls.undo(shell, state)
    assert Path(ls.target(shell)).read_bytes() == new


@needs_tools
def test_never_saves_a_changed_file_as_the_original(dirs):
    shell, state = dirs
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    os.unlink(os.path.join(state, ls.BACKUP))
    with pytest.raises(ls.LoginScreenError, match="reinstall"):
        ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    with pytest.raises(ls.LoginScreenError, match="reinstall"):
        ls.undo(shell, state)


@needs_tools
def test_a_bad_theme_file_changes_nothing(dirs):
    shell, state = dirs
    path = ls.target(shell)
    Path(path).write_bytes(b"not a resource file")
    with pytest.raises(ls.LoginScreenError):
        ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    assert Path(path).read_bytes() == b"not a resource file"
    assert ls.status(shell, state) == "off"


@needs_tools
def test_state_file_holds_only_hashes_and_the_three_values(dirs):
    shell, state = dirs
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    s = json.loads(Path(state, ls.STATE).read_text())
    assert set(s) == {"original", "written", "target", "look", "shared", "values"}
    assert all(len(s[k]) == 64 for k in ("original", "written", "look"))
    assert s["shared"] is False                     # this test theme has gdm.css
    assert s["values"] == ["#3584e4", "#6a3fb5", 0.4]


# ---- refresh: the package's step after an update of Everglass ---------------------
def _old_rules(state):
    """Pretend an older Everglass put the glass in (other rules, so another look)."""
    p = Path(state, ls.STATE)
    s = json.loads(p.read_text())
    s["look"] = "0" * 64
    p.write_text(json.dumps(s))
    return s


@needs_tools
def test_refresh_brings_old_login_glass_up_to_date_with_the_last_applied_values(dirs):
    shell, state = dirs
    ls.apply("#e62d42", "#203050", 0.7, shell, state)
    first = Path(ls.target(shell)).read_bytes()
    assert ls.refresh(shell, state) == "up to date"
    assert Path(ls.target(shell)).read_bytes() == first          # nothing rewritten
    _old_rules(state)
    assert not ls.up_to_date("#e62d42", "#203050", 0.7, state)
    assert ls.refresh(shell, state) == "updated"
    assert ls.up_to_date("#e62d42", "#203050", 0.7, state)
    assert ls.status(shell, state) == "on"
    css = gdm_css(shell)
    assert css.count(ls.MARK_START) == 1 and "#e62d42" in css   # same colours, one block
    # And undo still brings back GNOME's own file afterwards.
    ls.undo(shell, state)
    assert ls.MARK_START not in gdm_css(shell)


@needs_tools
def test_refresh_never_turns_the_glass_on(dirs, tmp_path):
    shell, state = dirs
    before = Path(ls.target(shell)).read_bytes()
    assert ls.refresh(shell, state) == "off"                     # never turned on
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    ls.undo(shell, state)
    assert ls.refresh(shell, state) == "off"                     # the user turned it off
    assert Path(ls.target(shell)).read_bytes() == before
    # A GNOME update put its own file back: that stays (the app offers to turn it on again).
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    make_theme(tmp_path / "new.gresource", gdm=GDM + "/* GNOME 50.2 */\n")
    shutil.copyfile(tmp_path / "new.gresource", ls.target(shell))
    _old_rules(state)
    assert ls.refresh(shell, state) == "off"
    assert Path(ls.target(shell)).read_bytes() == (tmp_path / "new.gresource").read_bytes()


@needs_tools
@pytest.mark.parametrize("values", [None, ["#3584e4", "#6a3fb5"], ["/etc/shadow", "#6a3fb5", 0.4],
                                    ["#3584e4", "#6a3fb5", 9], "#3584e4"])
def test_refresh_without_good_saved_values_changes_nothing(dirs, values):
    """Glass turned on by an older version kept no values; a changed state file is not trusted."""
    shell, state = dirs
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    s = _old_rules(state)
    if values is None:
        del s["values"]
    else:
        s["values"] = values
    Path(state, ls.STATE).write_text(json.dumps(s))
    on = Path(ls.target(shell)).read_bytes()
    try:
        assert ls.refresh(shell, state) == "no saved values"
    except ls.LoginScreenError:
        pass
    assert Path(ls.target(shell)).read_bytes() == on


@needs_tools
def test_knows_when_the_login_glass_is_out_of_date(dirs):
    """1.5.9: the login screen kept the look from when its glass was turned on, through
    Apply and through app updates (1.5.7's compact password prompt never reached it)."""
    shell, state = dirs
    assert not ls.up_to_date("#3584e4", "#6a3fb5", 0.4, state)          # off
    ls.apply("#3584e4", "#6a3fb5", "0.400", shell, state)
    assert ls.up_to_date("#3584e4", "#6a3fb5", 0.4, state)
    assert not ls.up_to_date("#3584e4", "#6a3fb5", 0.7, state)          # other frost
    assert not ls.up_to_date("#e62d42", "#6a3fb5", 0.4, state)          # other accent
    # Glass put on by an older version has no record of its look: out of date.
    p = Path(state, ls.STATE)
    s = json.loads(p.read_text())
    del s["look"]
    p.write_text(json.dumps(s))
    assert not ls.up_to_date("#3584e4", "#6a3fb5", 0.4, state)
    # Rules that changed in a newer version: out of date too.
    s["look"] = "0" * 64
    p.write_text(json.dumps(s))
    assert not ls.up_to_date("#3584e4", "#6a3fb5", 0.4, state)


@needs_tools
def test_fedora_theme_without_gdm_css_gets_glass_in_its_dark_and_light_sheets(tmp_path):
    """GNOME 49+ (Fedora 44) dropped gdm.css: 1.5.0 said "the theme file has no gdm.css"."""
    shell, state = tmp_path / "gnome-shell", tmp_path / "state"
    shell.mkdir()
    make_theme(shell / "gnome-shell-theme.gresource", gdm=None)
    shell, state = str(shell), str(state)
    path = ls.target(shell)
    before = Path(path).read_bytes()
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    assert ls.status(shell, state) == "on"
    for name, orig in (("gnome-shell-dark.css", DARK), ("gnome-shell-light.css", LIGHT)):
        text = ls.extract(path, f"/org/gnome/shell/theme/{name}").decode()
        assert text.startswith(orig) and text.count(ls.MARK_START) == 1
        block = text[len(orig):]
        # The desktop reads these sheets too: every rule only matches the login screen,
        # except the backdrop of every screen, which the desktop's lock screen covers
        # with the wallpaper: there only its colour may change.
        rules = __import__("re").findall(r"([^{}]+)\{([^{}]*)\}", block.split(ls.MARK_START, 1)[1])
        for sel, body in rules:
            if sel.strip() == "#lockDialogGroup":
                props = {p.split(":")[0].strip() for p in body.split(";") if p.strip()}
                assert props <= {"background-color", "background-gradient-direction",
                                 "background-gradient-start", "background-gradient-end"}, props
                continue
            assert all(".login-dialog" in part for part in sel.split(",")), sel
    assert ls.extract(path, "/org/gnome/shell/theme/icon.svg") == OTHER
    ls.apply("#e62d42", "#203050", 1, shell, state)       # again: still one block
    assert ls.extract(path, "/org/gnome/shell/theme/gnome-shell-dark.css").decode().count(ls.MARK_START) == 1
    assert ls.undo(shell, state) == "the normal login screen is back"
    assert Path(path).read_bytes() == before


@needs_tools
def test_a_theme_file_with_no_login_sheet_changes_nothing(tmp_path):
    shell = tmp_path / "gnome-shell"
    shell.mkdir()
    src = tmp_path / "src" / "org/gnome/shell/theme"
    src.mkdir(parents=True)
    (src / "pad-osd.css").write_text("x {}\n")
    xml = tmp_path / "src" / "t.xml"
    xml.write_text('<gresources><gresource prefix="/"><file>org/gnome/shell/theme/pad-osd.css</file></gresource></gresources>')
    subprocess.run(["glib-compile-resources", f"--sourcedir={tmp_path / 'src'}",
                    f"--target={shell / 'gnome-shell-theme.gresource'}", str(xml)], check=True)
    before = (shell / "gnome-shell-theme.gresource").read_bytes()
    with pytest.raises(ls.LoginScreenError, match="no style sheet for the login screen"):
        ls.apply("#3584e4", "#6a3fb5", 0.4, str(shell), str(tmp_path / "state"))
    assert (shell / "gnome-shell-theme.gresource").read_bytes() == before


def test_every_screen_gets_the_glass_backdrop_not_only_the_main_one():
    """1.5.1 on Fedora: the glow was on the login dialog, which only fills the main screen.
    1.5.2 then lit only the main screen with a spotlight; every screen must look the same."""
    for shared in (False, True):
        block = ls.css("#3584e4", "#6a3fb5", 0.4, shared=shared)
        # #lockDialogGroup spans every screen: a top-to-bottom tint looks the same on each
        # (a radial glow there would centre on the seam between two screens).
        group = block.split("#lockDialogGroup {", 1)[1].split("}", 1)[0]
        assert "background-gradient-direction: vertical" in group
        assert "radial" not in group
        # The login dialog (main screen only) draws nothing of its own: no spotlight.
        assert "radial" not in block
        dialog = block.split(".login-dialog {", 1)[1].split("}", 1)[0]
        assert "background-color: transparent" in dialog
        assert "background-gradient-direction: none" in dialog


def test_a_users_picture_has_no_gradient_on_it():
    # GNOME Shell draws either a gradient or a picture as a background, never both: with
    # the glass gradient on it, a user's picture was a plain grey disc.
    block = ls.css("#1e1e2a", "#3584e4", 0.35)
    rule = block.split(".login-dialog .user-widget .user-icon.user-avatar {", 1)[1].split("}", 1)[0]
    assert "background-gradient-direction: none;" in rule


def test_password_prompt_is_compact_with_no_box_behind_it():
    """1.5.6 drew one big flat card around the picture, the name and the password field."""
    import re
    block = ls.css("#3584e4", "#6a3fb5", 0.4, shared=True)
    layout = block.split(".login-dialog .login-dialog-prompt-layout {", 1)[1].split("}", 1)[0]
    assert "background-color: transparent" in layout and "box-shadow: none" in layout
    assert "border-width: 0" in layout
    width = float(re.search(r"\bwidth: ([0-9.]+)em", layout).group(1))
    assert width < 25                               # GNOME's own is 25em
    entry = block.split(".login-dialog .login-dialog-prompt-entry {", 1)[1].split("}", 1)[0]
    assert "border-radius: 999px" in entry          # a pill
    assert "background-gradient-direction: vertical" in entry


def test_every_rule_only_touches_the_login_screen():
    """The block also goes into the desktop's own style sheet on Fedora: nothing in it may
    restyle the desktop or its lock screen."""
    body = ls.css("#3584e4", "#6a3fb5", 0.4, shared=True).split(ls.MARK_START, 1)[1].split(ls.MARK_END, 1)[0]
    for rule in body.split("}")[:-1]:
        selectors = rule.split("{", 1)[0]
        for sel in selectors.split(","):
            sel = sel.strip()
            assert sel.startswith(".login-dialog") or sel == "#lockDialogGroup", sel


# ---- stopped half way, and two at once ------------------------------------------------
def _stop_at(monkeypatch, name, call=1):
    """Make the `call`-th call of ls.<name> fail as a power cut or a kill would."""
    real, calls = getattr(ls, name), []

    def stop(*a, **k):
        calls.append(1)
        if len(calls) == call:
            raise OSError(5, "stopped here")
        return real(*a, **k)
    monkeypatch.setattr(ls, name, stop)


@needs_tools
def test_stopped_before_the_file_changes_leaves_it_off(dirs, monkeypatch):
    shell, state = dirs
    before = Path(ls.target(shell)).read_bytes()
    _stop_at(monkeypatch, "_write_into")
    with pytest.raises(OSError):
        ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    monkeypatch.undo()
    assert Path(ls.target(shell)).read_bytes() == before
    assert ls.status(shell, state) == "off"
    assert ls.undo(shell, state) == "it was already off" and not os.listdir(state)
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    assert ls.status(shell, state) == "on"


@needs_tools
def test_stopped_after_the_file_changed_is_on_and_undo_works(dirs, monkeypatch):
    """1.5.22 replaced GNOME's file before it wrote the state file: stopped in between, the
    glass was in with no record, status said off and undo refused."""
    shell, state = dirs
    before = Path(ls.target(shell)).read_bytes()
    _stop_at(monkeypatch, "_save_state", call=2)       # the confirm after the write
    with pytest.raises(OSError):
        ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    monkeypatch.undo()
    assert ls.MARK_START in gdm_css(shell)
    assert ls.status(shell, state) == "on"
    assert ls.refresh(shell, state) == "up to date", "the values of the stopped apply are known"
    assert ls.undo(shell, state) == "the normal login screen is back"
    assert Path(ls.target(shell)).read_bytes() == before and not os.listdir(state)


@needs_tools
def test_a_new_look_stopped_half_way_still_undoes_to_gnomes_file(dirs, monkeypatch):
    shell, state = dirs
    before = Path(ls.target(shell)).read_bytes()
    ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    for stop in ("_write_into", "_save_state"):
        _stop_at(monkeypatch, stop, call=1 if stop == "_write_into" else 2)
        with pytest.raises(OSError):
            ls.apply("#e62d42", "#203050", 0.9, shell, state)
        monkeypatch.undo()
        assert ls.status(shell, state) == "on"
        ls.apply("#e62d42", "#203050", 0.9, shell, state)     # and Apply again just works
        assert gdm_css(shell).count(ls.MARK_START) == 1
    assert ls.undo(shell, state) == "the normal login screen is back"
    assert Path(ls.target(shell)).read_bytes() == before


@needs_tools
def test_a_half_finished_record_for_a_file_gnome_replaced_since_is_not_trusted(dirs, tmp_path, monkeypatch):
    shell, state = dirs
    _stop_at(monkeypatch, "_write_into")
    with pytest.raises(OSError):
        ls.apply("#3584e4", "#6a3fb5", 0.4, shell, state)
    monkeypatch.undo()
    make_theme(tmp_path / "new.gresource", gdm=GDM + "/* GNOME 50.2 */\n")
    shutil.copyfile(tmp_path / "new.gresource", ls.target(shell))
    assert ls.status(shell, state) == "off"
    assert ls.undo(shell, state) == "it was already off"
    assert Path(ls.target(shell)).read_bytes() == (tmp_path / "new.gresource").read_bytes()


def test_apply_undo_and_refresh_take_turns(tmp_path):
    import threading
    state = tmp_path / "state"
    shell = tmp_path / "shell"
    shell.mkdir()
    done = threading.Event()

    def other():
        ls.undo(str(shell), str(state))
        done.set()
    with ls._Locked(str(state)):
        t = threading.Thread(target=other, daemon=True)
        t.start()
        assert not done.wait(0.3), "waits while another one runs"
    assert done.wait(5)
    assert not os.listdir(state), "no lock file is left behind"


def test_a_linked_state_folder_is_refused(tmp_path):
    real = tmp_path / "elsewhere"
    real.mkdir()
    (tmp_path / "state").symlink_to(real)
    with pytest.raises(OSError):
        ls.undo(str(tmp_path / "shell"), str(tmp_path / "state"))
