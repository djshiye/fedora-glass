<h1 align="center">
  <img src="data/icons/io.github.djshiye.LiquidGlass.svg" width="96" alt=""><br>
  Everglass
</h1>

<p align="center">A glass look for the whole GNOME desktop, with an app to tune it from liquid to frosted.</p>

https://github.com/user-attachments/assets/e523a812-8b07-4e61-8f05-ac63be60f7a3

<p align="center">Made for <b>GNOME 50 and 51</b> on <b>Fedora</b> (44, 45), <b>Ubuntu</b> (26.04 LTS, 26.10) and <b>Arch Linux</b>.</p>

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/desktop.jpg" alt="Files and the terminal on glass over a purple starfield, with the glass taskbar"><br><sub><b>Your desktop in glass.</b> Apps, terminal and taskbar.</sub></td>
    <td width="50%"><img src="docs/screenshots/arcmenu.jpg" alt="ArcMenu open as a glass panel over Files and the terminal"><br><sub><b>Menus made of glass.</b> ArcMenu and every pop-up.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/snap-preview.jpg" alt="A window dragged to the left edge: the snap preview is a pane of glass that blurs Files behind it"><br><sub><b>Glass snap preview.</b> New in 1.6.</sub></td>
    <td><img src="docs/screenshots/calendar.jpg" alt="The calendar and notifications as glass over the terminal"><br><sub><b>Calendar and notifications.</b> The terminal shows through.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/quick-settings.jpg" alt="Quick Settings as glass, with the Glass quick toggle"><br><sub><b>Quick Settings.</b> With a Glass toggle.</sub></td>
    <td><img src="docs/screenshots/lock-screen.jpg" alt="The lock screen over the starfield: a thin clock, and your picture on the edge of a glass card for the password"><br><sub><b>Lock screen.</b> A glass card for your password.</sub></td>
  </tr>
</table>

## Install

Pick your Linux. Each one installs the same app, and from then on your normal system update brings
new versions.

Everglass used to be called **Fedora Glass**. If you have that, there is nothing to install: your
system updates bring Everglass and keep your look (on Fedora and Ubuntu it takes two updates, one
after the other). The web addresses, the key file and some folders keep the old name.

**Fedora**

```sh
k=$(mktemp) && curl -fsSLo "$k" https://djshiye.github.io/fedora-glass/RPM-GPG-KEY-fedora-glass &&
{ [ "$(gpg --show-keys --with-colons "$k" | awk -F: '$1 == "pub" { getline; print $10 }')" = D49A308168257FDBF9D5AE14BD1AC1C6F56A7252 ] || { echo "Stopped: not the Everglass key."; false; }; } &&
sudo install -Dm644 "$k" /etc/pki/rpm-gpg/RPM-GPG-KEY-fedora-glass && sudo rpm --import "$k" &&
printf '[everglass-setup]\nname=Everglass\nbaseurl=https://djshiye.github.io/fedora-glass/rpms/\nincludepkgs=everglass\ngpgcheck=1\nrepo_gpgcheck=1\ngpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-fedora-glass\nmetadata_expire=1h\n' | sudo tee /etc/yum.repos.d/everglass-setup.repo >/dev/null &&
sudo dnf install everglass
sudo rm -f /etc/yum.repos.d/everglass-setup.repo
```

**Ubuntu**

```sh
k=$(mktemp) && wget -qO "$k" https://djshiye.github.io/fedora-glass/RPM-GPG-KEY-fedora-glass &&
{ [ "$(gpg --show-keys --with-colons "$k" | awk -F: '$1 == "pub" { getline; print $10 }')" = D49A308168257FDBF9D5AE14BD1AC1C6F56A7252 ] || { echo "Stopped: not the Everglass key."; false; }; } &&
sudo install -Dm644 "$k" /usr/share/keyrings/fedora-glass.asc &&
printf 'Types: deb\nURIs: https://djshiye.github.io/fedora-glass/deb/\nSuites: ./\nSigned-By: /usr/share/keyrings/fedora-glass.asc\n' | sudo tee /etc/apt/sources.list.d/everglass-setup.sources >/dev/null &&
sudo apt update && sudo apt install everglass
sudo rm -f /etc/apt/sources.list.d/everglass-setup.sources
```

**Arch Linux**

```sh
k=$(mktemp) && curl -fsSLo "$k" https://djshiye.github.io/fedora-glass/RPM-GPG-KEY-fedora-glass &&
{ [ "$(gpg --show-keys --with-colons "$k" | awk -F: '$1 == "pub" { getline; print $10 }')" = D49A308168257FDBF9D5AE14BD1AC1C6F56A7252 ] || { echo "Stopped: not the Everglass key."; false; }; } &&
sudo pacman-key --add "$k" &&
sudo pacman-key --lsign-key D49A308168257FDBF9D5AE14BD1AC1C6F56A7252 &&
{ grep -q '^\[everglass\]' /etc/pacman.conf || printf '\n[everglass]\nSigLevel = Required DatabaseRequired\nServer = https://djshiye.github.io/fedora-glass/arch\n' | sudo tee -a /etc/pacman.conf >/dev/null; } &&
sudo pacman -Syu everglass
```

On Arch this also upgrades your whole system. That is how pacman works after a repository is
added: Arch does not support installing one package from a freshly synced database without
upgrading the rest ("partial upgrades" can break the system), so the block asks for the full
upgrade. It may be large, and may want a reboot.

Then:

1. Open **Everglass** from the app grid.
2. Pick a look with the **Liquid ↔ Frosted** slider and press **Apply**. Apps you open from now on
   have it at once. The app names the open ones that still show the old look: close and reopen those.
   For Files there is **Restart Files**, which brings it back at the same folders and waits while it
   is still copying.
3. Log out and back in once. That is enough: the glass on the panel and menus appears when GNOME
   starts again, so a full restart is not needed. The app's **Log out now** button opens GNOME's
   log out dialog for you, also on a PC whose system menu has no Log Out item.

**Updates** come with the rest of your system: `sudo dnf upgrade` on Fedora, `sudo apt update && sudo apt upgrade`
on Ubuntu, `sudo pacman -Syu` on Arch. They are served from GitHub Pages, and every package and
repository index is signed with the maintainer's own OpenPGP key
([how the signing works](docs/SIGNING.md)). The blocks above trust only the key with the fingerprint
`D49A 3081 6825 7FDB F9D5 AE14 BD1A C1C6 F56A 7252`, so a swapped key file is refused. If dnf asks you
to accept the key, check that it shows that fingerprint (dnf writes it without spaces:
`D49A308168257FDBF9D5AE14BD1AC1C6F56A7252`) and answer `y`.

You don't need to press **Apply** after an update. The next time you log in (or restart), Everglass
puts your look in again with the new version's fixes, using the settings of your last
Apply. If the glass itself changed, one log out and back in is enough, also when GNOME Software
installs the update while you restart. If it didn't, you don't need one.
If you used **Restore original**, an update leaves your desktop alone. Glass on the login
screen is brought up to date by the update itself, without asking for your password.

## Also on by default

A few things are on after your first Apply, so it helps to know about them:

- **Alt+Tab shows app icons only.** It never opens the row of window previews after a short
  pause. Alt+\` still switches between the windows of one app. To get GNOME's own Alt+Tab back,
  turn off **Alt+Tab without window previews** on the **Pointer and desktop** page and press
  **Apply**.
- **Mouse pointer styles.** The **Pointer and desktop** page has a picker for the pointer's look
  and size. Nothing changes on your desktop until you press **Apply**.
- **Soft edge light on buttons.** In GNOME's menus and in your apps, buttons have a thin light on
  their edge. **Buttons** on the **Glass** page also has **Shiny**, the brighter edge of earlier
  versions, and **Flat**.
- **Pause the glass from Quick Settings.** For a game or a screen share, switch the **Glass**
  toggle off in Quick Settings (top right) and the glass pauses at once. Switch it on again to
  bring it back.

## Works with

Everglass works on **GNOME as it comes**: the top bar, the overview and its dash, Quick Settings,
the calendar and your apps all get glass, with no extensions to install first.

If you use **Dash to Panel**, **Dash to Dock** or **Ubuntu Dock**, **ArcMenu** or **Spawn**, it
themes those to match as well. The app looks at what you have and only shows the options that apply
to your desktop.

It draws its own glass, so if you use **Blur my Shell** you can simply remove it. While it is still
installed, Everglass switches off the parts that would blur the same things twice.

It also themes GTK 3, GTK 4 and libadwaita apps (Files included), Flatpak apps, Ptyxis, GNOME
Terminal, Kitty, Ghostty, Alacritty, Foot and WezTerm, Qt apps (through Kvantum), the lock screen and, if you opt in, the login screen. The app's
**Apps** page lists every part, shows which ones you have, and has a switch for each.

<p align="center"><img src="docs/screenshots/app.png" width="860" alt="The Everglass app: Home page with the live preview, looks, glass slider and colour"></p>

## Weather frost

The glass can follow the weather where you are. It is off until you turn on **Frost with the
weather** on the **Glass** page and press **Apply**. When it is cool outside the glass mists over a
little, when it is cold it frosts, and below freezing it freezes over: the ice glows from within,
frost gathers at its edges and cold vapour drifts off the menus while you use them. Frozen glass is
also firmer under a press. You pick the temperatures on the same card.

It uses the place you set in GNOME Weather and only the weather GNOME already shows in its calendar
menu. Nothing new is told about where you are, and it costs nothing while your desktop is idle.

## Glass login screen

The login screen can get the same look as the lock screen: your wallpaper softly blurred, a thin
clock, and your picture on the edge of one glass card for the password. It is off until you ask for it.

To turn it on, open the app, go to **Lock and login** and press **Turn on glass login screen**.
It asks for your password.

It stays safe. At first it is on trial, until you log in once. It turns itself off at the next
start if the login screen had trouble, or if nobody could log in. Nobody is left locked out.

Ways back:

- The app's **Turn off** button.
- From a text console (press Ctrl+Alt+F3 at the login screen): `sudo everglass login-screen off`
- From the boot menu: add `fedora-glass-login=off` to the kernel line for one start.
- Removing the package.

Turn the glass login screen off first before you go back to version 1.6.0 or older, and before
you remove the package on Fedora Silverblue or another Atomic desktop (`rpm-ostree uninstall`):
neither can switch it off for you.

A note on privacy: with **My wallpaper**, a copy of your wallpaper is stored where the login
screen can read it (`/etc/fedora-glass/login`). Anyone at the PC can see it.

## Undo or remove

- **Restore original** (in the app, under About and restore) puts your desktop back exactly as it was before the first Apply.
- **Remove Everglass…** (under About and restore) puts your original look back and then
  removes the app. `sudo dnf remove fedora-glass` (Ubuntu: `sudo apt remove fedora-glass`,
  Arch: `sudo pacman -Rc everglass`) does the same, unless you switched off
  **Put my original look back** (also under About and restore): then your look stays as it is.
- Your Everglass settings stay in `~/.config/liquid-glass`, so a later install finds them. Its
  speed and safe-mode notes stay in `~/.cache/liquid-glass`, with a small copy of your wallpaper if it
  is a `.jxl` picture (Fedora's own are): the app's previews show that copy. For a clean slate after removing, delete both folders
  (`rm -rf ~/.config/liquid-glass ~/.cache/liquid-glass`). If you installed with `./install.sh`,
  `./uninstall.sh` clears the notes and asks about the settings.
- On Arch, the install also added a repository and a key. To take those out too, delete the
  `[fedora-glass]` block (three lines) from `/etc/pacman.conf`, then run
  `sudo pacman-key --delete D49A308168257FDBF9D5AE14BD1AC1C6F56A7252`.

## If the glass doesn't show

- **Log out and back in once.** GNOME only starts the glass when it starts. Until then your apps are
  themed but the panel and menus are not, and the app says **Log out to finish**.
- **Open the Apps page.** It lists every part and whether it is switched on. **Check again** looks
  for apps and extensions you installed after the last Apply.
- **Look for a banner at the bottom of the app.** If the glass kept failing it pauses itself, and
  **Turn glass back on** starts it again. If another theme replaced the look, **Re-apply** brings it
  back.
- **Quick pause:** the **Glass** toggle in Quick Settings switches the glass off and on again
  without changing anything else.
- Still stuck? **Restore original** puts everything back.

### If your desktop won't start or looks broken

You can get out of this without a working desktop:

1. Press **Ctrl+Alt+F3** to open a text console and log in with your user name and password.
2. Run `everglass revert`. It puts your original look back and works without a desktop.
3. If you turned on the glass login screen, also run `sudo everglass login-screen off`.
4. Return to the desktop with **Ctrl+Alt+F2** (some systems use F1), or run `reboot`.

If the Shell itself is the problem, `gnome-extensions disable liquid-glass@djshiye.github.io`
switches only the glass extension off, then log out and back in.

### Report a problem

Run `everglass report` (or press **Copy bug report** under **About** in the app) and paste the
result into a [new issue](https://github.com/djshiye/fedora-glass/issues/new/choose). It lists your
versions, session type, screen scale, enabled extensions, the settings that differ from the
defaults and the last 50 log lines of Everglass. It leaves out your user name, host name,
e-mail address, home folder (shown as `~`) and wallpaper path. Read it before you paste it; it is
plain text.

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

Idle glass costs nothing, and **Reduce animation** turns the motion off.

The edge shape builds on Kyant's [AndroidLiquidGlass](https://github.com/Kyant0/AndroidLiquidGlass).

## Safe by design

- It runs as you, with no network access, and changes only your own settings. The one exception is
  the opt-in login screen glass, which asks for your password and changes only the login screen's
  part of GNOME Shell's theme.
- Every file and setting is backed up before its first change, and **See changes** lists
  everything before **Apply** touches it.

## Command line

```sh
everglass                     # open the app
everglass apply --frost 0.3   # 0 = liquid, 1 = frosted
everglass status              # which parts are available
everglass revert              # restore the original look
everglass report              # a bug report to paste into an issue (no personal data)
```

## From source

```sh
git clone https://github.com/djshiye/fedora-glass && cd fedora-glass
./install.sh      # installs to your home folder; ./uninstall.sh removes it
```

App developers can match the desktop's colours with [docs/TOKENS.md](docs/TOKENS.md).

## License

[MIT](LICENSE). The edge shape from AndroidLiquidGlass is Apache 2.0, see
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
