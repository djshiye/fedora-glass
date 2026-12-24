// The real settings live in the Everglass app; this page just opens it.

import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';

import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';
import {_} from './strings.js';

function launcher() {
    // everglass, or one of its names from before the renames.
    for (const name of ['everglass', 'fedora-glass', 'liquid-glass']) {
        const local = GLib.build_filenamev([GLib.get_home_dir(), '.local', 'bin', name]);
        if (GLib.file_test(local, GLib.FileTest.IS_EXECUTABLE))
            return local;
    }
    return GLib.find_program_in_path('everglass') ?? GLib.find_program_in_path('fedora-glass') ?? GLib.find_program_in_path('liquid-glass');
}

export default class FedoraGlassPrefs extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const page = new Adw.PreferencesPage();
        const group = new Adw.PreferencesGroup({
            title: 'Everglass',
            description: _('Everything is set in the Everglass app, with a live preview.'),
        });
        const row = new Adw.ActionRow({title: _('Open Everglass')});
        const button = new Gtk.Button({label: _('Open'), valign: Gtk.Align.CENTER, css_classes: ['suggested-action']});
        const path = launcher();
        button.sensitive = path !== null;
        if (path === null)
            row.subtitle = _('The Everglass app is not installed.');
        button.connect('clicked', () => {
            Gio.Subprocess.new([path, 'gui'], Gio.SubprocessFlags.NONE);
            window.close();
        });
        row.add_suffix(button);
        row.activatable_widget = button;
        group.add(row);
        page.add(group);
        window.add(page);
    }
}
