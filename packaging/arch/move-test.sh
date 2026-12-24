#!/bin/bash
# A PC with Fedora Glass 1.9.2 moves to Everglass by one `pacman -Syu`:
#
#   packaging/arch/move-test.sh OUT_DIR      (as root, in a throwaway Arch container)
#
# OUT_DIR has the packages of this version (build-pkg.sh). Fedora Glass 1.9.2 comes from its
# own release. The repository is made and signed the way packaging/fedora-glass-sign does, with
# a key made here that exists only for this run.
set -euo pipefail
out="$(realpath "$1")"
src="$(cd "$(dirname "$0")/../.." && pwd)"
ver="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$src/fedoraglass/__init__.py")"
[ -n "$ver" ] || { echo "no version found" >&2; exit 1; }
OLD_SHA256=8e0296fdc0a8f95995f350b445aee2e21388ec25611087c6f99ba8bc6b6b6b56
work="$(mktemp -d)"
chmod 755 "$work"
trap 'rm -rf "$work"' EXIT
say() { printf '\n== %s\n' "$*"; }
fail() { echo "FAILED: $*" >&2; exit 1; }

curl -fsSL --retry 3 -o "$work/old.pkg.tar.xz" "${OLD_PKG_URL:-https://github.com/djshiye/fedora-glass/releases/download/v1.9.2/fedora-glass.pkg.tar.xz}"
echo "$OLD_SHA256  $work/old.pkg.tar.xz" | sha256sum --quiet -c -

say "The repository, signed with a key made for this run"
export GNUPGHOME="$work/gnupg"
mkdir -m700 "$GNUPGHOME"
gpg --batch --quiet --passphrase '' --quick-gen-key "Move test" rsa3072 sign 1d
fpr="$(gpg --list-keys --with-colons | awk -F: '$1 == "fpr" { print $10; exit }')"
gpg --armor --export > "$work/key.asc"
pacman-key --init >/dev/null 2>&1       # a container image has no key of its own to trust others with
pacman-key --add "$work/key.asc" >/dev/null
pacman-key --lsign-key "$fpr" >/dev/null
# publish PACKAGE...: what the site has.
publish() {
    rm -rf "$work/arch"; mkdir "$work/arch"
    cp "$@" "$work/arch/"
    local p db name
    for p in "$work"/arch/*.pkg.tar.xz; do gpg --batch --quiet --detach-sign -o "$p.sig" "$p"; done
    for name in everglass fedora-glass; do
        SOURCE_DATE_EPOCH="$(date +%s)" python3 -I "$src/packaging/repo_index.py" arch "$work/arch" "$name"
        for db in "$name.db" "$name.db.tar.gz"; do gpg --batch --quiet --detach-sign -o "$work/arch/$db.sig" "$work/arch/$db"; done
    done
}
cp /etc/pacman.conf "$work/pacman.conf"
# section NAME: pacman.conf as the README's block for that name leaves it.
section() {
    cp "$work/pacman.conf" /etc/pacman.conf
    printf '\n[%s]\nSigLevel = Required DatabaseRequired\nServer = file://%s/arch\n' "$1" "$work" >> /etc/pacman.conf
}
old_pkg="$work/fedora-glass-1.9.2-1-any.pkg.tar.xz"
mv "$work/old.pkg.tar.xz" "$old_pkg"
new_pkgs=("$out/everglass-$ver-1-any.pkg.tar.xz" "$out/fedora-glass-$ver-1-any.pkg.tar.xz")

n=0 home=""
look_on() {
    n=$((n + 1)); home="/home/glass$n"
    useradd -m "glass$n"
    runuser -u "glass$n" -- env -i HOME="$home" PATH="$PATH" sh -c 'mkdir -p ~/.config/gtk-4.0 && echo "/* my own look */" > ~/.config/gtk-4.0/gtk.css
        dbus-run-session -- liquid-glass apply >/dev/null 2>&1' || true
    look_is_on || fail "no look was applied for the test user"
}
look_is_on() { [ "$(cat "$home/.config/gtk-4.0/gtk.css")" != '/* my own look */' ]; }
watcher() { systemctl --global is-enabled liquid-glass-watch.service 2>/dev/null || true; }
is() { [ "$(pacman -Q "$1" 2>/dev/null || echo none)" = "$2" ] || fail "$1 is '$(pacman -Q "$1" 2>/dev/null || echo none)', not '$2'"; }
old_pc() {
    publish "$old_pkg"
    section fedora-glass
    pacman -Syu --noconfirm --needed fedora-glass >/dev/null
    is fedora-glass "fedora-glass 1.9.2-1"
    look_on
}
move() {
    publish "$old_pkg" "${new_pkgs[@]}"
    pacman -Syu --noconfirm > "$work/log" 2>&1 || { cat "$work/log"; fail "pacman -Syu failed"; }
    if grep -iE 'error|exists in filesystem|command failed' "$work/log"; then fail "pacman complained"; fi
    is everglass "everglass $ver-1"
    is fedora-glass "fedora-glass $ver-1"
    look_is_on || fail "the move took the look off"
    everglass --version
    bash "$src/qa/package-smoke.sh"
    pacman -Qkq everglass | grep . && fail "files of everglass are missing"
    [ ! -e /var/lib/fedora-glass/taking-over ] || fail "the note of the move is left"
}
clean() {
    bash "$src/qa/package-smoke.sh" --removed
    look_is_on && fail "the removal left the look on"
    return 0
}

say "1.9.2 to everglass $ver in one upgrade"
old_pc
[ "$(watcher)" = enabled ] || fail "1.9.2 did not turn its watcher on"
move
[ "$(watcher)" = enabled ] || fail "the move turned the watcher off"
say "The empty package can go, and everglass stays"
pacman -R --noconfirm fedora-glass >/dev/null
is everglass "everglass $ver-1"
look_is_on || fail "removing the empty package took the look off"
section everglass
pacman -Syu --noconfirm >/dev/null
pacman -Rc --noconfirm everglass >/dev/null
clean

say "The same, on a PC whose owner turned the watcher off; then removed as the app does it"
old_pc
systemctl --global disable liquid-glass-watch.service 2>/dev/null
move
[ "$(watcher)" = disabled ] || fail "the move turned the watcher on again"
pacman -Rc --noconfirm everglass >/dev/null
is fedora-glass none
clean

say "A new install from the [everglass] section"
section everglass
pacman -Syu --noconfirm everglass >/dev/null
is everglass "everglass $ver-1"
is fedora-glass none
look_on
pacman -R --noconfirm everglass >/dev/null
clean
echo "the move with pacman works"
