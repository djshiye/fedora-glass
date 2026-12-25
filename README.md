<div align="center">

<img src="data/icons/io.github.djshiye.LiquidGlass.svg" width="104" alt="">

# Everglass

**Your whole GNOME desktop, made of glass.**<br>
The panel, menus, windows, apps, terminal and lock screen, with one app to tune it all
from liquid to frosted.

<a href="https://github.com/djshiye/fedora-glass/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/djshiye/fedora-glass?label=release&color=1a8fb5"></a>
<img alt="GNOME 50 and 51" src="https://img.shields.io/badge/GNOME-50%20%7C%2051-1f9c93">
<a href="docs/SIGNING.md"><img alt="Every package is signed" src="https://img.shields.io/badge/packages-signed-3d6fd6"></a>
<a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-e8745a"></a>

[Install](#install) · [Guide](docs/GUIDE.md) · [Undo or remove](#undo-or-remove) · [Get help](#help)

<a href="pages/media/demo.mp4"><img src="docs/media/demo.webp" width="100%" alt="Everglass demo: the slider goes from frosted to liquid, the taskbar bends under the pointer, then the app menu, the snap preview, Quick Settings and the lock screen, all in glass"></a>

</div>

## See it

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/desktop.jpg" alt="Files and the terminal on glass over blue, teal and coral waves, with the glass taskbar"><br><sub><b>Your desktop in glass.</b> Apps, terminal and taskbar.</sub></td>
    <td width="50%"><img src="docs/screenshots/arcmenu.jpg" alt="ArcMenu open as a glass panel over Files and the terminal"><br><sub><b>Menus made of glass.</b> ArcMenu and every pop-up.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/snap-preview.jpg" alt="A window dragged to the left edge: the snap preview is a pane of glass that blurs Files behind it"><br><sub><b>Glass snap preview.</b> Drag a window to the edge.</sub></td>
    <td><img src="docs/screenshots/calendar.jpg" alt="The calendar and notifications as glass over the terminal"><br><sub><b>Calendar and notifications.</b> The terminal shows through.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/quick-settings.jpg" alt="Quick Settings as glass, with the Glass quick toggle"><br><sub><b>Quick Settings.</b> With a Glass toggle.</sub></td>
    <td><img src="docs/screenshots/lock-screen.jpg" alt="The lock screen: a thin clock over the softly blurred wallpaper, and your picture on the edge of a glass card for the password"><br><sub><b>Lock screen.</b> A glass card for your password.</sub></td>
  </tr>
</table>

## What you get

- **Real glass, not just a blur.** Edges bend what is behind them, split a little colour and catch
  the light, using the physics of real glass.
- **One slider, liquid to frosted.** Preview a look on your own wallpaper first. Your desktop
  changes only when you press **Apply**.
- **Everything matches.** GNOME itself, GTK, libadwaita, Flatpak and Qt apps, and seven terminals.
- **Fits what you have.** It works on GNOME as it comes, and themes Dash to Panel, Dash to Dock,
  Ubuntu Dock, ArcMenu and Spawn if you use them.
- **Safe to try.** It runs as you, has no network access, and **Restore original** puts everything
  back the way it was.
- **Light on your PC.** Glass that isn't moving costs nothing.

<p align="center"><img src="docs/screenshots/app.png" width="860" alt="The Everglass app: Home page with the live preview, looks, glass slider and colour"></p>

> [!TIP]
> **Want the full setup, ready to use?** We recommend **[Elite](https://github.com/djshiye/Elite)**:
> Everglass plus nine more GNOME extensions (taskbar, app menu, tray icons, clipboard history,
> sound mixer and more), already set up to work together, with one app to run them all. It is our
> opinionated take on the whole GNOME desktop, for Fedora 45, Ubuntu 26.10 and Arch Linux with
> GNOME 51 or newer. Installing Elite installs Everglass too, so you can skip the steps below.

## Install

Everglass runs on **GNOME 50 and 51**. Open your Linux below and paste the block into a terminal.
It checks the signing key first, then installs from the signed repository. From then on your normal
system update brings new versions.

<details open>
<summary><b>Fedora</b> 44 and 45</summary>

```sh
k=$(mktemp) && curl -fsSLo "$k" https://djshiye.github.io/fedora-glass/RPM-GPG-KEY-fedora-glass &&
{ [ "$(gpg --show-keys --with-colons "$k" | awk -F: '$1 == "pub" { getline; print $10 }')" = D49A308168257FDBF9D5AE14BD1AC1C6F56A7252 ] || { echo "Stopped: not the Everglass key."; false; }; } &&
sudo install -Dm644 "$k" /etc/pki/rpm-gpg/RPM-GPG-KEY-fedora-glass && sudo rpm --import "$k" &&
printf '[everglass-setup]\nname=Everglass\nbaseurl=https://djshiye.github.io/fedora-glass/rpms/\nincludepkgs=everglass\ngpgcheck=1\nrepo_gpgcheck=1\ngpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-fedora-glass\nmetadata_expire=1h\n' | sudo tee /etc/yum.repos.d/everglass-setup.repo >/dev/null &&
sudo dnf install everglass
sudo rm -f /etc/yum.repos.d/everglass-setup.repo
```

Updates: `sudo dnf upgrade`

</details>

<details>
<summary><b>Ubuntu</b> 26.04 LTS and 26.10</summary>

```sh
k=$(mktemp) && wget -qO "$k" https://djshiye.github.io/fedora-glass/RPM-GPG-KEY-fedora-glass &&
{ [ "$(gpg --show-keys --with-colons "$k" | awk -F: '$1 == "pub" { getline; print $10 }')" = D49A308168257FDBF9D5AE14BD1AC1C6F56A7252 ] || { echo "Stopped: not the Everglass key."; false; }; } &&
sudo install -Dm644 "$k" /usr/share/keyrings/fedora-glass.asc &&
printf 'Types: deb\nURIs: https://djshiye.github.io/fedora-glass/deb/\nSuites: ./\nSigned-By: /usr/share/keyrings/fedora-glass.asc\n' | sudo tee /etc/apt/sources.list.d/everglass-setup.sources >/dev/null &&
sudo apt update && sudo apt install everglass
sudo rm -f /etc/apt/sources.list.d/everglass-setup.sources
```

Updates: `sudo apt update && sudo apt upgrade`

</details>

<details>
<summary><b>Arch Linux</b></summary>

```sh
k=$(mktemp) && curl -fsSLo "$k" https://djshiye.github.io/fedora-glass/RPM-GPG-KEY-fedora-glass &&
{ [ "$(gpg --show-keys --with-colons "$k" | awk -F: '$1 == "pub" { getline; print $10 }')" = D49A308168257FDBF9D5AE14BD1AC1C6F56A7252 ] || { echo "Stopped: not the Everglass key."; false; }; } &&
sudo pacman-key --add "$k" &&
sudo pacman-key --lsign-key D49A308168257FDBF9D5AE14BD1AC1C6F56A7252 &&
{ grep -q '^\[everglass\]' /etc/pacman.conf || printf '\n[everglass]\nSigLevel = Required DatabaseRequired\nServer = https://djshiye.github.io/fedora-glass/arch\n' | sudo tee -a /etc/pacman.conf >/dev/null; } &&
sudo pacman -Syu everglass
```

Updates: `sudo pacman -Syu`

This also upgrades your whole system, because Arch does not support installing one package from a
fresh database without the rest. It can be large, and may want a reboot.

</details>

**Then:**

1. Open **Everglass** from the app grid.
2. Pick a look with the **Liquid ↔ Frosted** slider and press **Apply**. The app names the open apps
   that still show the old look: close and reopen those.
3. **Log out and back in once.** GNOME starts the glass on the panel and menus when it starts. The
   app's **Log out now** button takes you there.

**Coming from Fedora Glass?** Everglass is its new name. There is nothing to install: your system
updates bring Everglass and keep your look (on Fedora and Ubuntu it takes two updates, one after the
other). The web addresses, the key file and some folders keep the old name.

**Updates keep your look.** You don't need to press **Apply** again. The new version puts your look in
the next time you log in, unless you used **Restore original**.

**Signed, always.** The blocks trust only the key with the fingerprint
`D49A 3081 6825 7FDB F9D5 AE14 BD1A C1C6 F56A 7252`, so a swapped key is refused. If dnf asks you to
accept a key, check that it shows that number (dnf writes it without spaces), then answer `y`.
[How the signing works](docs/SIGNING.md).

## Good to know

A few things are on after your first Apply:

- **Alt+Tab shows app icons only**, without the row of window previews. Switch it off on the
  **Pointer and desktop** page.
- **The Glass toggle in Quick Settings** pauses the glass at once, for a game or a screen share.
- **Buttons have a soft edge light.** The **Glass** page also has **Shiny** and **Flat**.

And three you can turn on. The [guide](docs/GUIDE.md) explains each one:

- [**Glass login screen**](docs/GUIDE.md#glass-login-screen), with the look of the lock screen.
- [**Weather frost**](docs/GUIDE.md#weather-frost): the glass mists, frosts and freezes over with the
  weather where you are.
- **Mouse pointer styles**, on the **Pointer and desktop** page.

## Undo or remove

- **Restore original** (in the app, under About and restore) puts your desktop back exactly as it was before the first Apply.
- **Remove Everglass…** (under About and restore) puts your original look back and then
  removes the app. `sudo dnf remove everglass` (Ubuntu: `sudo apt remove everglass`,
  Arch: `sudo pacman -Rc everglass`) does the same, unless you switched off
  **Put my original look back** (also under About and restore): then your look stays as it is.
- Your settings stay for a later install. The guide has the steps for a
  [clean slate](docs/GUIDE.md#a-clean-slate).

## Help

- **No glass on the panel and menus?** Log out and back in once.
- **Glass paused, or another theme took over?** The app shows a banner with the button that fixes it.
- **Desktop won't start or looks broken?** Press **Ctrl+Alt+F3**, log in, and run `everglass revert`.
  It puts your original look back without a desktop.

There is more in [the guide](docs/GUIDE.md#if-the-glass-doesnt-show). To report a problem, run
`everglass report` and paste the result into a [new issue](https://github.com/djshiye/fedora-glass/issues/new/choose). It leaves out your
name, host name, e-mail address and home folder. Read it before you paste it.

## How the glass works

The glass is modelled on how real glass behaves, using the physics of light that optics textbooks
describe, not a flat blur with a glow painted on. Each panel, menu and window sits on a live,
blurred copy of what's behind it, seen through a slab of glass with a rounded edge:

- **Refraction:** light bends where it enters the curved edge (Snell's law), so the rim magnifies
  what's behind it while the flat middle stays true.
- **Dispersion:** each colour bends by a slightly different amount, so the edge splits light into a
  faint rainbow.
- **Reflection:** the glass reflects about 4 % of light head-on and much more at grazing angles
  (Fresnel), so the rim catches light the way a real pane does.
- **Absorption:** light crossing more glass near the edge comes out a shade darker (Beer-Lambert).

<p align="center"><img src="docs/screenshots/glass-edge.png" width="860" alt="Close-up: the rounded glass edge of the calendar bending the terminal colours behind it"></p>

The edge shape builds on Kyant's [AndroidLiquidGlass](https://github.com/Kyant0/AndroidLiquidGlass).

## Safe by design

- It runs as you, with no network access, and changes only your own settings. The one exception is
  the opt-in login screen glass, which asks for your password and changes only the login screen's
  part of GNOME Shell's theme.
- Every file and setting is backed up before its first change, and **See changes** lists
  everything before **Apply** touches it.

## For the terminal and for developers

```sh
everglass                     # open the app
everglass apply --frost 0.3   # 0 = liquid, 1 = frosted
everglass status              # which parts are available
everglass revert              # restore the original look
everglass report              # a bug report to paste into an issue (no personal data)
```

To run it from source:

```sh
git clone https://github.com/djshiye/fedora-glass everglass && cd everglass
./install.sh      # installs to your home folder; ./uninstall.sh removes it
```

App developers can match the desktop's colours with [docs/TOKENS.md](docs/TOKENS.md).

## License

[MIT](LICENSE). The edge shape from AndroidLiquidGlass is Apache 2.0, see
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Not affiliated with the GNOME Foundation, the Fedora Project, Canonical or Arch Linux.
