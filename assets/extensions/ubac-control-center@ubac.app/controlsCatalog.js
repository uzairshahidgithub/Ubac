// SPDX-License-Identifier: GPL-3.0-or-later
/**
 * Native GNOME Quick Settings discovery + Ubac macOS-style Control Center widgets
 * (Now Playing MPRIS2, Keep Awake Caffeine, Accent Swatches, Live Hardware Stats,
 * Quick Capture Tools, and user Custom Tabs).
 */

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {QuickToggle} from 'resource:///org/gnome/shell/ui/quickSettings.js';

export const ACCENT_SWATCHES = [
    {id: 'blue', label: 'Blue', hex: '#3584e4'},
    {id: 'purple', label: 'Purple', hex: '#9141ac'},
    {id: 'pink', label: 'Pink', hex: '#d56199'},
    {id: 'red', label: 'Red', hex: '#e01b24'},
    {id: 'orange', label: 'Orange', hex: '#e66100'},
    {id: 'yellow', label: 'Yellow', hex: '#c88800'},
    {id: 'green', label: 'Green', hex: '#3a944a'},
    {id: 'teal', label: 'Teal', hex: '#2190a4'},
];

export const UBAC_MODULE_CATALOG = [
    {
        id: 'ubac-media',
        title: 'Now Playing',
        subtitle: 'Media & track controls',
        iconName: 'audio-x-generic-symbolic',
        defaultWide: true,
    },
    {
        id: 'ubac-caffeine',
        title: 'Keep Awake',
        subtitle: 'Prevent screen sleep',
        iconName: 'ubac-cc-coffee-symbolic',
        defaultWide: false,
    },
    {
        id: 'ubac-accent-bar',
        title: 'Accent Tint',
        subtitle: 'Instant accent palette',
        iconName: 'color-select-symbolic',
        defaultWide: true,
    },
    {
        id: 'ubac-stats',
        title: 'System Telemetry',
        subtitle: 'Live CPU & memory',
        iconName: 'utilities-system-monitor-symbolic',
        defaultWide: true,
    },
    {
        id: 'ubac-capture',
        title: 'Quick Tools',
        subtitle: 'Screenshot, Displays, Ubac',
        iconName: 'preferences-desktop-display-symbolic',
        defaultWide: true,
    },
];

export const PRESET_CUSTOM_TABS = [
    {
        id: 'screenshot',
        title: 'Screenshot',
        subtitle: 'Shortcut · Capture screen',
        icon: 'camera-photo-symbolic',
        command: 'action:screenshot',
        kind: 'shortcut',
        wide: false,
    },
    {
        id: 'lock',
        title: 'Lock Screen',
        subtitle: 'Shortcut · Lock session',
        icon: 'changes-prevent-symbolic',
        command: 'action:lock-screen',
        kind: 'shortcut',
        wide: false,
    },
    {
        id: 'terminal',
        title: 'Terminal',
        subtitle: 'App Action · Open Ptyxis',
        icon: 'utilities-terminal-symbolic',
        command: 'org.gnome.Ptyxis.desktop',
        kind: 'app',
        wide: false,
    },
    {
        id: 'files',
        title: 'Files',
        subtitle: 'App Action · Open Home',
        icon: 'system-file-manager-symbolic',
        command: 'org.gnome.Nautilus.desktop',
        kind: 'app',
        wide: false,
    },
    {
        id: 'activity',
        title: 'Activity',
        subtitle: 'App Action · System Monitor',
        icon: 'utilities-system-monitor-symbolic',
        command: 'org.gnome.SystemMonitor.desktop',
        kind: 'app',
        wide: false,
    },
    {
        id: 'displays',
        title: 'Displays',
        subtitle: 'Action · Display Settings',
        icon: 'preferences-desktop-display-symbolic',
        command: 'gnome-display-panel.desktop',
        kind: 'action',
        wide: false,
    },
];

export const CUSTOM_ICON_CHOICES = [
    'utilities-terminal-symbolic',
    'system-file-manager-symbolic',
    'preferences-system-symbolic',
    'preferences-desktop-theme-symbolic',
    'utilities-system-monitor-symbolic',
    'camera-photo-symbolic',
    'starred-symbolic',
    'applications-system-symbolic',
];

export const NATIVE_ITEM_LABELS = {
    'system': 'System Bar',
    'volume-output': 'Sound Output',
    'volume-input': 'Microphone',
    'brightness': 'Display Brightness',
    'network': 'Network',
    'network-wired': 'Wired Network',
    'network-wifi': 'Wi-Fi',
    'network-modem': 'Mobile Network',
    'network-bt': 'Bluetooth Tethering',
    'network-vpn': 'VPN',
    'bluetooth': 'Bluetooth',
    'power-profiles': 'Power Mode',
    'night-light': 'Night Light',
    'dark-mode': 'Dark Style',
    'do-not-disturb': 'Focus / Do Not Disturb',
    'backlight': 'Keyboard Backlight',
    'rfkill': 'Airplane Mode',
    'auto-rotate': 'Auto-Rotate',
    'camera': 'Camera',
    'location': 'Location',
    'remote-access': 'Remote Desktop',
    'thunderbolt': 'Thunderbolt',
    'unsafe-mode': 'Unsafe Mode',
    'background-apps': 'Background Apps',
};

export const FULL_WIDTH_DEFAULT_IDS = new Set([
    'system',
    'volume-output',
    'volume-input',
    'brightness',
    'background-apps',
    'ubac-media',
    'ubac-accent-bar',
    'ubac-stats',
    'ubac-capture',
]);

export function loadLocalIcon(extensionDir, iconName) {
    if (!extensionDir)
        return null;
    try {
        const file = extensionDir.get_child('icons').get_child(`${iconName}.svg`);
        if (file.query_exists(null))
            return Gio.FileIcon.new(file);
    } catch (_e) {
    }
    return null;
}

export function createHudIcon(extensionDir, iconName, size = 14) {
    const gicon = loadLocalIcon(extensionDir, iconName);
    if (gicon)
        return new St.Icon({gicon, icon_size: size});
    return new St.Icon({icon_name: iconName, icon_size: size});
}

export function parseCustomTabs(jsonStr) {
    try {
        const arr = JSON.parse(jsonStr || '[]');
        if (!Array.isArray(arr))
            return [];
        return arr
            .filter(t => t && typeof t === 'object' && t.id && t.title)
            .map(t => ({
                id: String(t.id).replace(/[^a-zA-Z0-9_-]/g, ''),
                title: String(t.title).slice(0, 32),
                subtitle: String(t.subtitle || 'App / Shortcut').slice(0, 40),
                icon: String(t.icon || 'applications-system-symbolic'),
                command: String(t.command || ''),
                kind: String(t.kind || 'app'),
                wide: Boolean(t.wide),
            }))
            .filter(t => t.id.length > 0 && t.title.length > 0);
    } catch (_e) {
        return [];
    }
}

export function launchCommandOrDesktop(command, title = 'Ubac Control') {
    const cmd = String(command || '').trim();
    if (!cmd)
        return;

    if (cmd === 'action:screenshot') {
        Main.panel.closeQuickSettings();
        GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            Main.screenshotUI?.open?.().catch(() => {});
            return GLib.SOURCE_REMOVE;
        });
        return;
    }

    if (cmd === 'action:lock-screen') {
        Main.panel.closeQuickSettings();
        GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            Main.screenShield?.lock?.(true);
            return GLib.SOURCE_REMOVE;
        });
        return;
    }

    if (cmd === 'action:overview') {
        Main.panel.closeQuickSettings();
        GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            Main.overview?.toggle?.();
            return GLib.SOURCE_REMOVE;
        });
        return;
    }

    if (cmd === 'action:apps-grid') {
        Main.panel.closeQuickSettings();
        GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            Main.overview?.showApps?.();
            return GLib.SOURCE_REMOVE;
        });
        return;
    }

    const appSystem = Shell.AppSystem.get_default();
    if (cmd.endsWith('.desktop')) {
        const app = appSystem.lookup_app(cmd);
        if (app) {
            Main.overview.hide();
            Main.panel.closeQuickSettings();
            app.activate();
            return;
        }
    }

    const desktopApp = appSystem.lookup_app(`${cmd}.desktop`);
    if (desktopApp) {
        Main.overview.hide();
        Main.panel.closeQuickSettings();
        desktopApp.activate();
        return;
    }

    try {
        const appInfo = Gio.AppInfo.create_from_commandline(
            cmd,
            title,
            Gio.AppInfoCreateFlags.NONE
        );
        const ctx = global.create_app_launch_context(0, -1);
        appInfo.launch([], ctx);
        Main.overview.hide();
        Main.panel.closeQuickSettings();
    } catch (e) {
        console.warn(`[Ubac Control Center] Failed to launch "${cmd}": ${e.message}`);
    }
}

export function sanitizeExternalId(actor, fallbackIdx) {
    if (actor._ubacItemId)
        return actor._ubacItemId;
    const raw = (actor.title || actor.accessible_name || actor.constructor?.name || `ext-${fallbackIdx}`)
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '');
    return `ext-${raw || fallbackIdx}`;
}

export function discoverNativeItems(quickSettings, placeholder = null) {
    const entries = [];
    const mapped = new Map();

    const registerGroup = (id, indicator) => {
        const items = indicator?.quickSettingsItems;
        if (!Array.isArray(items) || items.length === 0)
            return;
        items.forEach((actor, idx) => {
            const itemId = idx === 0 ? id : `${id}-${idx}`;
            mapped.set(actor, {
                id: itemId,
                actor,
                label: NATIVE_ITEM_LABELS[id] || actor.title || itemId,
                isNative: true,
                pinned: itemId === 'system',
                isSlider: actor.constructor?.name?.includes('Slider') || itemId === 'volume-output' || itemId === 'volume-input' || itemId === 'brightness',
            });
        });
    };

    registerGroup('system', quickSettings._system);
    registerGroup('volume-output', quickSettings._volumeOutput);
    registerGroup('volume-input', quickSettings._volumeInput);
    registerGroup('brightness', quickSettings._brightness);
    if (quickSettings._network) {
        const netMap = [
            ['network-wired', quickSettings._network._wiredToggle],
            ['network-wifi', quickSettings._network._wirelessToggle],
            ['network-modem', quickSettings._network._modemToggle],
            ['network-bt', quickSettings._network._btToggle],
            ['network-vpn', quickSettings._network._vpnToggle],
        ];
        const registeredNetActors = new Set();
        for (const [netId, actor] of netMap) {
            if (!actor)
                continue;
            registeredNetActors.add(actor);
            mapped.set(actor, {
                id: netId,
                actor,
                label: NATIVE_ITEM_LABELS[netId] || actor.title || netId,
                isNative: true,
                pinned: false,
                isSlider: false,
            });
        }
        for (const [idx, actor] of (quickSettings._network.quickSettingsItems || []).entries()) {
            if (registeredNetActors.has(actor))
                continue;
            const fallbackId = `network-${idx}`;
            mapped.set(actor, {
                id: fallbackId,
                actor,
                label: actor.title || 'Network',
                isNative: true,
                pinned: false,
                isSlider: false,
            });
        }
    }
    registerGroup('bluetooth', quickSettings._bluetooth);
    registerGroup('power-profiles', quickSettings._powerProfiles);
    registerGroup('night-light', quickSettings._nightLight);
    registerGroup('dark-mode', quickSettings._darkMode);
    registerGroup('do-not-disturb', quickSettings._doNotDisturb);
    registerGroup('backlight', quickSettings._backlight);
    registerGroup('rfkill', quickSettings._rfkill);
    registerGroup('auto-rotate', quickSettings._autoRotate);
    registerGroup('camera', quickSettings._camera);
    registerGroup('location', quickSettings._location);
    registerGroup('remote-access', quickSettings._remoteAccess);
    registerGroup('thunderbolt', quickSettings._thunderbolt);
    registerGroup('unsafe-mode', quickSettings._unsafeMode);
    registerGroup('background-apps', quickSettings._backgroundApps);

    const grid = quickSettings.menu?._grid;
    if (!grid)
        return entries;

    const children = grid.get_children();
    let extIdx = 0;
    for (let i = 0; i < children.length; i++) {
        const actor = children[i];
        if (!actor || actor === placeholder || actor._ubacManaged)
            continue;
        if (!(actor instanceof St.Widget))
            continue;
        const known = mapped.get(actor);
        if (known) {
            actor._ubacItemId = known.id;
            entries.push(known);
        } else {
            extIdx++;
            const extId = sanitizeExternalId(actor, extIdx);
            actor._ubacItemId = extId;
            entries.push({
                id: extId,
                actor,
                label: actor.title || actor.accessible_name || `Extension Tile ${extIdx}`,
                isNative: true,
                pinned: false,
                isSlider: Boolean(actor.slider),
            });
        }
    }
    return entries;
}

/**
 * Live Now Playing MPRIS2 card matching macOS Control Center.
 */
export const UbacMediaWidget = GObject.registerClass(
class UbacMediaWidget extends St.BoxLayout {
    _init() {
        super._init({
            style_class: 'ubac-cc-card ubac-cc-media-card',
            x_expand: true,
            reactive: true,
        });
        this._ubacManaged = true;
        this._ubacItemId = 'ubac-media';
        this._playerName = null;
        this._dbusWatchId = 0;
        this._propsSignalId = 0;
        this._playbackStatus = 'Stopped';

        this._artBin = new St.Bin({
            style_class: 'ubac-cc-media-art',
            y_align: Clutter.ActorAlign.CENTER,
            child: new St.Icon({
                icon_name: 'audio-x-generic-symbolic',
                icon_size: 20,
            }),
        });
        this.add_child(this._artBin);

        const textCol = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            x_expand: true,
            y_align: Clutter.ActorAlign.CENTER,
        });
        textCol.style = 'margin-left: 10px; margin-right: 8px;';

        this._titleLabel = new St.Label({
            style_class: 'ubac-cc-card-title',
            text: _('Not Playing'),
        });
        this._titleLabel.clutter_text.ellipsize = Pango.EllipsizeMode.END;

        this._subLabel = new St.Label({
            style_class: 'ubac-cc-card-subtitle',
            text: _('Ready for media playback'),
        });
        this._subLabel.clutter_text.ellipsize = Pango.EllipsizeMode.END;

        textCol.add_child(this._titleLabel);
        textCol.add_child(this._subLabel);
        this.add_child(textCol);

        const controls = new St.BoxLayout({
            y_align: Clutter.ActorAlign.CENTER,
        });
        controls.style = 'spacing: 5px;';

        this._prevBtn = this._makeMediaBtn('media-skip-backward-symbolic', _('Previous'), () => this._sendMpris('Previous'));
        this._playBtn = this._makeMediaBtn('media-playback-start-symbolic', _('Play or Pause'), () => this._sendMpris('PlayPause'));
        this._nextBtn = this._makeMediaBtn('media-skip-forward-symbolic', _('Next'), () => this._sendMpris('Next'));

        controls.add_child(this._prevBtn);
        controls.add_child(this._playBtn);
        controls.add_child(this._nextBtn);
        this.add_child(controls);

        this._dbusWatchId = Gio.DBus.session.signal_subscribe(
            'org.freedesktop.DBus',
            'org.freedesktop.DBus',
            'NameOwnerChanged',
            '/org/freedesktop/DBus',
            null,
            Gio.DBusSignalFlags.NONE,
            (_conn, _sender, _path, _iface, _signal, params) => {
                const [name] = params.deep_unpack();
                if (name?.startsWith('org.mpris.MediaPlayer2.'))
                    this._refreshPlayers();
            }
        );

        this._propsSignalId = Gio.DBus.session.signal_subscribe(
            null,
            'org.freedesktop.DBus.Properties',
            'PropertiesChanged',
            '/org/mpris/MediaPlayer2',
            'org.mpris.MediaPlayer2.Player',
            Gio.DBusSignalFlags.NONE,
            (_conn, sender) => {
                if (!this._playerName || sender)
                    this._refreshPlayers();
            }
        );

        this._refreshPlayers();
        this.connect('destroy', () => this._cleanup());
    }

    _makeMediaBtn(iconName, a11yName, handler) {
        const btn = new St.Button({
            style_class: 'ubac-cc-media-btn button',
            can_focus: true,
            accessible_name: a11yName,
            child: new St.Icon({icon_name: iconName, icon_size: 13}),
        });
        btn.connect('clicked', handler);
        return btn;
    }

    _sendMpris(method) {
        if (!this._playerName)
            return;
        Gio.DBus.session.call(
            this._playerName,
            '/org/mpris/MediaPlayer2',
            'org.mpris.MediaPlayer2.Player',
            method,
            null,
            null,
            Gio.DBusCallFlags.NONE,
            1500,
            null,
            () => {}
        );
    }

    _refreshPlayers() {
        Gio.DBus.session.call(
            'org.freedesktop.DBus',
            '/org/freedesktop/DBus',
            'org.freedesktop.DBus',
            'ListNames',
            null,
            GLib.VariantType.new('(as)'),
            Gio.DBusCallFlags.NONE,
            1500,
            null,
            (conn, res) => {
                if (!this.get_parent() && !this.mapped) {
                    // Still allow initial population while detached/constructing
                }
                let names = [];
                try {
                    const out = conn.call_finish(res).deep_unpack();
                    names = (out[0] || []).filter(n => n.startsWith('org.mpris.MediaPlayer2.'));
                } catch (_e) {
                    return;
                }
                if (names.length === 0) {
                    this._playerName = null;
                    this._applyIdleState();
                    return;
                }
                this._playerName = names[0];
                this._queryPlayerState(names[0]);
            }
        );
    }

    _queryPlayerState(busName) {
        Gio.DBus.session.call(
            busName,
            '/org/mpris/MediaPlayer2',
            'org.freedesktop.DBus.Properties',
            'GetAll',
            new GLib.Variant('(s)', ['org.mpris.MediaPlayer2.Player']),
            GLib.VariantType.new('(a{sv})'),
            Gio.DBusCallFlags.NONE,
            1500,
            null,
            (conn, res) => {
                if (this._destroyed)
                    return;
                try {
                    const [props] = conn.call_finish(res).deep_unpack();
                    const status = String(props['PlaybackStatus'] || 'Stopped');
                    const meta = props['Metadata'] || {};
                    const title = String(meta['xesam:title'] || busName.split('.').pop() || 'Media');
                    const rawArtist = meta['xesam:artist'];
                    const artist = Array.isArray(rawArtist) ? rawArtist.join(', ') : String(rawArtist || status);
                    this._titleLabel.text = title;
                    this._subLabel.text = artist || status;
                    const playIcon = this._playBtn.child;
                    playIcon.icon_name = status === 'Playing'
                        ? 'media-playback-pause-symbolic'
                        : 'media-playback-start-symbolic';
                } catch (_e) {
                    this._applyIdleState();
                }
            }
        );
    }

    _applyIdleState() {
        this._titleLabel.text = _('Not Playing');
        this._subLabel.text = _('Ready for media playback');
        if (this._playBtn?.child)
            this._playBtn.child.icon_name = 'media-playback-start-symbolic';
    }

    _cleanup() {
        this._destroyed = true;
        if (this._dbusWatchId) {
            Gio.DBus.session.signal_unsubscribe(this._dbusWatchId);
            this._dbusWatchId = 0;
        }
        if (this._propsSignalId) {
            Gio.DBus.session.signal_unsubscribe(this._propsSignalId);
            this._propsSignalId = 0;
        }
    }
});

/**
 * Keep Awake (Caffeine) tile inhibiting screen blank/suspend via SessionManager.
 */
export const UbacCaffeineToggle = GObject.registerClass(
class UbacCaffeineToggle extends QuickToggle {
    _init(extensionDir) {
        super._init({
            title: _('Keep Awake'),
            subtitle: _('Off'),
            toggleMode: true,
        });
        this._ubacManaged = true;
        this._ubacItemId = 'ubac-caffeine';
        this.add_style_class_name('ubac-cc-caffeine-tile');
        this._inhibitCookie = 0;

        const gicon = loadLocalIcon(extensionDir, 'ubac-cc-coffee-symbolic');
        if (gicon)
            this.gicon = gicon;
        else
            this.iconName = 'preferences-desktop-screensaver-symbolic';

        this.connect('clicked', () => {
            if (this.checked)
                this._enableInhibit();
            else
                this._disableInhibit();
        });
        this.connect('destroy', () => this._disableInhibit());
    }

    _enableInhibit() {
        this.subtitle = _('On');
        if (this._inhibitCookie)
            return;
        Gio.DBus.session.call(
            'org.gnome.SessionManager',
            '/org/gnome/SessionManager',
            'org.gnome.SessionManager',
            'Inhibit',
            new GLib.Variant('(susu)', ['Ubac Control Center', 0, 'Keep screen awake', 12]),
            GLib.VariantType.new('(u)'),
            Gio.DBusCallFlags.NONE,
            1500,
            null,
            (conn, res) => {
                try {
                    const [cookie] = conn.call_finish(res).deep_unpack();
                    if (this.checked)
                        this._inhibitCookie = cookie;
                    else
                        this._uninhibitCookie(cookie);
                } catch (_e) {
                }
            }
        );
    }

    _uninhibitCookie(cookie) {
        if (!cookie)
            return;
        Gio.DBus.session.call(
            'org.gnome.SessionManager',
            '/org/gnome/SessionManager',
            'org.gnome.SessionManager',
            'Uninhibit',
            new GLib.Variant('(u)', [cookie]),
            null,
            Gio.DBusCallFlags.NONE,
            1500,
            null,
            () => {}
        );
    }

    _disableInhibit() {
        this.subtitle = _('Off');
        const c = this._inhibitCookie;
        this._inhibitCookie = 0;
        if (c)
            this._uninhibitCookie(c);
    }
});

/**
 * Interactive macOS Accent Tint Swatch Row.
 */
export const UbacAccentBarWidget = GObject.registerClass(
class UbacAccentBarWidget extends St.BoxLayout {
    _init() {
        super._init({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: 'ubac-cc-card ubac-cc-accent-card',
            x_expand: true,
        });
        this._ubacManaged = true;
        this._ubacItemId = 'ubac-accent-bar';
        this._ifaceSettings = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._swatches = new Map();

        const hdr = new St.BoxLayout({x_expand: true});
        hdr.add_child(new St.Label({
            style_class: 'ubac-cc-card-title',
            text: _('Accent Color'),
            x_expand: true,
        }));
        this._activeName = new St.Label({
            style_class: 'ubac-cc-card-subtitle',
            y_align: Clutter.ActorAlign.CENTER,
        });
        hdr.add_child(this._activeName);
        this.add_child(hdr);

        const row = new St.BoxLayout({
            style_class: 'ubac-cc-accent-row',
            x_expand: true,
            x_align: Clutter.ActorAlign.CENTER,
        });
        row.style = 'margin-top: 6px;';
        for (const sw of ACCENT_SWATCHES) {
            const btn = new St.Button({
                style_class: 'ubac-cc-swatch',
                can_focus: true,
                accessible_name: `${sw.label} Accent`,
                style: `background-color: ${sw.hex};`,
            });
            btn.connect('clicked', () => {
                if (this._ifaceSettings.settings_schema?.has_key?.('accent-color'))
                    this._ifaceSettings.set_string('accent-color', sw.id);
                if (St.Settings.get().enable_animations) {
                    btn.set_pivot_point(0.5, 0.5);
                    btn.scale_x = 0.84;
                    btn.scale_y = 0.84;
                    btn.ease({
                        scale_x: 1.0,
                        scale_y: 1.0,
                        duration: 240,
                        mode: Clutter.AnimationMode.EASE_OUT_BACK,
                    });
                }
            });
            this._swatches.set(sw.id, btn);
            row.add_child(btn);
        }
        this.add_child(row);

        this._accentChangedId = 0;
        if (this._ifaceSettings.settings_schema?.has_key?.('accent-color')) {
            this._accentChangedId = this._ifaceSettings.connect(
                'changed::accent-color',
                () => this._syncAccent()
            );
        }
        this._syncAccent();
        this.connect('destroy', () => {
            if (this._accentChangedId) {
                this._ifaceSettings.disconnect(this._accentChangedId);
                this._accentChangedId = 0;
            }
            this._ifaceSettings = null;
        });
    }

    _syncAccent() {
        const hasKey = this._ifaceSettings.settings_schema?.has_key?.('accent-color');
        const active = hasKey ? this._ifaceSettings.get_string('accent-color') : 'blue';
        const match = ACCENT_SWATCHES.find(s => s.id === active);
        this._activeName.text = match ? match.label : active;
        for (const [id, btn] of this._swatches.entries()) {
            if (id === active)
                btn.add_style_class_name('active');
            else
                btn.remove_style_class_name('active');
        }
    }
});

/**
 * Lightweight Live CPU & Memory Telemetry strip (polls ONLY while menu is open).
 */
export const UbacStatsWidget = GObject.registerClass(
class UbacStatsWidget extends St.BoxLayout {
    _init(menu) {
        super._init({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: 'ubac-cc-card',
            x_expand: true,
        });
        this._ubacManaged = true;
        this._ubacItemId = 'ubac-stats';
        this._menu = menu;
        this._timerId = 0;
        this._prevIdle = 0;
        this._prevTotal = 0;

        this._cpuRow = this._makeBarRow(_('CPU'));
        this._memRow = this._makeBarRow(_('Memory'));
        this.add_child(this._cpuRow.root);
        this.add_child(this._memRow.root);

        this._openChangedId = menu.connect('open-state-changed', (_m, isOpen) => {
            if (isOpen)
                this._startPolling();
            else
                this._stopPolling();
        });
        if (menu.isOpen)
            this._startPolling();

        this.connect('destroy', () => {
            this._stopPolling();
            if (this._openChangedId && this._menu) {
                try {
                    this._menu.disconnect(this._openChangedId);
                } catch (_e) {
                }
            }
            this._openChangedId = 0;
            this._menu = null;
        });
    }

    _makeBarRow(labelText) {
        const root = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            x_expand: true,
        });
        const top = new St.BoxLayout({x_expand: true});
        top.add_child(new St.Label({
            style_class: 'ubac-cc-card-title',
            text: labelText,
            x_expand: true,
        }));
        const valLabel = new St.Label({
            style_class: 'ubac-cc-card-subtitle',
            text: '0%',
        });
        top.add_child(valLabel);
        root.add_child(top);

        const track = new St.Widget({
            style_class: 'ubac-cc-stat-track',
            layout_manager: new Clutter.BinLayout(),
            x_expand: true,
        });
        track.style = 'margin-top: 4px;';
        const fill = new St.Widget({
            style_class: 'ubac-cc-stat-fill',
            x_align: Clutter.ActorAlign.START,
            width: 12,
        });
        track.add_child(fill);
        root.add_child(track);
        return {root, valLabel, track, fill};
    }

    _startPolling() {
        this._sample();
        if (this._timerId)
            return;
        this._timerId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            this._sample();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _stopPolling() {
        if (this._timerId) {
            GLib.Source.remove(this._timerId);
            this._timerId = 0;
        }
    }

    _sample() {
        this._readAsync('/proc/stat', txt => {
            const line = txt.split('\n')[0] || '';
            const parts = line.trim().split(/\s+/).slice(1).map(Number);
            if (parts.length < 4 || parts.some(Number.isNaN))
                return;
            const idle = parts[3] + (parts[4] || 0);
            const total = parts.reduce((a, b) => a + b, 0);
            if (this._prevTotal > 0 && total > this._prevTotal) {
                const diffTotal = total - this._prevTotal;
                const diffIdle = idle - this._prevIdle;
                const pct = Math.max(1, Math.min(100, Math.round(((diffTotal - diffIdle) / diffTotal) * 100)));
                this._setBar(this._cpuRow, pct);
            }
            this._prevIdle = idle;
            this._prevTotal = total;
        });

        this._readAsync('/proc/meminfo', txt => {
            let totalKb = 0;
            let availKb = 0;
            for (const row of txt.split('\n')) {
                if (row.startsWith('MemTotal:'))
                    totalKb = parseInt(row.split(/\s+/)[1], 10) || 0;
                else if (row.startsWith('MemAvailable:'))
                    availKb = parseInt(row.split(/\s+/)[1], 10) || 0;
            }
            if (totalKb > 0) {
                const pct = Math.max(1, Math.min(100, Math.round(((totalKb - availKb) / totalKb) * 100)));
                this._setBar(this._memRow, pct);
            }
        });
    }

    _setBar(row, pct) {
        row.valLabel.text = `${pct}%`;
        const trackW = Math.max(120, row.track.width || 260);
        const targetW = Math.max(6, Math.round((pct / 100) * trackW));
        if (St.Settings.get().enable_animations) {
            row.fill.ease({
                width: targetW,
                duration: 280,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            });
        } else {
            row.fill.width = targetW;
        }
    }

    _readAsync(path, cb) {
        try {
            const file = Gio.File.new_for_path(path);
            file.load_contents_async(null, (f, res) => {
                if (this._destroyed)
                    return;
                try {
                    const [ok, bytes] = f.load_contents_finish(res);
                    if (ok)
                        cb(new TextDecoder('utf-8').decode(bytes));
                } catch (_e) {
                }
            });
        } catch (_e) {
        }
    }

    vfunc_destroy() {
        this._destroyed = true;
        this._stopPolling();
        super.vfunc_destroy();
    }
});

/**
 * Quick Tools utility strip (Screenshot, Display Settings, Ubac Dashboard).
 */
export const UbacCaptureBarWidget = GObject.registerClass(
class UbacCaptureBarWidget extends St.BoxLayout {
    _init() {
        super._init({
            style_class: 'ubac-cc-card ubac-cc-capture-bar',
            x_expand: true,
        });
        this._ubacManaged = true;
        this._ubacItemId = 'ubac-capture';

        this.add_child(this._makeToolBtn('camera-photo-symbolic', _('Screenshot'), () => {
            Main.panel.statusArea.quickSettings.menu.close();
            GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
                Main.screenshotUI.open().catch(() => {});
                return GLib.SOURCE_REMOVE;
            });
        }));
        this.add_child(this._makeToolBtn('preferences-desktop-display-symbolic', _('Display'), () => {
            launchCommandOrDesktop('gnome-display-panel.desktop', 'Display Settings');
        }));
        this.add_child(this._makeToolBtn('preferences-desktop-theme-symbolic', _('Ubac'), () => {
            launchCommandOrDesktop('ubac.desktop', 'Ubac Studio');
        }));
    }

    _makeToolBtn(iconName, label, onClick) {
        const box = new St.BoxLayout({
            x_align: Clutter.ActorAlign.CENTER,
            y_align: Clutter.ActorAlign.CENTER,
        });
        box.style = 'spacing: 5px;';
        box.add_child(new St.Icon({icon_name: iconName, icon_size: 14}));
        box.add_child(new St.Label({text: label, y_align: Clutter.ActorAlign.CENTER}));
        const btn = new St.Button({
            style_class: 'ubac-cc-tool-btn button',
            x_expand: true,
            can_focus: true,
            child: box,
        });
        btn.connect('clicked', onClick);
        return btn;
    }
});

/**
 * User-created Custom Control Center Action / Shortcut Tile.
 */
export const UbacCustomTabTile = GObject.registerClass(
class UbacCustomTabTile extends QuickToggle {
    _init(tabSpec) {
        super._init({
            title: tabSpec.title,
            subtitle: tabSpec.subtitle || _('Shortcut'),
            iconName: tabSpec.icon || 'applications-system-symbolic',
            toggleMode: false,
        });
        this._ubacManaged = true;
        this._ubacItemId = `custom:${tabSpec.id}`;
        this._tabSpec = tabSpec;
        this.add_style_class_name('ubac-cc-custom-control');

        this.connect('clicked', () => {
            if (St.Settings.get().enable_animations) {
                this.set_pivot_point(0.5, 0.5);
                this.scale_x = 0.96;
                this.scale_y = 0.96;
                this.ease({
                    scale_x: 1.0,
                    scale_y: 1.0,
                    duration: 180,
                    mode: Clutter.AnimationMode.EASE_OUT_BACK,
                });
            }
            launchCommandOrDesktop(this._tabSpec.command, this._tabSpec.title);
        });
    }
});
