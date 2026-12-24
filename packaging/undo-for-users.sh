#!/bin/sh
# Run by `dnf remove everglass` (as root, before the app's files go away).
#
# Everglass changes only each person's own files and settings, so only that person can
# put them back. For everyone with a look applied, this runs `everglass on-remove` as
# that person (never as root): it does what Restore original does, unless they turned
# "Undo my look when Everglass is removed" off in the app. A person who is logged in
# gets it in their running session; anyone else in a short private session.
#
# Each person's run is detached from root's terminal (setsid: a new session with no
# terminal, input from /dev/null), so nothing running as them can type into root's
# terminal (TIOCSTI on older kernels). Its output still shows here, as plain text: on-remove
# passes on no control characters from their files (a crafted backup manifest).
#
# Someone who moved their XDG folders (XDG_STATE_HOME and so on, set in
# ~/.config/environment.d/*.conf, which is how GNOME applications get them) keeps the
# backup there, and the app looks for it there. So those four are read from their
# environment.d files and handed to their run. The files are theirs, so they are read
# as them (a link out of their home gets them nothing they could not read anyway) and
# only looked at, never run (every look at a path under a home is made as that person,
# with a time limit: root may not see into a network home, and a hung one must not hold
# up the removal): plain NAME=VALUE lines (the value may be in one pair of quotes, as
# systemd allows), where only $HOME and ${HOME} are
# expanded and anything else with a $, a backtick or a control character, or a value
# that is not an absolute path, is ignored.
#
# People are found three ways, as one source alone misses some: everyone the system lists
# (getent), everyone logged in now (loginctl), and the owner of each home folder. Domain
# users (SSSD, winbind) are not listed by default, so they are found the other two ways.
# A systemd-homed person who is logged out has a locked home: nothing of theirs can be
# read or put back, and root is told so.
#
# It never stops the removal: a problem is reported and the backup is kept.
PATH=/usr/sbin:/usr/bin:/sbin:/bin
LC_ALL=C
export LC_ALL
app=/usr/bin/everglass
# everglass is taking the place of a fedora-glass package from before 2.0.0, whose removal
# step runs this: nobody's look comes off (packaging/everglass.spec, %pre).
# (A note older than half an hour is left from an update that was cut off.)
if [ -n "$(find /run/everglass/replacing -mmin -30 2>/dev/null)" ] && [ -e /usr/lib/everglass/main-package ]; then exit 0; fi
[ -x "$app" ] || exit 0
for tool in runuser setsid; do
    command -v "$tool" >/dev/null 2>&1 || { echo "Everglass: $tool is missing, so everyone's look was left as it is. Before removing Everglass, each person can run: everglass revert"; exit 0; }
done

# Run "$@" as the person $name, apart from root's terminal and with a time limit. Used for
# every look at something under their home, so it works where root cannot see (an NFS home
# with root_squash) and a stuck home costs ten seconds, not the package transaction.
as_person() {
    setsid -w timeout 10 runuser -u "$name" -- "$@" </dev/null 2>/dev/null
}

# The value of NAME in the environment.d text $1 ($2: their home), or nothing. The last
# good assignment wins, as in systemd.
env_value() {
    printf '%s\n' "$1" | {
        found=
        while IFS= read -r line; do
            case $line in "$3="*) ;; *) continue ;; esac
            rest=${line#"$3="}
            # systemd takes a value in one pair of quotes ("$HOME/x" or '$HOME/x') the same
            # as without them. One with a backslash or another quote inside is ignored.
            case $rest in
                \"*\")
                    rest=${rest#\"}; rest=${rest%\"}
                    case $rest in *\"*|*\\*) continue ;; esac ;;
                \'*\')
                    rest=${rest#\'}; rest=${rest%\'}
                    case $rest in *\'*|*\\*) continue ;; esac ;;
            esac
            out=
            while :; do
                case $rest in
                    *'$'*) ;;
                    *) out=$out$rest; break ;;
                esac
                out=$out${rest%%\$*}
                after=${rest#*\$}
                case $after in
                    '{HOME}'*) out=$out$2; rest=${after#'{HOME}'} ;;
                    HOME*)
                        rest=${after#HOME}
                        case $rest in [A-Za-z0-9_]*) out='$'; break ;; esac
                        out=$out$2 ;;
                    *) out='$'; break ;;
                esac
            done
            case $out in
                *'$'*|*'`'*|*[[:cntrl:]]*) continue ;;
                /*) found=$out ;;
            esac
        done
        printf '%s' "$found"
    }
}

uid_min=$(awk '$1 == "UID_MIN" { print $2 }' /etc/login.defs 2>/dev/null)
case "$uid_min" in ''|*[!0-9]*) uid_min=1000 ;; esac
homes="/home /var/home"         # where home folders are looked for (see people)

# Whether the number $1 is a person's: not a system user, not nobody (65534), not one of
# systemd's dynamic users (61184 to 65519) or the numbers around them, nor "no user"
# (4294967294, 4294967295). systemd-homed gives its people 60001 to 60513; domain users
# (SSSD, winbind) are given numbers far above 65535.
is_person() {
    case "$1" in ''|*[!0-9]*) return 1 ;; esac
    [ "$1" -ge "$uid_min" ] || return 1
    if [ "$1" -ge 60000 ] && [ "$1" -le 65535 ]; then
        [ "$1" -ge 60001 ] && [ "$1" -le 60513 ]
        return
    fi
    [ "$1" -lt 4294967294 ]
}

# The person with number $1 as "name:uid:home", or nothing (asked by number, so a domain
# user who is not listed is found too).
person() {
    is_person "$1" || return 0
    getent passwd "$1" 2>/dev/null | awk -F: -v u="$1" '$3 == u { print $1 ":" $3 ":" $6; exit }'
}

# Everyone to check, one "name:uid:home" line each, each person once.
people() {
    {
        getent passwd | while IFS=: read -r name _pw uid _gid _gecos home _shell; do
            is_person "$uid" && printf '%s:%s:%s\n' "$name" "$uid" "$home"
        done
        # Logged in now (a domain user the list above leaves out).
        if command -v loginctl >/dev/null 2>&1; then
            timeout 10 loginctl list-users --no-legend --no-pager 2>/dev/null | while read -r uid _rest; do
                person "$uid"
            done
        fi
        # The owner of each home folder (a domain user who is logged out): only the folder
        # itself is looked at, never into it. A folder of root's (/home/DOMAIN) is looked
        # into once, for domain users kept a level deeper. Links are never followed, and
        # the whole look has a time limit: a dead network home must not hold up removal.
        for top in $homes; do
            if [ ! -d "$top" ] || [ -L "$top" ]; then continue; fi
            timeout -k 2 10 find -P "$top" -mindepth 1 -maxdepth 2 -type d -printf '%U\n' ! -uid 0 -prune 2>/dev/null
        done | sort -un | while read -r uid; do
            person "$uid"
        done
    } | awk -F: '$3 ~ /^\// && $3 != "/" && !seen[$2]++'
}

people | while IFS=: read -r name uid home; do
    # Every run below goes by name (runuser), and a name can lead to another account than
    # the number it was found by (a domain user named like a local system account, local
    # files being asked first): only when the name leads back to this number.
    if [ "$(getent passwd "$name" 2>/dev/null | awk -F: -v n="$name" '$1 == n { print $3; exit }')" != "$uid" ]; then
        echo "Everglass: the name $name does not lead to one person only, so their look was left as it is"
        continue
    fi
    # A systemd-homed home is locked while its person is logged out: nothing in it can be
    # read, so their look can't be put back now.
    if [ "$uid" -ge 60001 ] && [ "$uid" -le 60513 ] && ! as_person test -d "$home"; then
        echo "Everglass: $name is logged out and their home is locked, so their look stays. Their backup is kept: installing Everglass again and choosing Restore original puts it back."
        continue
    fi
    # The *.conf is spread by their shell, not root's; no such files just gives nothing.
    # Only the first 64 KiB, cut here as root: a file of theirs that never ends (a link to
    # /dev/urandom, a pipe) must not fill root's memory.
    conf=$(as_person sh -c 'cat -- "$1"/.config/environment.d/*.conf' sh "$home" | head -c 65536)
    xs=$(env_value "$conf" "$home" XDG_STATE_HOME)
    xc=$(env_value "$conf" "$home" XDG_CONFIG_HOME)
    xk=$(env_value "$conf" "$home" XDG_CACHE_HOME)
    xd=$(env_value "$conf" "$home" XDG_DATA_HOME)
    if as_person test -f "${xs:-$home/.local/state}/liquid-glass/backup/manifest.json"; then
        :
    elif as_person test -f "$home/.local/state/liquid-glass/backup/manifest.json"; then
        xs='' xc='' xk='' xd=''     # the app would look in the default place
    else
        continue
    fi
    echo "Everglass: checking the look for $name"
    run=/run/user/$uid
    if [ -S "$run/bus" ]; then
        # Logged in: change the settings in the running session, so the desktop updates now.
        setsid -w timeout 120 runuser -u "$name" -- env -i HOME="$home" USER="$name" LOGNAME="$name" \
            ${xs:+"XDG_STATE_HOME=$xs"} ${xc:+"XDG_CONFIG_HOME=$xc"} ${xk:+"XDG_CACHE_HOME=$xk"} ${xd:+"XDG_DATA_HOME=$xd"} \
            PATH=/usr/bin:/bin XDG_RUNTIME_DIR="$run" DBUS_SESSION_BUS_ADDRESS="unix:path=$run/bus" \
            "$app" on-remove </dev/null
    elif command -v dbus-run-session >/dev/null 2>&1; then
        setsid -w timeout 120 runuser -u "$name" -- env -i HOME="$home" USER="$name" LOGNAME="$name" \
            ${xs:+"XDG_STATE_HOME=$xs"} ${xc:+"XDG_CONFIG_HOME=$xc"} ${xk:+"XDG_CACHE_HOME=$xk"} ${xd:+"XDG_DATA_HOME=$xd"} \
            PATH=/usr/bin:/bin dbus-run-session -- "$app" on-remove </dev/null 2>/dev/null   # the private bus is chatty
    else
        echo "Everglass: $name is not logged in and dbus-run-session is missing, so their look stays. Their backup is kept: installing Everglass again and choosing Restore original puts it back."
        continue
    fi || echo "Everglass: some of $name's look could not be put back; their backup is kept"
done
exit 0
