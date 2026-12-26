// SPDX-License-Identifier: GPL-3.0-or-later
/**
 * Ubac Control Center — modifies GNOME Shell's native Quick Settings
 * (`Main.panel.statusArea.quickSettings`) into a customizable macOS 26
 * Liquid Glass Control Center with interactive Edit Mode, tile reordering,
 * custom tabs, unified Focus/DND, and Light/Dark adaptation.
 */

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {
    FULL_WIDTH_DEFAULT_IDS,
    UBAC_MODULE_CATALOG,
    UbacAccentBarWidget,
    UbacCaffeineToggle,
    UbacCaptureBarWidget,
    UbacCustomTabTile,
    UbacMediaWidget,
    UbacStatsWidget,
    discoverNativeItems,
    loadLocalIcon,
    parseCustomTabs,
} from './controlsCatalog.js';
import {EditController} from './editController.js';
import {UbacNotificationLayer} from './notificationLayer.js';

class UbacControlCenterCoordinator {
    constructor(extension, settings) {
        this._extension = extension;
        this._settings = settings;
        this._qs = Main.panel.statusArea.quickSettings;
        this._menu = this._qs.menu;
        this._grid = this._menu._grid;

        this._ifaceSettings = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._notifSettings = new Gio.Settings({schema_id: 'org.gnome.desktop.notifications'});

        this._ubacActors = new Map();
        this._nativeMeta = new Map();
        this._hiddenByUbac = new Set();
        this._origSystemOrder = [];
        this._origSettingsIconState = null;
        this._origDndState = null;
        this._dndCheckedSigId = 0;
        this._signals = [];
        this._activeSyncingTheme = false;

        this._snapshotNativeState();
        this._scrim = this._createBackdropScrim();
        this._editCtrl = new EditController(this._extension, this);
        this._notifLayer = new UbacNotificationLayer(this._extension, this._settings);

        this._menu.box.add_style_class_name('ubac-cc-menu');

        this._bindSignals();
        this._fixSystemAndFocusIcons();
        this._applyFromSettings();
        this._syncThemeVariant();
    }

    _snapshotNativeState() {
        const children = this._grid.get_children();
        this._placeholder = children.find(c => !(c instanceof St.Widget)) || children[0] || null;
        for (let i = 0; i < children.length; i++) {
            if (children[i] !== this._placeholder)
                this._origSystemOrder.push(children[i]);
        }

        const entries = discoverNativeItems(this._qs, this._placeholder);
        for (const entry of entries)
            this._nativeMeta.set(entry.id, entry);
    }

    _createBackdropScrim() {
        const scrim = new St.Widget({
            style_class: 'ubac-cc-backdrop-scrim',
            reactive: false,
            visible: false,
            opacity: 0,
            x: 0,
            y: 0,
        });
        scrim.add_constraint(new Clutter.BindConstraint({
            source: global.stage,
            coordinate: Clutter.BindCoordinate.SIZE,
        }));
        Main.layoutManager.uiGroup.add_child(scrim);
        if (this._menu.actor.get_parent() === Main.layoutManager.uiGroup)
            Main.layoutManager.uiGroup.set_child_below_sibling(scrim, this._menu.actor);
        return scrim;
    }

    _bindSignals() {
        const addSig = (obj, sig, fn) => {
            if (!obj)
                return;
            this._signals.push([obj, obj.connect(sig, fn)]);
        };

        this._settings.connect('changed::backdrop-dim', () => {
            if (this._menu?.isOpen) {
                if (this._settings.get_boolean('backdrop-dim'))
                    this._showScrim();
                else
                    this._hideScrim();
            }
        });

        for (const key of [
            'changed::layout-order',
            'changed::hidden-items',
            'changed::wide-items',
            'changed::enabled-ubac-modules',
            'changed::custom-tabs',
        ]) {
            addSig(this._settings, key, () => {
                this._applyFromSettings();
            });
        }

        addSig(this._settings, 'changed::focus-tint', () => this._fixSystemAndFocusIcons());
        addSig(this._settings, 'changed::use-symbolic-settings-icon', () => this._fixSystemAndFocusIcons());

        addSig(this._ifaceSettings, 'changed::color-scheme', () => {
            this._syncThemeVariant();
            this._syncIconPackWithColorScheme();
        });
        addSig(this._ifaceSettings, 'changed::icon-theme', () => this._syncThemeVariant());
        addSig(Main.layoutManager, 'monitors-changed', () => this._syncThemeVariant());

        addSig(this._grid, 'child-added', (_g, child) => {
            if (child && !child._ubacManaged && !this._reordering && child !== this._placeholder && child instanceof St.Widget) {
                discoverNativeItems(this._qs, this._placeholder).forEach(entry => this._nativeMeta.set(entry.id, entry));
                this._applyFromSettings();
            }
        });

        addSig(this._menu, 'open-state-changed', (_m, isOpen) => {
            if (!isOpen) {
                if (this._editCtrl?.isEditing)
                    this._editCtrl.cancelEditMode();
                this._hideScrim();
            } else {
                this._fixSystemAndFocusIcons();
                this._syncThemeVariant();
                this._showScrim();
                this._animateMenuEntrance();
            }
        });
    }

    _detectDarkMode() {
        const scheme = this._ifaceSettings.get_string('color-scheme');
        if (scheme === 'prefer-light')
            return false;
        if (scheme === 'prefer-dark')
            return true;
        const shellVar = Main.getStyleVariant?.();
        return shellVar !== 'light';
    }

    _syncThemeVariant() {
        const isDark = this._detectDarkMode();
        const addCls = isDark ? 'ubac-cc-dark' : 'ubac-cc-light';
        const remCls = isDark ? 'ubac-cc-light' : 'ubac-cc-dark';

        for (const actor of [this._menu.box, this._scrim]) {
            if (!actor)
                continue;
            actor.add_style_class_name(addCls);
            actor.remove_style_class_name(remCls);
        }
        this._editCtrl?.syncThemeClasses(isDark);
        this._notifLayer?.syncThemeClasses(isDark);
    }

    _syncIconPackWithColorScheme() {
        if (this._activeSyncingTheme || !this._settings.get_boolean('sync-ubac-icons-on-dark-mode'))
            return;
        const curIcon = this._ifaceSettings.get_string('icon-theme');
        if (!curIcon.startsWith('Ubac-Icons-'))
            return;
        const isDark = this._ifaceSettings.get_string('color-scheme') === 'prefer-dark';
        const target = isDark ? 'Ubac-Icons-Dark' : 'Ubac-Icons-Light';
        if (curIcon !== target) {
            this._activeSyncingTheme = true;
            try {
                this._ifaceSettings.set_string('icon-theme', target);
            } finally {
                this._activeSyncingTheme = false;
            }
        }
    }

    _fixSystemAndFocusIcons() {
        // 1. Standardize Settings button in top System row so it uses crisp symbolic SF gear
        const sysBox = this._qs._system?._systemItem?.child;
        if (sysBox) {
            const wantSymbolic = this._settings.get_boolean('use-symbolic-settings-icon');
            for (const btn of sysBox.get_children()) {
                // Remove any duplicate Kiwi DND button lingering in session before reload
                if (btn.has_style_class_name?.('kiwi-dnd-button')) {
                    btn.hide();
                    btn.reactive = false;
                    continue;
                }
                const ctorName = btn.constructor?.name || '';
                const iconChild = btn.child;
                const isSettingsBtn = ctorName === 'SettingsItem' ||
                    (btn instanceof St.Button && !btn.has_style_class_name?.('power-item') &&
                     iconChild instanceof St.Icon &&
                     (iconChild.icon_name === 'preferences-system-symbolic' ||
                      btn.accessible_name?.toLowerCase().includes('setting')));
                if (isSettingsBtn && iconChild instanceof St.Icon) {
                    if (!this._origSettingsIconState) {
                        this._origSettingsIconState = {
                            icon: iconChild,
                            gicon: iconChild.gicon,
                            iconName: iconChild.icon_name,
                            iconSize: iconChild.icon_size,
                        };
                    }
                    if (wantSymbolic) {
                        iconChild.gicon = null;
                        iconChild.icon_name = 'preferences-system-symbolic';
                        iconChild.icon_size = 16;
                        iconChild.add_style_class_name('ubac-cc-system-settings-icon');
                    } else {
                        iconChild.icon_name = this._origSettingsIconState.iconName;
                        iconChild.gicon = this._origSettingsIconState.gicon;
                        iconChild.icon_size = this._origSettingsIconState.iconSize;
                        iconChild.remove_style_class_name('ubac-cc-system-settings-icon');
                    }
                }
            }
        }

        // 2. Restore GNOME's real Do Not Disturb toggle & indicator cleanly, styled as macOS Focus
        const dndIndicator = this._qs._doNotDisturb;
        const dndToggle = dndIndicator?.quickSettingsItems?.[0];
        if (dndIndicator && dndToggle) {
            if (!dndToggle.get_parent()) {
                const bgActor = this._qs._backgroundApps?.quickSettingsItems?.[0] ?? null;
                this._menu.insertItemBefore(dndToggle, bgActor, 1);
            }
            if (!this._origDndState) {
                this._origDndState = {
                    title: dndToggle.title,
                    subtitle: dndToggle.subtitle,
                    iconName: dndToggle.iconName,
                    gicon: dndToggle.gicon,
                    indicatorGicon: dndIndicator._indicator?.gicon ?? null,
                    indicatorIconName: dndIndicator._indicator?.icon_name ?? 'notifications-disabled-symbolic',
                };
            }
            dndToggle.show();
            dndIndicator._syncIndicatorsVisible?.();

            const focusEnabled = this._settings.get_boolean('focus-tint');
            const moonGicon = loadLocalIcon(this._extension.dir, 'ubac-cc-moon-symbolic');
            if (focusEnabled) {
                dndToggle.title = _('Focus');
                dndToggle.iconName = 'notifications-disabled-symbolic';
                if (moonGicon) {
                    dndToggle.gicon = moonGicon;
                    if (dndIndicator._indicator)
                        dndIndicator._indicator.gicon = moonGicon;
                }
                dndToggle.subtitle = dndToggle.checked ? _('On') : _('Off');
                dndToggle.add_style_class_name('ubac-cc-focus-tile');
                if (!this._dndCheckedSigId) {
                    this._dndCheckedSigId = dndToggle.connect('notify::checked', () => {
                        if (this._settings.get_boolean('focus-tint')) {
                            dndToggle.subtitle = dndToggle.checked ? _('On') : _('Off');
                            if (St.Settings.get().enable_animations && this._settings.get_boolean('smooth-animations')) {
                                dndToggle.set_pivot_point(0.5, 0.5);
                                dndToggle.scale_x = 0.96;
                                dndToggle.scale_y = 0.96;
                                dndToggle.ease({
                                    scale_x: 1.0,
                                    scale_y: 1.0,
                                    duration: 210,
                                    mode: Clutter.AnimationMode.EASE_OUT_BACK,
                                });
                            }
                        }
                    });
                }
            } else {
                dndToggle.title = this._origDndState.title;
                dndToggle.subtitle = this._origDndState.subtitle;
                dndToggle.gicon = this._origDndState.gicon;
                dndToggle.iconName = this._origDndState.iconName;
                if (dndIndicator._indicator) {
                    dndIndicator._indicator.gicon = this._origDndState.indicatorGicon;
                    dndIndicator._indicator.icon_name = this._origDndState.indicatorIconName;
                }
                dndToggle.remove_style_class_name('ubac-cc-focus-tile');
            }
        }
    }

    _instantiateUbacActor(id, customTabMap) {
        if (id === 'ubac-media')
            return new UbacMediaWidget();
        if (id === 'ubac-caffeine')
            return new UbacCaffeineToggle(this._extension.dir);
        if (id === 'ubac-accent-bar')
            return new UbacAccentBarWidget();
        if (id === 'ubac-stats')
            return new UbacStatsWidget(this._menu);
        if (id === 'ubac-capture')
            return new UbacCaptureBarWidget();
        if (id.startsWith('custom:')) {
            const spec = customTabMap.get(id.slice('custom:'.length));
            if (spec)
                return new UbacCustomTabTile(spec);
        }
        return null;
    }

    _reconcileUbacActors(enabledModules, customTabs) {
        const wantedIds = new Set(enabledModules);
        const customTabMap = new Map();
        for (const tab of customTabs) {
            const key = `custom:${tab.id}`;
            wantedIds.add(key);
            customTabMap.set(tab.id, tab);
        }

        // Remove unused or stale custom tabs
        for (const [id, actor] of [...this._ubacActors.entries()]) {
            const spec = customTabMap.get(id.slice('custom:'.length));
            const staleCustom = id.startsWith('custom:') && (
                !spec ||
                spec.title !== actor._tabSpec?.title ||
                spec.subtitle !== actor._tabSpec?.subtitle ||
                spec.command !== actor._tabSpec?.command ||
                spec.icon !== actor._tabSpec?.icon ||
                spec.kind !== actor._tabSpec?.kind
            );
            if (!wantedIds.has(id) || staleCustom) {
                try {
                    actor.destroy();
                } catch (_e) {
                }
                this._ubacActors.delete(id);
            }
        }

        // Create missing Ubac modules or custom tabs
        for (const id of wantedIds) {
            if (this._ubacActors.has(id))
                continue;
            const actor = this._instantiateUbacActor(id, customTabMap);
            if (!actor)
                continue;
            this._ubacActors.set(id, actor);
            this._reordering = true;
            try {
                this._grid.add_child(actor);
                this._grid.layout_manager.child_set_property(this._grid, actor, 'column-span', 2);
            } finally {
                this._reordering = false;
            }
        }
    }

    _applyFromSettings() {
        this.applyDraftLayout({
            order: this._settings.get_strv('layout-order'),
            hidden: this._settings.get_strv('hidden-items'),
            wide: this._settings.get_strv('wide-items'),
            modules: this._settings.get_strv('enabled-ubac-modules'),
            customTabs: parseCustomTabs(this._settings.get_string('custom-tabs')),
        });
    }

    applyDraftLayout(draft) {
        const order = Array.isArray(draft.order) ? draft.order : [];
        const hiddenSet = new Set(Array.isArray(draft.hidden) ? draft.hidden : []);
        const wideSet = new Set(Array.isArray(draft.wide) ? draft.wide : []);
        const modules = Array.isArray(draft.modules) ? draft.modules : [];
        const customTabs = Array.isArray(draft.customTabs) ? draft.customTabs : [];

        this._reconcileUbacActors(modules, customTabs);

        const nativeEntries = discoverNativeItems(this._qs, this._placeholder);
        const byId = new Map();
        for (const entry of nativeEntries) {
            this._nativeMeta.set(entry.id, entry);
            byId.set(entry.id, {
                id: entry.id,
                actor: entry.actor,
                label: entry.label,
                isSlider: entry.isSlider,
                pinned: entry.pinned,
            });
        }
        for (const [id, actor] of this._ubacActors.entries()) {
            const modSpec = UBAC_MODULE_CATALOG.find(m => m.id === id);
            const tabSpec = actor._tabSpec;
            byId.set(id, {
                id,
                actor,
                label: modSpec?.title || tabSpec?.title || id,
                isSlider: false,
                pinned: false,
            });
        }

        // Apply hidden visibility safely without hiding GNOME's empty backgroundApps indicator permanently
        for (const [id, entry] of byId.entries()) {
            if (id === 'system' || id === 'background-apps')
                continue;
            if (hiddenSet.has(id)) {
                entry.actor.hide();
                this._hiddenByUbac.add(id);
            } else if (this._hiddenByUbac.has(id) || id.startsWith('ubac-') || id.startsWith('custom:') || id === 'do-not-disturb') {
                entry.actor.show();
                this._hiddenByUbac.delete(id);
            }
        }

        // Compute deterministic display sequence
        const orderedEntries = [];
        const seen = new Set();
        for (const id of order) {
            const entry = byId.get(id);
            if (entry && !seen.has(id)) {
                orderedEntries.push(entry);
                seen.add(id);
            }
        }
        // Place any newly discovered items cleanly before background-apps
        const bgIndex = orderedEntries.findIndex(e => e.id === 'background-apps');
        const extraEntries = [...byId.values()].filter(e => !seen.has(e.id));
        if (bgIndex >= 0)
            orderedEntries.splice(bgIndex, 0, ...extraEntries);
        else
            orderedEntries.push(...extraEntries);

        if (this._placeholder && this._placeholder.get_parent() === this._grid)
            this._grid.set_child_below_sibling(this._placeholder, null);
        let prevActor = this._placeholder;
        this._reordering = true;
        try {
            for (const entry of orderedEntries) {
                const {id, actor, isSlider} = entry;
                if (!actor || actor === this._placeholder || actor.get_parent() !== this._grid)
                    continue;
                if (prevActor && actor !== prevActor)
                    this._grid.set_child_above_sibling(actor, prevActor);
                prevActor = actor;

                const isWide = isSlider ||
                    id === 'system' ||
                    id === 'background-apps' ||
                    wideSet.has(id) ||
                    (FULL_WIDTH_DEFAULT_IDS.has(id) && !order.includes(id));
                const colSpan = isWide ? 2 : 1;
                this._grid.layout_manager.child_set_property(this._grid, actor, 'column-span', colSpan);
            }
        } finally {
            this._reordering = false;
        }
    }

    getVisibleEditableItems() {
        const res = [];
        const children = this._grid.get_children();
        for (let i = 0; i < children.length; i++) {
            const actor = children[i];
            if (!actor || actor === this._placeholder || !actor.visible || !(actor instanceof St.Widget))
                continue;
            const id = actor._ubacItemId || `item-${i}`;
            const modSpec = UBAC_MODULE_CATALOG.find(m => m.id === id);
            const nativeMeta = this._nativeMeta.get(id);
            const label = modSpec?.title || actor._tabSpec?.title || nativeMeta?.label || id;
            res.push({id, actor, label});
        }
        return res;
    }

    _animateMenuEntrance() {
        if (!St.Settings.get().enable_animations || !this._settings.get_boolean('smooth-animations'))
            return;
        const items = this.getVisibleEditableItems();
        let idx = 0;
        for (const {actor} of items) {
            if (!actor.visible)
                continue;
            actor.remove_all_transitions?.();
            actor.opacity = 165;
            actor.translation_y = 6;
            const delay = Math.min(idx * 14, 96);
            actor.ease({
                opacity: 255,
                translation_y: 0,
                duration: 180,
                delay,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            });
            idx++;
        }
    }

    _showScrim() {
        if (!this._scrim || !this._settings.get_boolean('backdrop-dim'))
            return;
        if (this._menu.actor.get_parent() === Main.layoutManager.uiGroup &&
            this._scrim.get_parent() === Main.layoutManager.uiGroup)
            Main.layoutManager.uiGroup.set_child_below_sibling(this._scrim, this._menu.actor);
        this._scrim.show();
        if (St.Settings.get().enable_animations && this._settings.get_boolean('smooth-animations')) {
            this._scrim.ease({
                opacity: 255,
                duration: 180,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            });
        } else {
            this._scrim.opacity = 255;
        }
    }

    _hideScrim() {
        if (!this._scrim)
            return;
        if (St.Settings.get().enable_animations && this._settings.get_boolean('smooth-animations')) {
            this._scrim.ease({
                opacity: 0,
                duration: 150,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
                onComplete: () => this._scrim?.hide(),
            });
        } else {
            this._scrim.opacity = 0;
            this._scrim.hide();
        }
    }

    destroy() {
        for (const [obj, sid] of this._signals) {
            try {
                obj?.disconnect(sid);
            } catch (_e) {
            }
        }
        this._signals = [];

        this._notifLayer?.destroy();
        this._notifLayer = null;

        this._editCtrl?.destroy();
        this._editCtrl = null;

        this._scrim?.destroy();
        this._scrim = null;

        for (const actor of this._ubacActors.values()) {
            try {
                actor.destroy();
            } catch (_e) {
            }
        }
        this._ubacActors.clear();

        // Restore native actors visibility & original grid ordering cleanly
        for (const id of this._hiddenByUbac) {
            const meta = this._nativeMeta.get(id);
            if (meta?.actor && meta.id !== 'background-apps')
                meta.actor.show();
        }
        this._hiddenByUbac.clear();

        const placeholder = this._grid?.get_first_child();
        let prevActor = placeholder;
        for (const actor of this._origSystemOrder) {
            if (!actor || actor.get_parent() !== this._grid)
                continue;
            try {
                if (prevActor && actor !== prevActor)
                    this._grid.set_child_above_sibling(actor, prevActor);
                prevActor = actor;
                const entry = [...this._nativeMeta.values()].find(e => e.actor === actor);
                const origSpan = (entry?.pinned || entry?.isSlider || entry?.id === 'background-apps') ? 2 : 1;
                this._grid.layout_manager.child_set_property(this._grid, actor, 'column-span', origSpan);
            } catch (_e) {
            }
        }

        // Restore Settings button icon
        if (this._origSettingsIconState?.icon) {
            const st = this._origSettingsIconState;
            try {
                st.icon.icon_name = st.iconName;
                st.icon.gicon = st.gicon;
                st.icon.icon_size = st.iconSize;
                st.icon.remove_style_class_name('ubac-cc-system-settings-icon');
            } catch (_e) {
            }
        }
        this._origSettingsIconState = null;

        // Restore native Do Not Disturb labels
        const dndToggle = this._qs?._doNotDisturb?.quickSettingsItems?.[0];
        if (this._dndCheckedSigId && dndToggle) {
            try {
                dndToggle.disconnect(this._dndCheckedSigId);
            } catch (_e) {
            }
            this._dndCheckedSigId = 0;
        }
        if (dndToggle && this._origDndState) {
            try {
                dndToggle.title = this._origDndState.title;
                dndToggle.subtitle = this._origDndState.subtitle;
                dndToggle.gicon = this._origDndState.gicon ?? null;
                dndToggle.iconName = this._origDndState.iconName;
                if (this._qs?._doNotDisturb?._indicator) {
                    this._qs._doNotDisturb._indicator.gicon = this._origDndState.indicatorGicon ?? null;
                    this._qs._doNotDisturb._indicator.icon_name = this._origDndState.indicatorIconName;
                }
                dndToggle.remove_style_class_name('ubac-cc-focus-tile');
            } catch (_e) {
            }
        }
        this._origDndState = null;

        this._menu?.box?.remove_style_class_name('ubac-cc-menu');
        this._menu?.box?.remove_style_class_name('ubac-cc-dark');
        this._menu?.box?.remove_style_class_name('ubac-cc-light');

        this._ifaceSettings = null;
        this._notifSettings = null;
        this._nativeMeta.clear();
        this._origSystemOrder = [];
        this._qs = null;
        this._menu = null;
        this._grid = null;
    }
}

export default class UbacControlCenterExtension extends Extension {
    enable() {
        this._settings = this.getSettings();
        this._coordinator = null;
        this._initWaitId = 0;
        this._initTries = 0;

        const tryAttach = () => {
            const qs = Main.panel.statusArea.quickSettings;
            if (qs?.menu?._grid && qs._system && qs._doNotDisturb) {
                this._initWaitId = 0;
                this._coordinator = new UbacControlCenterCoordinator(this, this._settings);
                return GLib.SOURCE_REMOVE;
            }
            this._initTries++;
            if (this._initTries > 35) {
                this._initWaitId = 0;
                if (qs?.menu?._grid)
                    this._coordinator = new UbacControlCenterCoordinator(this, this._settings);
                return GLib.SOURCE_REMOVE;
            }
            return GLib.SOURCE_CONTINUE;
        };

        if (tryAttach() === GLib.SOURCE_CONTINUE)
            this._initWaitId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 120, tryAttach);
    }

    disable() {
        if (this._initWaitId) {
            GLib.Source.remove(this._initWaitId);
            this._initWaitId = 0;
        }
        this._coordinator?.destroy();
        this._coordinator = null;
        this._settings = null;
    }
}
