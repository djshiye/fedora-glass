#!/bin/bash
# A PC with Fedora Glass 1.9.2 moves to Everglass by `apt upgrade`, as on a real Ubuntu:
#
#   packaging/deb/move-test.sh OUT_DIR      (as root, in a throwaway Ubuntu container)
#
# OUT_DIR has the debs of this version (build-deb.sh). Fedora Glass 1.9.2 comes from its own
# release. The site is played on this machine under its real name and over https, because the
# pin that 1.9.2 installed goes by that name; its two repositories are made and signed the way
# packaging/fedora-glass-sign does, with a key made here that exists only for this run.
set -euo pipefail
out="$(realpath "$1")"
src="$(cd "$(dirname "$0")/../.." && pwd)"
ver="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$src/fedoraglass/__init__.py")"
[ -n "$ver" ] || { echo "no version found" >&2; exit 1; }
OLD_SHA256=4f428621c3026180ee99d5931417c5575605dc6a2236f1e875ca477b8a6072bd
work="$(mktemp -d)"
chmod 755 "$work"
export DEBIAN_FRONTEND=noninteractive GNUPGHOME="$work/gnupg"
say() { printf '\n== %s\n' "$*"; }
fail() { echo "FAILED: $*" >&2; exit 1; }

apt-get update -qq
apt-get install -y -qq --no-install-recommends ca-certificates curl gpg gpg-agent openssl python3 dbus dbus-user-session >/dev/null
[ -s "$work/old.deb" ] || curl -fsSL --retry 3 -o "$work/old.deb" "${OLD_DEB_URL:-https://github.com/djshiye/fedora-glass/releases/download/v1.9.2/fedora-glass.deb}"
echo "$OLD_SHA256  $work/old.deb" | sha256sum --quiet -c -

say "The two repositories, signed with a key made for this run"
mkdir -m700 "$GNUPGHOME"
gpg --batch --quiet --passphrase '' --quick-gen-key "Move test" rsa3072 sign 1d
site="$work/www/fedora-glass"
mkdir -p "$site/apt" "$site/deb"
cp "$work/old.deb" "$site/apt/fedora-glass_1.9.2-1_all.deb"
cp "$out/fedora-glass_$ver-0_all.deb" "$site/apt/"
cp "$out/everglass_$ver-1_all.deb" "$out/fedora-glass_$ver-1_all.deb" "$site/deb/"
for d in "$site/apt" "$site/deb"; do
    SOURCE_DATE_EPOCH="$(date +%s)" python3 -I "$src/packaging/repo_index.py" apt "$d"
    gpg --batch --quiet --yes --clearsign -o "$d/InRelease" "$d/Release"
done
gpg --armor --export > "$work/test-key.asc"

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=djshiye.github.io -addext subjectAltName=DNS:djshiye.github.io \
    -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,digitalSignature,keyCertSign \
    -keyout "$work/tls.key" -out /usr/local/share/ca-certificates/move-test.crt 2>/dev/null
echo "127.0.0.1 djshiye.github.io" >> /etc/hosts
printf 'Acquire::https::djshiye.github.io { Proxy "DIRECT"; CaInfo "/usr/local/share/ca-certificates/move-test.crt"; };\n' > /etc/apt/apt.conf.d/99move-test
python3 -I - "$work" <<'PY' &
import functools, http.server, ssl, sys
work = sys.argv[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"      # apt takes a connection cut without a TLS goodbye as an error
    def log_message(self, *a): pass
s = http.server.ThreadingHTTPServer(("127.0.0.1", 443), functools.partial(Quiet, directory=work + "/www"))
c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
c.load_cert_chain("/usr/local/share/ca-certificates/move-test.crt", work + "/tls.key")
s.socket = c.wrap_socket(s.socket, server_side=True)
s.serve_forever()
PY
server=$!
trap 'kill "$server" 2>/dev/null; rm -rf "$work"' EXIT

# Every version of the package brings Dino's key: the test's own takes its place for apt.
test_key() { install -m644 "$work/test-key.asc" /usr/share/keyrings/fedora-glass.asc; }
update() { test_key; apt-get update -qq -o APT::Update::Error-Mode=any; }
version_of() { dpkg-query -W -f='${db:Status-Status} ${Version}' "$1" 2>/dev/null || echo none; }
is() { [ "$(version_of "$1")" = "$2" ] || fail "$1 is '$(version_of "$1")', not '$2'"; }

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
no_apt_entries() { [ -z "$(ls /etc/apt/sources.list.d/*glass.sources* /etc/apt/preferences.d/*glass.pref* 2>/dev/null)" ]; }
clean() {
    local have=() p
    for p in everglass fedora-glass; do if [ "$(version_of "$p")" != none ]; then have+=("$p"); fi; done
    apt-get purge -y -qq "${have[@]}" >/dev/null
    no_apt_entries || fail "an apt entry is left after the removal"
    bash "$src/qa/package-smoke.sh" --removed
    look_is_on && fail "the removal left the look on"
    return 0
}
old_pc() {
    apt-get install -y -qq --no-install-recommends "$work/old.deb" >/dev/null
    is fedora-glass "installed 1.9.2-1"
    [ -f /etc/apt/sources.list.d/fedora-glass.sources ] || fail "1.9.2 brought no apt source"
    look_on
}
moved() {
    is everglass "installed $ver-1"
    look_is_on || fail "the move took the look off"
    everglass --version
    bash "$src/qa/package-smoke.sh"
    local d
    for d in "sources.list.d/@.sources" "preferences.d/@.pref"; do
        [ -f "/etc/apt/${d/@/everglass}" ] || fail "/etc/apt/${d/@/everglass} is not there"
        [ ! -e "/etc/apt/${d/@/fedora-glass}" ] || fail "/etc/apt/${d/@/fedora-glass} is still there"
    done
    update
}

say "Two upgrades, 1.9.2 to everglass $ver"
old_pc
[ "$(watcher)" = enabled ] || fail "1.9.2 did not turn its watcher on"
update; apt-get upgrade -y -qq --with-new-pkgs >/dev/null
is fedora-glass "installed $ver-0"
look_is_on || fail "the first upgrade took the look off"
update; apt-get upgrade -y -qq --with-new-pkgs >/dev/null
is fedora-glass "installed $ver-1"
moved
[ "$(watcher)" = enabled ] || fail "the move turned the watcher off"
say "The empty package can go, and everglass stays"
apt-get purge -y -qq fedora-glass >/dev/null
apt-get autoremove -y -qq >/dev/null
moved
clean

say "The same, on a PC whose owner turned the watcher off"
old_pc
systemctl --global disable liquid-glass-watch.service 2>/dev/null
update; apt-get upgrade -y -qq --with-new-pkgs >/dev/null
update; apt-get upgrade -y -qq --with-new-pkgs >/dev/null
moved
[ "$(watcher)" = disabled ] || fail "the move turned the watcher on again"
clean

say "One upgrade, then apt install everglass"
old_pc
update; apt-get upgrade -y -qq --with-new-pkgs >/dev/null
update; apt-get install -y -qq --no-install-recommends everglass >/dev/null
moved
clean

say "The package under the old name on its own: removing it undoes everything"
old_pc
update; apt-get upgrade -y -qq --with-new-pkgs >/dev/null
is fedora-glass "installed $ver-0"
clean
echo "the move with apt works"
