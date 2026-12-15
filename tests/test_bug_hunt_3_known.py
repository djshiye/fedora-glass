"""Bug hunt 3: the bugs left known after 1.7.17."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from fedoraglass import login_glass as lg
from tests.test_login_glass import BOOT_A, make_system, needs_dconf, note, on


# ---- the login screen's notes stay after off (L-5) -------------------------------------------

def _run_note(paths: lg.Paths, gdm: str = "var/lib/gdm") -> Path:
    f = Path(paths.root) / gdm / "seat0/state/fedora-glass-login/run.json"
    f.write_text(json.dumps({"v": 1, "boot": BOOT_A, "token": "0" * 32, "clean": True,
                             "verified": True, "unclean": 0}))
    return f


@pytest.fixture
def fedora(tmp_path):
    return make_system(tmp_path / "root", "fedora")


@needs_dconf
@pytest.mark.parametrize("gdm", ["var/lib/gdm", "var/lib/gdm3"])
def test_off_takes_the_login_screens_notes_away(fedora, gdm):
    """The notes (health.json, run.json) stayed in GDM's state folder after the glass login
    screen was turned off and after the package was removed: nothing ever took them away."""
    assert on(fedora)[0] == 0
    token = json.loads(Path(fedora.state).read_text())["token"]
    health = note(fedora, token, gdm=gdm)
    run = _run_note(fedora, gdm)
    tmp = health.parent / "health.json.AbC123"
    tmp.write_text("{}")
    assert lg.turn_off(fedora) == []
    assert not health.exists() and not run.exists() and not tmp.exists()
    assert not health.parent.exists()
    assert health.parent.parent.is_dir()          # GDM's own state folder stays


@needs_dconf
def test_off_leaves_other_files_and_the_folder_holding_them(fedora):
    assert on(fedora)[0] == 0
    health = note(fedora, "0" * 32)
    other = health.parent / "something-else"
    other.write_text("x")
    assert lg.turn_off(fedora) == []
    assert not health.exists() and other.read_text() == "x"


@needs_dconf
def test_off_never_follows_a_link_planted_for_the_notes(fedora, tmp_path):
    """GDM's throwaway user owns the folder: a link there must never make root delete a
    file elsewhere."""
    assert on(fedora)[0] == 0
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "health.json").write_text("keep")
    (outside / "run.json").write_text("keep")
    state = Path(fedora.root) / "var/lib/gdm/seat0/state"
    state.mkdir(parents=True)
    (state / "fedora-glass-login").symlink_to(outside)
    assert lg.turn_off(fedora) == []
    assert (outside / "health.json").read_text() == "keep" and (outside / "run.json").read_text() == "keep"
    assert (state / "fedora-glass-login").is_symlink()


@needs_dconf
def test_off_unlinks_a_planted_file_link_but_not_its_target(fedora, tmp_path):
    assert on(fedora)[0] == 0
    target = tmp_path / "precious"
    target.write_text("keep")
    d = Path(fedora.root) / "var/lib/gdm/seat0/state/fedora-glass-login"
    d.mkdir(parents=True)
    (d / "health.json").symlink_to(target)
    assert lg.turn_off(fedora) == []
    assert target.read_text() == "keep" and not os.path.lexists(d / "health.json")


@needs_dconf
def test_off_still_finishes_when_the_notes_folder_cannot_be_opened(fedora, monkeypatch):
    assert on(fedora)[0] == 0
    note(fedora, "0" * 32)
    real = lg._open_dir

    def refuse(name, dir_fd):
        if name == "fedora-glass-login":
            raise PermissionError(13, "Permission denied", name)
        return real(name, dir_fd)
    monkeypatch.setattr(lg, "_open_dir", refuse)
    assert lg.turn_off(fedora) == []
    assert lg.switch_gone(fedora) == []


# ---- a Flatpak override kept as a link (dotfiles) gets the look ------------------------------

from fedoraglass.engine import Engine  # noqa: E402
from fedoraglass.settings import Settings  # noqa: E402


def _flatpak_engine(env):
    from fedoraglass.targets.gtk import Flatpak, Gtk3
    return Engine(env, [Gtk3(), Flatpak()])


def _flatpak_result(results):
    return next(r for r in results if r.target == "flatpak")


MINE = "# my overrides\n[Context]\nfilesystems=xdg-download:ro;\n"


def test_a_linked_flatpak_override_of_yours_gets_the_look_and_gives_it_back(fake_env):
    """1.7.17 left a linked global override alone, so Flatpak apps kept their own look."""
    repo = fake_env.home / "dotfiles/flatpak/global"
    repo.parent.mkdir(parents=True)
    repo.write_text(MINE)
    repo.chmod(0o600)
    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    f.symlink_to(Path("../../../../dotfiles/flatpak/global"))   # a relative link, as stow makes
    eng = _flatpak_engine(fake_env)
    eng.apply(Settings())
    assert f.is_symlink() and f.readlink() == Path("../../../../dotfiles/flatpak/global")
    text = repo.read_text()
    assert text.startswith("# my overrides\n") and "xdg-download:ro;" in text and text != MINE
    assert (repo.stat().st_mode & 0o777) == 0o600            # the file's own mode stays
    assert not [p for p in repo.parent.iterdir() if p.name != "global"]   # no temporary left
    eng.apply(Settings())                                     # a second Apply: the same
    assert repo.read_text() == text
    assert eng.revert() == []
    assert f.is_symlink() and repo.read_text() == MINE


@pytest.mark.parametrize("where", ["outside", "dangling", "folder"])
def test_a_flatpak_override_link_that_is_not_safe_to_follow_is_left_alone(fake_env, tmp_path, where):
    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    out = tmp_path / "elsewhere/global"
    out.parent.mkdir()
    if where == "outside":
        out.write_text(MINE)
        f.symlink_to(out)
    elif where == "dangling":
        f.symlink_to(fake_env.home / "gone/global")
    else:
        (fake_env.home / "afolder").mkdir()
        f.symlink_to(fake_env.home / "afolder")
    eng = _flatpak_engine(fake_env)
    res = _flatpak_result(eng.apply(Settings()))
    assert res.status == "info" and "link" in res.message
    assert f.is_symlink()
    if where == "outside":
        assert out.read_text() == MINE
    assert eng.revert() == []
    assert f.is_symlink()
    if where == "outside":
        assert out.read_text() == MINE


def test_a_linked_overrides_folder_of_someone_else_is_not_written_through(fake_env, tmp_path):
    """The folder above the file is a link (Flatpak's data moved elsewhere). Followed only
    into a folder of the person's own."""
    if os.getuid() != 0:
        pytest.skip("needs root to make a folder of someone else's")
    other = tmp_path / "other/overrides"
    other.mkdir(parents=True)
    os.chown(other, 4242, 4242)
    d = fake_env.data / "flatpak"
    d.mkdir(parents=True)
    (d / "overrides").symlink_to(other)
    res = _flatpak_result(_flatpak_engine(fake_env).apply(Settings()))
    assert res.status == "info" and "link" in res.message
    assert list(other.iterdir()) == []


def test_a_linked_overrides_folder_of_your_own_still_gets_the_look(fake_env, tmp_path):
    other = tmp_path / "disk2/flatpak-overrides"
    other.mkdir(parents=True)
    d = fake_env.data / "flatpak"
    d.mkdir(parents=True)
    (d / "overrides").symlink_to(other)
    eng = _flatpak_engine(fake_env)
    eng.apply(Settings())
    assert (other / "global").is_file() and "[Context]" in (other / "global").read_text()
    assert eng.revert() == []


# ---- removal undoes the look of domain users and tells of locked homed homes ------------------

import subprocess  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BACKUP = ".local/state/liquid-glass/backup/manifest.json"


def _undo(tmp_path, people, logged_in=(), owners=None, local=()):
    """Runs packaging/undo-for-users.sh. people: {name: (uid, listed, home or None, backup)}:
    `listed` says whether `getent passwd` lists them (a domain user is not listed, but is
    found by number); home None: under tmp/home/<name>; a home that is not made (backup None)
    stands for a locked systemd-homed home. logged_in: numbers loginctl shows. owners:
    {folder: uid} as stat says, for the home folder scan. local: passwd lines of local
    accounts that getent finds by name or number but does not list. Returns (output, people
    run for)."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    listed, every = [], list(local)
    for name, (uid, is_listed, home, backup) in people.items():
        home = home or tmp_path / "home" / name
        if backup is not None:
            home.mkdir(parents=True, exist_ok=True)
            if backup:
                (home / BACKUP).parent.mkdir(parents=True)
                (home / BACKUP).write_text("{}")
        line = f"{name}:x:{uid}:{uid}::{home}:/bin/bash"
        every.append(line)
        if is_listed:
            listed.append(line)
    (tmp_path / "listed").write_text("\n".join(listed) + "\n")
    (tmp_path / "every").write_text("\n".join(every) + "\n")
    log = tmp_path / "log"
    (bin_ / "getent").write_text(
        "#!/bin/sh\n"
        f'if [ -z "$2" ]; then cat {tmp_path}/listed; exit 0; fi\n'
        f"awk -F: -v k=\"$2\" '$1 == k || $3 == k' {tmp_path}/every\n")
    (bin_ / "loginctl").write_text("#!/bin/sh\n" + "".join(f"echo '{u} someone'\n" for u in logged_in))
    owners = owners or {}
    (tmp_path / "owners").write_text("".join(f"{p} {u}\n" for p, u in owners.items()))
    # find -P TOP -mindepth 1 -maxdepth 2 ... ! -uid 0 -prune: the owner of each folder right
    # under TOP, and of each folder a level deeper under one of root's.
    (bin_ / "find").write_text("#!/bin/sh\n"
                               f"awk -v t=\"$2\" '{{ o[$1] = $2 }} END {{ for (p in o) {{ if (index(p, t \"/\") != 1) continue;"
                               " r = substr(p, length(t) + 2); n = split(r, a, \"/\");"
                               " if (n == 1 || (n == 2 && o[t \"/\" a[1]] == 0)) print o[p] } }'"
                               f" {tmp_path}/owners\n")
    (bin_ / "runuser").write_text("#!/bin/sh\n"
                                  "case $4 in cat|sh|test) shift 3; exec \"$@\" ;; esac\n"
                                  f"echo \"$2\" >> {log}\n")
    (bin_ / "dbus-run-session").write_text("#!/bin/sh\nexit 0\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    script = (ROOT / "packaging/undo-for-users.sh").read_text()
    for old, new in (("PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"PATH={bin_}:/usr/bin:/bin"),
                     ("app=/usr/bin/fedora-glass", f"app={bin_}/getent"),
                     ('homes="/home /var/home"', f'homes="{tmp_path}/home"')):
        assert old in script
        script = script.replace(old, new)
    run = tmp_path / "undo.sh"
    run.write_text(script)
    out = subprocess.run(["sh", str(run)], capture_output=True, text=True, timeout=60,
                         env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    assert out.returncode == 0, out.stderr
    return out.stdout, (log.read_text().split() if log.exists() else [])


def test_removal_puts_back_the_look_of_a_logged_in_domain_user(tmp_path):
    """SSSD and winbind don't list their users, and their numbers are far above 60513: a
    domain user's look stayed after removal and nobody was told."""
    out, ran = _undo(tmp_path, {"alice": (1000, True, None, True),
                                "bob@corp": (1234500001, False, None, True)}, logged_in=[1234500001])
    assert sorted(ran) == ["alice", "bob@corp"]


def test_removal_finds_a_logged_out_domain_user_by_their_home_folder(tmp_path):
    home = tmp_path / "home/CORP/carol"
    out, ran = _undo(tmp_path, {"carol": (1234500002, False, home, True)},
                     owners={str(tmp_path / "home/CORP"): 0, str(home): 1234500002})
    assert ran == ["carol"]


def test_removal_tells_root_whose_homed_home_is_locked(tmp_path):
    out, ran = _undo(tmp_path, {"dana": (60010, True, None, None), "erin": (60011, True, None, True)})
    assert ran == ["erin"]
    assert "dana is logged out and their home is locked" in out
    assert "erin" not in out.replace("checking the look for erin", "")


def test_removal_never_runs_for_nobody_or_systemds_own_users(tmp_path):
    out, ran = _undo(tmp_path, {"nobody": (65534, True, None, True), "dyn": (61200, True, None, True),
                                "sys": (500, True, None, True), "frank": (1001, True, None, True)},
                     logged_in=[65534, 61200, 0])
    assert ran == ["frank"]


def test_removal_checks_each_person_once_however_they_were_found(tmp_path):
    home = tmp_path / "home/gina"
    out, ran = _undo(tmp_path, {"gina": (1002, True, home, True)}, logged_in=[1002], owners={str(home): 1002})
    assert ran == ["gina"]
    assert out.count("checking the look for gina") == 1


# ---- the bug report takes out every path under a home, spaces and all --------------------------

from fedoraglass import report  # noqa: E402


@pytest.mark.parametrize("line, want", [
    # The picture of 1.7.17's known bug: its folder names stayed.
    ("could not read /home/zelda/Pictures/Family Trip/beach.jpg: gone", "could not read <picture>: gone"),
    ("[Errno 2] No such file or directory: '/home/zelda/Documents/Tax Return 2025/notes.txt'",
     "[Errno 2] No such file or directory: '~/<path>'"),
    ("/run/media/zelda/USB Stick/pic.png moved", "<picture> moved"),
    ("/media/zelda/Backup Disk/docs/a.pdf, done", "~/<path>, done"),
    ("~/.local/share/backgrounds/Wedding Day.jpg set", "<picture> set"),
    ("file:///home/zelda/Music/My%20Song.ogg in (x)", "~/<path> in (x)"),
    ("a v1.2 path /home/zelda/Docs/v1.2 notes/a.txt here", "a v1.2 path ~/<path> here"),
    ("loading /var/home/zelda/Pictures/Holiday Snaps", "loading ~/<path>"),
    # Two paths on one line stay two; the files apps keep in dot folders still say what failed.
    ("wrote /home/zelda/.config/gtk-4.0/gtk.css (ok) and /home/zelda/Work Stuff/a.txt",
     "wrote ~/.config/gtk-4.0/gtk.css (ok) and ~/<path>"),
    ("/home/zelda/.config/x /home/other/y", "~/.config/x ~/<path>"),
])
def test_the_bug_report_takes_out_every_path_under_a_home(line, want):
    s = report.Scrubber(Path("/home/zelda"), "zelda", "hyrule-pc")
    assert s(line) == want


def test_the_bug_report_names_no_folder_of_a_picture_that_is_not_the_wallpaper(fake_env, monkeypatch):
    import socket
    from fedoraglass.env import RunResult
    home = fake_env.home
    monkeypatch.setattr(report, "_user_name", lambda: "zelda")
    monkeypatch.setattr(socket, "gethostname", lambda: "hyrule-pc")
    msg = f"liquid-glass: could not read {home}/Pictures/Family Trip/beach.jpg: gone"
    entry = json.dumps({"MESSAGE": msg, "SYSLOG_IDENTIFIER": "gnome-shell", "__REALTIME_TIMESTAMP": "1700000000000000"})
    real_run = fake_env.run
    fake_env.run = lambda argv, timeout=30: RunResult(0, entry + "\n", "") if argv[0] == "journalctl" else real_run(argv, timeout)
    text = report.build(fake_env)
    assert "Family" not in text and "Trip" not in text and "could not read <picture>: gone" in text


def test_removal_never_runs_a_person_under_a_name_that_leads_to_another_account(tmp_path):
    """Review of bug hunt 3: people are now found by number (loginctl, home folders), but
    every run goes by name. A domain user named like a local system account (postgres) would
    have had their on-remove run as that local account, with a home and backup they chose."""
    out, ran = _undo(tmp_path, {"postgres": (1500001, False, None, True)}, logged_in=[1500001],
                     local=["postgres:x:26:26::/var/lib/pgsql:/bin/bash"])
    assert ran == []
    assert "does not lead to one person only" in out


@pytest.mark.parametrize("line, want", [
    ("could not read /home/alice/Mom's Recipes/Grandma Rose secret.txt", "could not read ~/<path>"),
    ("could not read /home/alice/Taxes (2025)/Smith Divorce.txt: denied", "could not read ~/<path>: denied"),
    ("could not read /home/alice/Dr.Who fan fiction/notes.txt is missing", "could not read ~/<path> is missing"),
    ("skip [~/Secret Stuff/a] now", "skip [~/<path>] now"),
    ("open '/home/alice/It's mine/x.doc' failed", "open '~/<path>' failed"),
    ("(~/Taxes (2025)/Smith.txt) next", "(~/<path>) next"),
    ("theme „~/My Themes/t“ gone", "theme „~/<path>“ gone"),
    ("/mnt/data/Family Trip/notes.odt: bad", "~/<path>: bad"),
])
def test_the_bug_report_takes_out_paths_with_quotes_brackets_and_dots_in_their_names(line, want):
    """Review of bug hunt 3: a quote, a bracket or a dot inside a folder's name ended the path
    there, and the rest of the names went into the report."""
    from fedoraglass.report import Scrubber
    assert Scrubber(Path("/home/alice"), user="alice", host="box")(line) == want


@pytest.mark.skipif(os.geteuid() != 0, reason="needs root to make a folder of someone else's")
def test_a_flatpak_override_link_in_someone_elses_folder_never_edits_your_files(fake_env, tmp_path):
    """Review of bug hunt 3: with Flatpak's overrides folder a link into a folder someone else
    owns, a `global` link there back into one of your own files had Apply edit that file."""
    # overrides folder is a link into someone else's folder; in it 'global' links back
    # into a file of the victim's own in their home.
    other = tmp_path / "other/overrides"
    other.mkdir(parents=True)
    victim = fake_env.home / ".config/some.ini"
    victim.parent.mkdir(parents=True)
    victim.write_text("[General]\nx=1\n")
    (other / "global").symlink_to(victim)
    os.lchown(other / "global", 4242, 4242)
    os.chown(other, 4242, 4242)
    d = fake_env.data / "flatpak"
    d.mkdir(parents=True)
    (d / "overrides").symlink_to(other)
    _flatpak_engine(fake_env).apply(Settings())
    assert victim.read_text() == "[General]\nx=1\n"


def test_restore_keeps_the_flatpak_record_when_the_link_now_leads_somewhere_unsafe(fake_env, tmp_path):
    """Review of bug hunt 3: after Apply wrote through a linked override and the person moved
    the repo out of their home, Restore said nothing, forgot what Apply added and left the
    grants (and Qt's Kvantum override) in every Flatpak app."""
    repo = fake_env.home / "dotfiles/global"
    repo.parent.mkdir(parents=True)
    repo.write_text(MINE)
    f = fake_env.data / "flatpak/overrides/global"
    f.parent.mkdir(parents=True)
    f.symlink_to(repo)
    eng = _flatpak_engine(fake_env)
    eng.apply(Settings())
    applied = repo.read_text()
    assert applied != MINE
    # the person moves the dotfiles repo to another disk and relinks
    moved = tmp_path / "disk/dotfiles/global"
    moved.parent.mkdir(parents=True)
    os.rename(repo, moved)
    f.unlink(); f.symlink_to(moved)
    probs = eng.revert()
    assert probs and "Restore original" in probs[0]
    assert moved.read_text() == applied
    # Put back where it can be followed: the next Restore does it.
    os.rename(moved, repo)
    f.unlink()
    f.symlink_to(repo)
    assert eng.revert() == []
    assert repo.read_text() == MINE
