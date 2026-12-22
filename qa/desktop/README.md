# Release checks

Automatic checks that run before every release, on a test desktop set up like Dino's PC.
A release is only built when all of them pass (`.github/workflows/release.yml` waits for
`release-checks.yml`).

## What the test desktop is

- GNOME 50 (Ubuntu 26.04) or GNOME 51 (Ubuntu 26.10, `--gnome 51`) on Wayland, two screens
  side by side at **125 %** scaling
- **Orchis Dark**, with `~/.config/gtk-4.0` linked into it
- Spawn is installed but switched off, as Dino's PC runs ArcMenu; only the Spawn check switches to it
- Dino's extensions in Dino's order, with Dino's panel, menu and blur settings
  (`dino-settings.ini`, layout keys only): Extension List, ArcMenu, Dash to Panel,
  AppIndicator, Blur my Shell, Just Perfection, Deja Window, then Fedora Glass
- The overview off and "start on the desktop", as Dino uses it
- Apps: Ptyxis (terminal), Files, gedit (GTK 3), and an **Electron** window (like Claude Desktop) on
  Wayland and on XWayland
- Fedora Glass is applied the way an update does it: Apply, then a fresh login

It runs in a container with software rendering, so it has no graphics card. There the
glass always keeps the processor busy while anything moves, on every version, so
smoothness on a real graphics card can't be judged here. The speed check therefore counts
the glass's own work (redraws while idle, redraws of glass a busy app doesn't touch), and
shows processor use and frame rates only for information. Smoothness on the PC stays with
`tools/hardware-check`. For the same reason the test desktop pins the glass quality to "full"; the automatic
quality (which steps down when frames are late) is not exercised here.

## The checks

| Check | What it does | Bug it would have caught |
|---|---|---|
| The glass looks right | Desktop, panel, ArcMenu, Quick Settings, Extension List menu and windows against reference pictures; window glass brightness against the wallpaper; each panel lit evenly along its length | 1.3.0 black glass, 1.4.2 dark box in menus at 125 %, 1.5.11 panel dim at its right end next to the second screen's |
| No leftover pieces of windows | Moves, resizes, minimizes, closes Electron windows; across the screen edge, in corners, maximized on the second screen; behind a terminal's glass | 1.4.3 window pieces and the glass strip at the screen edge |
| Window content stays in place while resizing | Corner drags, app resizes, maximize and restore for the terminal, Files and Electron | app content sliding away from the window corner (a general guard) |
| Light on the processor | Waits for the desktop to settle, then: almost no redraws while nothing moves, no redraws of a panel's glass while the pointer moves near it (only its rim light changes), and no redraws of glass that a streaming app (like Claude writing) does not touch. Processor use and frame rates are shown for information | redraw loops; 1.5.3 re-rendered the panel's glass for every pointer move near it |
| Extensions come back after restarts | Switches each extension off and on in Dino's order | 1.4.2 ArcMenu red |
| Restore original and Apply | Restore original and Apply with the start order that broke 1.4.3. After Restore original, every setting must be what it was before the first Apply, the same extensions switched on, and no Fedora Glass file left in the home folder; then only "Fedora Glass effects" turned off and Apply, and back on. Each Apply that brings the glass back must also finish the Shell theme, panel and menus at once | 1.4.3 ArcMenu red after Restore; a Restore that leaves something behind; 1.5.2 ArcMenu red and the glass left on GNOME's list after turning the effects off; 1.5.6 left the Shell theme, panel and menus waiting for a restart after Restore and Apply |
| Pop-ups and title bars show the glass | The volume pop-up and Alt+Tab (with an app's window previews) under Just Perfection's theme; the screenshot tool's Window mode must show a picture of a window that just opened with its animation; gedit's title bar corners | 1.5.2: Alt+Tab and the volume pop-up near-black with Just Perfection's theme on; square grey corners behind gedit's title bar; 1.5.11: empty boxes instead of window pictures in the screenshot tool |
| Glass behind the snap preview | Drags a terminal by its title bar to the left edge of the first screen and to the top edge (maximize) of the second, over a sharp checkerboard; GNOME's snap preview must have glass behind it (the board blurred under it), and the glass must go when the window is let go | up to 1.5.28 the snap preview was GNOME's flat accent box |
| Apps can have their own glass strength | Sets the terminal to "More solid" in the settings, applies the glass, and compares the glass alone behind the terminal and behind Files over a checkerboard: the terminal's must be clearly more frosted; then takes the setting off again | a per-app strength that never reaches the Shell |
| Pop-ups inside apps hide what is behind them | Opens a window that is half white and half black, in GTK 4 and in GTK 3 on Orchis Dark, with an empty pop-up across the two halves: the pop-up must look the same over white and over black. Where GTK 4's pop-ups are glass that asks GNOME for blur (GNOME 51, since 1.9.0), the window may show through only blurred: no sharp step at the split and at most a quarter of the difference | up to 1.7.9: the window's text could be read through menus, dropdown lists and popovers in apps (10 % see-through in GTK, with no blur behind them) |
| Weather frost: the glass freezes over and thaws | Turns weather frost on and tells the glass it is -15 °C outside (a stand-in for GNOME's weather): the glass must freeze over, each panel's glass must still fill its panel, the calendar menu must be iced with no dark smudges where its text meets the frost, and the ice may move only while the menu is open; then 25 °C, and everything must be as before | 1.7.0: the panel's glass shrank to a thin strip as it frosted; blotchy dark smudges behind text on a frozen menu's edges |
| Smoother glass: menus read the screen behind them | Opens Quick Settings over a window with Smoother glass off, on and off again, each time set with Apply. Off (as it ships), no menu may read the screen. On, Quick Settings must read it (the check allows that on this desktop, which draws without a graphics card), show the glass it read, and look as it does when drawn from copies of the windows: within 8 of 255 inside the menu. The app must be told. On GNOME 50 the setting must change nothing | a read from the wrong place or at the wrong size (one 24 px too high showed 40 of 255 inside the menu); Smoother glass that never reaches the glass, or stays on after it is turned off |
| Locking the screen works | Lock screen and password screen against references, and the glass card around the password prompt (from the middle of the user's picture down), also when it looks just before GNOME lays the prompt out and after GNOME makes a new prompt; unlock, three times; after that one theme change must reload the Shell theme once; then the screens change scale while locked; the second screen is unplugged and plugged back in and every panel must keep its glass; the login screen's glass must look the same on every screen; GNOME's real login password prompt must be compact with no box behind it | 1.5.2 left part of a screen without lock glass after a screen change; 1.5.2 lit only the main login screen; 1.5.6 drew one big flat box around the login password prompt; 1.5.4: each lock made every later dark/light switch reload the Shell theme once more (GNOME's User Themes leak), and unplugging a screen left the other panel with no glass; 1.7.1: on a slow machine the password card came out 18 px too tall, or was missing behind a new prompt |
| Quick restarts keep the glass on | Before the test login the PC restarts twice within seconds of logging in; safe mode must stay off and the glass must draw | 1.5.2 counted a clean restart as a crash and switched the glass off |
| No errors from Fedora Glass | Apply output and GNOME Shell's log | |
| Upgrading from the last release | With `--from` (CI passes the last release tag): the last release is applied and used for one session, then this version arrives the way `dnf upgrade` brings it, nobody presses Apply, and the PC restarts twice. The new glass must run from the first login after the update (as when GNOME Software installs it during a restart), with Dino's settings kept | every release up to 1.4.4: after `dnf upgrade` the glass stayed the old version until Apply; up to 1.5.24 an update installed while logged out needed a second restart |
| Spawn gets the glass | Switches ArcMenu off and Spawn (the owner's own start menu) on mid-session, Applies with the Spawn target, opens Spawn's menu: picture against a reference, glass under its box pointer, and Fedora Glass treated it as the ArcMenu part. Then Fedora Glass off and on (Spawn must come back running, not red), Restore original (every Spawn setting back to before Apply), and ArcMenu back. Runs last | Spawn's menu without the glass, or Spawn red after a restart of the glass |

The limits are in `limits.toml`, with a note on each.

## Proof that it catches the old bugs (2026-11-02)

| Version | What the checks said |
|---|---|
| 1.3.0 | Window glass at 28 % of the wallpaper's brightness ("too dark, like 1.3.0's black glass"); ArcMenu red from the start |
| 1.4.2 | A dark patch in the Extension List menu and on the lock screen at 125 %; ArcMenu red from the start |
| 1.4.3 | A strip of glass on the first screen with a window maximized on the second; ArcMenu red after Restore original; User Themes broken after ArcMenu's auto-recovery (a new find) |

## Running it

Needs Docker (podman works as `docker`; on SELinux add `LGQA_RUN_ARGS="--security-opt label=disable"`). From the repository folder:

```sh
qa/desktop/run.sh                          # everything, about 15 minutes
qa/desktop/run.sh --only looks,leftovers   # some checks
qa/desktop/run.sh --only spawn             # just the Spawn check, about a minute
qa/desktop/run.sh --source ../old-tree     # today's checks against another version
qa/desktop/run.sh --from ../last-release   # also check the upgrade from the last release
qa/desktop/run.sh --screen 2560x1440       # at the size of Dino's two screens
qa/desktop/run.sh --gnome 51               # the same on GNOME 51
qa/desktop/run.sh --ubuntu-desktop         # a stock Ubuntu desktop instead (add --gnome 51 for 26.10)
qa/desktop/run.sh --stock-desktop          # stock GNOME, no extensions (add --with-dock for Dash to Dock)
qa/desktop/run.sh --login-screen           # the glass on GDM's login screen (add --gnome 51), about 12 minutes
```

The test desktop image is built once and then reused for as long as nothing it is built
from changes (`run.sh --image-info` prints its recipe, a hash of the Dockerfile and the files
it copies; an image with a different recipe is rebuilt). On GitHub one job per GNOME version
(`image` in `release-checks.yml`, using `.github/actions/test-image`) builds it once a day and
every lane loads that copy from the cache, so a run no longer builds it eight times
(`--build-only` builds it and stops). Adding a label to a pull request other than
`release-checks` neither starts these checks nor cancels a run in progress.

`--gnome 51` builds the test desktop on Ubuntu 26.10, which has GNOME 51 (Fedora 45 has it
too), and compares against the pictures in `references/gnome51/`. GNOME 50 is the default.

`--gnome 52` is an EARLY WARNING for the next GNOME, not part of a release. It needs a base
image that really has GNOME 52: Ubuntu's development series (`ubuntu:devel`, 27.04 "tenacious")
still ships GNOME 51 today, and GNOME 52 is due in March 2027. `gnome-prerelease.sh` asks the
archive and prints the base to use (`LGQA_GNOME52_BASE=mirror.gcr.io/library/ubuntu@sha256:...`)
once Ubuntu uploads gnome-shell 52, an alpha included. The `GNOME 52 early warning` workflow
(`gnome-52-early-warning.yml`) runs that check every Tuesday, by hand, and on a pull request with
the `gnome-next` label; until there is a GNOME 52 it only says so on its summary page. When there
is, it runs this desktop and the stock one on it. Inside the test only, the extension's
`metadata.json` also lists shell 52 and GNOME Shell does not refuse the other extensions for
their version. It borrows GNOME 51's harness rules and pictures until GNOME 52 has its own, so
picture differences are to be expected at first: read them as a warning, not as a verdict.

`--ubuntu-desktop` checks Fedora Glass on Ubuntu's own desktop as a new Ubuntu user has it:
the Ubuntu session with Ubuntu Dock, Desktop Icons, AppIndicator and Yaru, Ubuntu's default
settings, one screen at 100 %, and none of Dino's extensions. It takes pictures of the stock
desktop, presses Apply from the running desktop, checks the glass, the dock, Quick Settings
and Files, then Restore original, and checks every setting and the look are back as before.

`--stock-desktop` checks Fedora Glass on GNOME as GNOME ships it, as a new Fedora
Workstation user has it: the top bar, Activities, the overview with its dash and search,
Adwaita, one screen at 100 %, and no extensions at all (`--with-dock` adds Dash to Dock,
pinned by commit). It takes pictures of the stock desktop and overview, presses Apply and
logs in again, then checks that GNOME started on the desktop with every app icon still in
the overview's dash, that glass is behind the top bar, the dash and the dock, and that
Restore original brings every setting and the look back.

`--login-screen` checks the login screen add-on on GDM's login screen, as close as a
container gets without GDM itself (`container/login-session.sh`): GNOME Shell in its `gdm`
session mode as a greeter user with the environment GDM gives it (dconf profile `gdm`, a
state folder per seat, GNOME's own test switch `GDM_GREETER_TEST=1`), Dino in the user list,
and the add-on installed root-owned into GDM's extension folder as the package does. The real
root helper switches it on. `checks/login_checks.py` then checks GNOME's plain login screen
first, then: the health note, that the glass is the bottom, input-less child of the lock
dialog group, one sheet per screen, the wallpaper in the glass, typing and Tab order unchanged,
the card with the prompt, a password check written down, disabling taking everything away,
each clock, the glow and system pictures, the light style, high contrast followed live, a
crashed start staying safe, a broken look.json drawing nothing while the login still works,
two screens at 125 % with no stripe at the seam and a spanned picture going on across it, the
card going around the prompt from the middle of the user's picture (also with GNOME's message
after a wrong password), the picture and the clock standing still as the prompt comes, a light
edge round the only user's picture when the keyboard is on it, six users in the list (the list
grows downward, and begins higher only when it needs the room), a very long prompt that still
leaves the clock its room, the card and the clock fading with GNOME's dialog as somebody logs in while the frosted
picture stays, a picture that does not decode or never loads giving the glow and never a black
screen, GNOME Shell killed twice in a row leading to safe, and no repaint storm at rest. Its pictures are compared against
`references/login/gnome50/` and `references/login/gnome51/` (1920x1080, the size GDM most
often draws at).

The screens are 2000x1125 by default, which keeps a run quick. `--screen 2560x1440` runs
the same checks on two screens the size of Dino's, against the pictures in
`references/2560x1440/`. A size with no pictures of its own runs every other check and
says the pictures were not compared.

The report is `qa-report/report/report.html`. In GitHub each run has these:
`release-check-report-gnome50`, `release-check-report-gnome51`, `ubuntu-check-report-gnome50`,
`ubuntu-check-report-gnome51` and the four `stock-check-report-gnome5x[-dock]`, and a short table for each is on the run's summary page.

Every setting can be changed back: with a test desktop running (`--start-only`),
`docker exec -u dino -e LGQA_OUT=/out NAME python3 /opt/lgqa/suite/checks/reversible.py [setting ...]`
applies each setting changed, then the defaults again, and lists any dconf key or file that
did not come back (about 2 minutes for all of them).

On a pull request the checks run only when it has the `release-checks` label, to keep
Actions use down. They always run before a release and can be started by hand from the
Actions tab ("Release checks", "Run workflow").

## When the look changes on purpose

The reference pictures in `references/` show how the glass should look. After a change
that is meant to look different, run `qa/desktop/run.sh --update-references`, look at the
new pictures, and commit them with the change so the review shows the old and new look.

## Pinned downloads

Everything the test desktop downloads is pinned: the base image by digest, each extension
and Orchis by git commit (checked after cloning), and Electron and Spawn by SHA-256 (see the
`Dockerfile`; Spawn's RPM is fetched from its gh-pages commit, because its DNF repository keeps only the
newest 3 builds). Extensions are assembled with glib tools only; no third-party build script
runs. The container has no network while the checks run.
