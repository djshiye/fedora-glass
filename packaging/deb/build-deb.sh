#!/bin/sh
# Builds the Ubuntu/Debian packages: packaging/deb/build-deb.sh VERSION OUT_DIR
# Needs dpkg-deb only. Run from the source folder.
#
#   everglass_VERSION-1      the app
#   fedora-glass_VERSION-0   the same app under its old name, with the new apt source. A PC with
#                            fedora-glass 1.9.2 or older gets this from its old source (apt/),
#                            whose pin lets nothing but that name through.
#   fedora-glass_VERSION-1   an empty package that brings everglass, for its next update,
#                            which comes from the new source (deb/).
set -eu
ver="$1"
out="$2"
case "$ver" in *[!0-9.]*|'') echo "bad version: $ver" >&2; exit 1 ;; esac
src="$(pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$out"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git log -1 --format=%ct 2>/dev/null || date +%s)}"

# pack FOLDER NAME VERSION: xz for both members, so the signing script can read the control
# file with Python alone.
pack() {
    (cd "$1" && find . -path ./DEBIAN -prune -o -type f -printf '%P\n' | LC_ALL=C sort | xargs -d '\n' md5sum) > "$1/DEBIAN/md5sums"
    dpkg-deb --root-owner-group -Zxz --build "$1" "$out/$2_$3_all.deb" >/dev/null
    echo "$out/$2_$3_all.deb"
}
# postrm knows our source and pin by their entries (comments aside), as postinst does.
entries_sum() { sed -e 's/[[:space:]]*$//' -e '/^#/d' -e '/^$/d' "$1" | sha256sum | cut -d' ' -f1; }

# app NAME VERSION RELATIONS: the whole app as the package NAME.
app() {
    root="$work/$1"
    mkdir "$root"
    sh packaging/install-tree.sh "$src" "$root"
    # Debian keeps licences with the docs.
    doc="$root/usr/share/doc/$1"
    install -d "$doc"
    mv "$root/usr/share/licenses/everglass/"* "$doc/"
    rm -r "$root/usr/share/licenses"
    echo "Everglass is MIT licensed, with Apache-2.0 parts and pointer styles under GPL-3.0-only, GPL-2.0 or CC-BY-SA-4.0; see LICENSE, Apache-2.0.txt, GPL-3.0.txt, GPL-2.0.txt, CC-BY-SA-4.0.txt and THIRD-PARTY-NOTICES.md here." > "$doc/copyright"
    # The repository it updates from, its key and the pin that lets only everglass through.
    # The source and the pin are not conffiles: postinst puts them in /etc/apt from here and
    # postrm takes them out again, so `apt remove` never leaves a source whose key is gone.
    # The ones of the old name are only there to know them by.
    # earlier/: the source as older versions put it there, so postinst knows it as ours.
    for f in everglass.sources everglass-mirrors.list everglass.pref old-name/fedora-glass.sources old-name/fedora-glass.pref \
             earlier/everglass.sources earlier/everglass.pref; do
        install -Dm644 "packaging/deb/$f" "$root/usr/share/fedora-glass/apt/$f"
    done
    install -Dm644 packaging/RPM-GPG-KEY-fedora-glass "$root/usr/share/keyrings/fedora-glass.asc"
    install -d "$root/DEBIAN"
    size="$(du -sk --exclude=DEBIAN "$root" | cut -f1)"
    sed -e "s/@PACKAGE@/$1/" -e "s/@VERSION@/$2/" -e "s/@SIZE@/$size/" -e "s/@RELATIONS@/$3/" packaging/deb/control.in > "$root/DEBIAN/control"
    install -m755 packaging/deb/preinst packaging/deb/postinst packaging/deb/prerm "$root/DEBIAN/"
    sed -e "s/@SOURCES_SUM@/$(entries_sum packaging/deb/everglass.sources)/" \
        -e "s/@PREF_SUM@/$(entries_sum packaging/deb/everglass.pref)/" \
        -e "s/@OLD_SOURCES_SUM@/$(entries_sum packaging/deb/old-name/fedora-glass.sources)/" \
        -e "s/@OLD_PREF_SUM@/$(entries_sum packaging/deb/old-name/fedora-glass.pref)/" packaging/deb/postrm > "$root/DEBIAN/postrm"
    chmod 755 "$root/DEBIAN/postrm"
    pack "$root" "$1" "$2"
}
elite="elite (<< 0.2.0~)"
app everglass "$ver-1" "Provides: fedora-glass (= $ver-1)\\nReplaces: fedora-glass (<< $ver-1~), $elite\\nBreaks: fedora-glass (<< $ver-1~), $elite"
app fedora-glass "$ver-0" "Replaces: $elite\\nBreaks: $elite"

# Any Everglass will do, not only this version: going back to an older one would be refused.
root="$work/moves"
install -d "$root/DEBIAN" "$root/usr/share/doc/fedora-glass"
echo "Everglass is MIT licensed; see /usr/share/doc/everglass." > "$root/usr/share/doc/fedora-glass/copyright"
cat > "$root/DEBIAN/control" <<CONTROL
Package: fedora-glass
Version: $ver-1
Architecture: all
Maintainer: Dino Klisura <115914552+djshiye@users.noreply.github.com>
Depends: everglass (>= 2.0.0-1)
Section: oldlibs
Priority: optional
Homepage: https://github.com/djshiye/fedora-glass
Description: Fedora Glass is now called Everglass (empty package)
 It only brings everglass, and can be removed once that is installed.
CONTROL
pack "$root" fedora-glass "$ver-1"
