// SPDX-License-Identifier: GPL-3.0-or-later
/**
 * Clean macOS Control Center Footer Controller.
 *
 * Displays a single frosted glass "Edit Controls…" pill at the bottom of
 * GNOME Quick Settings. Clicking it closes the popup cleanly and opens Ubac
 * directly to Appearance -> Edit Controls, keeping editing spacious and
 * completely conflict-free across all screen sizes.
 */

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {createHudIcon} from './controlsCatalog.js';

export class EditController {
    constructor(extension, coordinator) {
        this._extension = extension;
        this._coord = coordinator;
        this._editMode = false;

        const {menu} = Main.panel.statusArea.quickSettings;
        this._menu = menu;

        this._footerBar = new St.BoxLayout({
            style_class: 'ubac-cc-footer',
            x_expand: true,
            x_align: Clutter.ActorAlign.FILL,
        });

        this._menu.box.add_child(this._footerBar);
        this._buildFooter();
    }

    get isEditing() {
        return false;
    }

    cancelEditMode() {
        // Editing happens inside Ubac -> Appearance; nothing to cancel in-popup.
    }

    syncThemeClasses(isDark) {
        const clsAdd = isDark ? 'ubac-cc-dark' : 'ubac-cc-light';
        const clsRem = isDark ? 'ubac-cc-light' : 'ubac-cc-dark';
        if (this._footerBar) {
            this._footerBar.add_style_class_name(clsAdd);
            this._footerBar.remove_style_class_name(clsRem);
        }
    }

    _buildFooter() {
        this._footerBar.destroy_all_children();

        const leftSpacer = new Clutter.Actor({x_expand: true});
        const rightSpacer = new Clutter.Actor({x_expand: true});
        const row = new St.BoxLayout({
            x_align: Clutter.ActorAlign.CENTER,
            y_align: Clutter.ActorAlign.CENTER,
        });
        row.style = 'spacing: 6px;';
        row.add_child(createHudIcon(this._extension.dir, 'ubac-cc-edit-symbolic', 14));
        row.add_child(new St.Label({
            text: _('Edit Controls…'),
            y_align: Clutter.ActorAlign.CENTER,
        }));

        const editBtn = new St.Button({
            style_class: 'ubac-cc-footer-pill button',
            can_focus: true,
            accessible_name: _('Edit Controls in Ubac Appearance'),
            child: row,
        });
        editBtn.connect('clicked', () => this._openUbacEditor());

        this._footerBar.add_child(leftSpacer);
        this._footerBar.add_child(editBtn);
        this._footerBar.add_child(rightSpacer);
    }

    _openUbacEditor() {
        Main.panel.closeQuickSettings();
        const ctx = global.create_app_launch_context(0, -1);
        const candidates = [
            GLib.find_program_in_path('ubac')
                ? `${GLib.find_program_in_path('ubac')} --edit-controls`
                : null,
            'ubac --edit-controls',
            '/usr/share/ubac/main.py --edit-controls',
        ].filter(Boolean);

        for (const cmd of candidates) {
            try {
                const appInfo = Gio.AppInfo.create_from_commandline(
                    cmd,
                    'Ubac Control Center Editor',
                    Gio.AppInfoCreateFlags.NONE
                );
                if (appInfo.launch([], ctx))
                    return;
            } catch (_e) {
            }
        }
        try {
            this._extension.openPreferences();
        } catch (_e) {
        }
    }

    destroy() {
        if (this._footerBar) {
            try {
                this._menu?.box?.remove_child(this._footerBar);
            } catch (_e) {
            }
            this._footerBar.destroy();
            this._footerBar = null;
        }
        this._menu = null;
        this._coord = null;
        this._extension = null;
    }
}
