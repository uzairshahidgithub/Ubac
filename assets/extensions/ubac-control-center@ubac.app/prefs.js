// SPDX-License-Identifier: GPL-3.0-or-later
import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import Gtk from 'gi://Gtk';

import {ExtensionPreferences, gettext as _} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

export default class UbacControlCenterPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const settings = this.getSettings();
        const page = new Adw.PreferencesPage({
            title: _('Control Center'),
            icon_name: 'view-grid-symbolic',
        });

        const behaviorGroup = new Adw.PreferencesGroup({
            title: _('macOS 26 Control Center'),
            description: _('Arrange controls, add shortcuts or app actions, and configure Control Center directly inside Ubac → Appearance → Edit Controls.'),
        });

        const switches = [
            ['focus-tint', _('Focus Mode Styling'), _('Style Do Not Disturb with a Focus accent card and unified SF moon icon.')],
            ['smooth-animations', _('Liquid Glass Animations'), _('Staggered popup entrance, spring button feedback, and animated telemetry.')],
            ['backdrop-dim', _('Backdrop Depth Scrim'), _('Softly dim the desktop behind Control Center while open.')],
            ['sync-ubac-icons-on-dark-mode', _('Sync Ubac Icons with Dark Style'), _('Switch between Ubac-Icons-Dark and Ubac-Icons-Light automatically when toggling Dark Style.')],
            ['use-symbolic-settings-icon', _('Uniform Symbolic Settings Icon'), _('Render the Settings action with the crisp SF symbolic gear matching Screenshot, Lock, and Power.')],
        ];

        for (const [key, title, subtitle] of switches) {
            const row = new Adw.SwitchRow({title, subtitle});
            settings.bind(key, row, 'active', Gio.SettingsBindFlags.DEFAULT);
            behaviorGroup.add(row);
        }

        const resetRow = new Adw.ActionRow({
            title: _('Reset Control Center Layout'),
            subtitle: _('Restore default tile ordering, widths, and built-in modules.'),
        });
        const resetBtn = new Gtk.Button({
            label: _('Reset'),
            valign: Gtk.Align.CENTER,
        });
        resetBtn.add_css_class('destructive-action');
        resetBtn.connect('clicked', () => {
            for (const k of ['layout-order', 'hidden-items', 'wide-items', 'enabled-ubac-modules', 'custom-tabs'])
                settings.reset(k);
        });
        resetRow.add_suffix(resetBtn);
        behaviorGroup.add(resetRow);

        page.add(behaviorGroup);
        window.add(page);
    }
}
