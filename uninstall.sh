#!/usr/bin/env bash
# Restore your original look and remove Everglass.
set -euo pipefail

data="${XDG_DATA_HOME:-$HOME/.local/share}"
config="${XDG_CONFIG_HOME:-$HOME/.config}"
state="${XDG_STATE_HOME:-$HOME/.local/state}"
cache="${XDG_CACHE_HOME:-$HOME/.cache}"
bin="$HOME/.local/bin"

# Stop the dark/light watcher first so it can't re-apply anything mid-way.
systemctl --user disable --now liquid-glass-watch.service 2>/dev/null || true

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
lg=()
if [[ -x "$bin/everglass" ]]; then
  lg=("$bin/everglass")
elif [[ -x "$bin/fedora-glass" ]]; then      # its name up to 1.9.2
  lg=("$bin/fedora-glass")
elif [[ -x "$bin/liquid-glass" ]]; then
  lg=("$bin/liquid-glass")
elif [[ -d "$here/fedoraglass" ]]; then
  # launcher gone: run the copy next to this script, so the backup is still restored
  lg=(/usr/bin/python3 -I -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from fedoraglass.__main__ import main; sys.exit(main())' "$here")
fi
if ((${#lg[@]})); then
  echo "Restoring your original settings and files..."
  if ! "${lg[@]}" revert; then
    echo "Some items could not be restored (see above). Everglass is left installed so you can retry:"
    echo "  everglass revert && ./uninstall.sh"
    exit 1
  fi
elif [[ -f "$state/liquid-glass/backup/manifest.json" ]]; then
  # never delete the only record of your original look
  echo "Cannot run Everglass to restore your original look; the backup in $state/liquid-glass is kept." >&2
  exit 1
fi

rm -f "$config/systemd/user/liquid-glass-watch.service"
systemctl --user daemon-reload 2>/dev/null || true

rmdir "$data/gnome-shell/extensions/liquid-glass@djshiye.github.io" 2>/dev/null || true
rm -rf "$data/liquid-glass" "$data/themes/Everglass" "$data/themes/FedoraGlass" "$data/themes/LiquidGlass" "$state/liquid-glass"
# Its safe-mode and speed notes are no settings: left behind, a new install would start in safe mode.
# rm never follows a link, so a link in its place goes alone.
rm -rf "$cache/liquid-glass"
rm -rf "$data"/icons/fedora-glass-*     # the pointer styles; every one starts with this name
rm -f "$bin/everglass" "$bin/fedora-glass" "$bin/liquid-glass" \
      "$data/applications/io.github.djshiye.LiquidGlass.desktop" \
      "$data/icons/hicolor/scalable/apps/io.github.djshiye.LiquidGlass.svg"

read -r -p "Also delete your Everglass settings ($config/liquid-glass)? [y/N] " ans || ans=n
[[ "$ans" =~ ^[Yy] ]] && rm -rf "$config/liquid-glass"
# This takes away the copy installed from here. The everglass package (next to which
# ./install.sh --alongside-package put it) stays, with its app and watcher: say so.
pkg=""
for name in everglass fedora-glass liquid-glass; do      # its name now, and before the renames
  if command -v rpm >/dev/null && rpm -q "$name" >/dev/null 2>&1; then
    pkg="sudo dnf remove $name"; break
  elif command -v dpkg-query >/dev/null && dpkg-query -W -f='${Status}' "$name" 2>/dev/null | grep -q 'ok installed'; then
    pkg="sudo apt remove $name"; break
  elif command -v pacman >/dev/null && pacman -Qq "$name" 2>/dev/null | grep -qx "$name"; then
    pkg="sudo pacman -Rc $name"; break
  fi
done
if [[ -n "$pkg" ]]; then
  echo "This copy of Everglass is removed. The everglass package is still installed; to remove it too, run: $pkg"
  echo "Log out and back in to clear this copy from GNOME Shell completely."
else
  echo "Everglass is removed. Log out and back in to clear it from GNOME Shell completely."
fi
