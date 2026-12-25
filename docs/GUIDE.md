# Everglass guide

The longer answers. For installing, see the [README](../README.md#install).

- [What it themes](#what-it-themes)
- [After Apply and after updates](#after-apply-and-after-updates)
- [Weather frost](#weather-frost)
- [Glass login screen](#glass-login-screen)
- [A clean slate](#a-clean-slate)
- [If the glass doesn't show](#if-the-glass-doesnt-show)

## What it themes

Everglass works on **GNOME as it comes**: the top bar, the overview and its dash, Quick Settings,
the calendar and your apps all get glass, with no extensions to install first.

If you use **ActionBar**, **Dash to Panel**, **Dash to Dock** or **Ubuntu Dock**, **ArcMenu** or **Spawn**, it
themes those to match as well. The app looks at what you have and only shows the options that apply
to your desktop.

It draws its own glass, so if you use **Blur my Shell** you can simply remove it. While it is still
installed, Everglass switches off the parts that would blur the same things twice.

It also themes GTK 3, GTK 4 and libadwaita apps (Files included), Flatpak apps, Ptyxis, GNOME
Terminal, Kitty, Ghostty, Alacritty, Foot and WezTerm, Qt apps (through Kvantum), the lock screen
and, if you opt in, the login screen. The app's **Apps** page lists every part, shows which ones you
have, and has a switch for each.

**Alt+Tab** shows app icons only and never opens the row of window previews after a short pause.
Alt+\` still switches between the windows of one app. To get GNOME's own Alt+Tab back, turn off
**Alt+Tab without window previews** on the **Pointer and desktop** page and press **Apply**.

## After Apply and after updates

Apps you open after an Apply have the new look at once. The app names the open ones that still show
the old look: close and reopen those. For Files there is **Restart Files**, which brings it back at
the same folders and waits while it is still copying.

The first time, log out and back in once. A full restart is not needed. The app's **Log out now**
button opens GNOME's log out dialog, also on a PC whose system menu has no Log Out item.

You don't need to press **Apply** after an update. The next time you log in (or restart), Everglass
puts your look in again with the new version's fixes, using the settings of your last Apply. If the
glass itself changed, one log out and back in is enough, also when GNOME Software installs the update
while you restart. If you used **Restore original**, an update leaves your desktop alone. Glass on the
login screen is brought up to date by the update itself, without asking for your password.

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

## A clean slate

After removing Everglass, your settings stay in `~/.config/liquid-glass`, so a later install finds
them. Its speed and safe-mode notes stay in `~/.cache/liquid-glass`, with a small copy of your
wallpaper if it is a `.jxl` picture (Fedora's own are): the app's previews show that copy.

To clear both: `rm -rf ~/.config/liquid-glass ~/.cache/liquid-glass`. If you installed with
`./install.sh`, `./uninstall.sh` clears the notes and asks about the settings.

On Arch, the install also added a repository and a key. To take those out too, delete the
`[everglass]` block (three lines) from `/etc/pacman.conf`, then run
`sudo pacman-key --delete D49A308168257FDBF9D5AE14BD1AC1C6F56A7252`. If you first installed it as
Fedora Glass, the block is called `[fedora-glass]`.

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
