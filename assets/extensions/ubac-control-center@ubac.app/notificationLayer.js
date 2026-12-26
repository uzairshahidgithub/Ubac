// SPDX-License-Identifier: GPL-3.0-or-later
/**
 * Separate macOS-style Notification Stack Layer (`UbacNotificationLayer`).
 *
 * Lives as a standalone frosted glass container on `Main.layoutManager.uiGroup`
 * completely separate from Control Center's Quick Settings box and Calendar's card,
 * anchored cleanly below whichever target the user picks in Ubac Settings:
 *   - 'control-center' : Slides down directly below Control Center
 *   - 'calendar'       : Hides DateMenu's side message list & slides down below Calendar
 *
 * Expands dynamically up to half of monitor height to display 4-5 notification
 * stacks comfortably with smooth macOS slide-down and scroll-slider animations.
 */

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageList from 'resource:///org/gnome/shell/ui/messageList.js';
import * as BoxPointer from 'resource:///org/gnome/shell/ui/boxpointer.js';
import {InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';

const UbacNotificationView = GObject.registerClass(
class UbacNotificationView extends MessageList.MessageView {
    _setupMpris() {
        // Media is handled cleanly by Ubac's Now Playing control inside Control Center.
    }

    _addMessageAtIndex(message, index) {
        super._addMessageAtIndex(message, index);
        if (message.has_style_class_name?.('message-notification-group')) {
            const watch = child => child.connectObject('notify::allocation', () => this._clipGroupStack(message), message);
            message.get_children().forEach(watch);
            message.connectObject('child-added', (_g, child) => watch(child), message);
        }
    }

    _clipGroupStack(group) {
        let coverBottom = -Infinity;
        for (const item of group.get_children()) {
            if (!(item instanceof St.Bin) || !item.visible)
                continue;
            const msg = item.child;
            if (!msg)
                continue;
            const top = coverBottom - item.y;
            if (top > 0 && msg.get_theme_node().get_background_color().alpha < 255)
                item.set_clip(0, top, item.width, Math.max(0, item.height - top));
            else
                item.remove_clip();
            coverBottom = Math.max(coverBottom, item.y + msg.y + msg.height);
        }
    }
});

export class UbacNotificationLayer {
    constructor(extension, settings) {
        this._extension = extension;
        this._settings = settings;
        this._injections = new InjectionManager();
        this._signals = [];
        this._anchorSignals = [];
        this._anchorMenu = null;
        this._repositionLaterId = 0;
        this._hiddenDateMessageList = null;
        this._origDateMenuWidthStyle = undefined;
        this._lastScrollVal = 0;
        this._lastAnimatedHeight = -1;
        this._openToken = 0;
        this._destroyed = false;

        this._layer = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: 'ubac-notif-layer bms-popup-blur-target',
            reactive: true,
            can_focus: true,
            visible: false,
            clip_to_allocation: true,
            x: 0,
            y: 0,
        });

        // Header bar with bell icon, title, live count badge & Clear pill
        this._header = new St.BoxLayout({
            style_class: 'ubac-notif-header',
            x_expand: true,
            y_align: Clutter.ActorAlign.CENTER,
        });

        const titleRow = new St.BoxLayout({
            x_expand: true,
            y_align: Clutter.ActorAlign.CENTER,
        });
        titleRow.style = 'spacing: 8px;';
        titleRow.add_child(new St.Icon({
            icon_name: 'preferences-system-notifications-symbolic',
            icon_size: 15,
        }));
        titleRow.add_child(new St.Label({
            text: _('Notifications'),
            style_class: 'ubac-notif-title',
            y_align: Clutter.ActorAlign.CENTER,
        }));
        this._countPill = new St.Label({
            text: '0',
            style_class: 'ubac-notif-count-pill',
            y_align: Clutter.ActorAlign.CENTER,
            visible: false,
        });
        titleRow.add_child(this._countPill);

        this._clearBtn = new St.Button({
            label: _('Clear All'),
            style_class: 'ubac-notif-clear-btn button',
            can_focus: true,
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._clearBtn.connect('clicked', () => this._clearAllWithAnimation());

        this._header.add_child(titleRow);
        this._header.add_child(this._clearBtn);
        this._layer.add_child(this._header);

        // Empty capsule shown neatly when there are zero active notifications
        this._emptyBox = new St.BoxLayout({
            style_class: 'ubac-notif-empty-box',
            x_expand: true,
            x_align: Clutter.ActorAlign.CENTER,
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._emptyLabel = new St.Label({
            text: _('No New Notifications'),
            style_class: 'ubac-notif-empty-label',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._emptyBox.add_child(this._emptyLabel);
        this._layer.add_child(this._emptyBox);

        // Scrollable stack list (expands up to half monitor height for 4-5 notification stacks)
        this._list = new UbacNotificationView();
        this._scroll = new St.ScrollView({
            style_class: 'ubac-notif-scroll vfade',
            x_expand: true,
            y_expand: true,
            vscrollbar_policy: St.PolicyType.AUTOMATIC,
            hscrollbar_policy: St.PolicyType.NEVER,
            overlay_scrollbars: true,
            child: this._list,
            visible: false,
        });
        this._layer.add_child(this._scroll);

        Main.layoutManager.uiGroup.add_child(this._layer);

        this._installPopupManagerGuard();
        this._bindSignals();
        this._syncAnchorTarget();
        this._syncEmptyAndCount();
    }

    _installPopupManagerGuard() {
        const mm = Main.panel?.menuManager;
        if (!mm)
            return;

        const self = this;
        this._injections.overrideMethod(
            mm,
            '_onCapturedEvent',
            original => function (actor, event) {
                const targetActor = global.stage.get_event_actor(event);
                if (self._layer?.visible && targetActor && self._layer.contains(targetActor)) {
                    const etype = event.type();
                    if (etype === Clutter.EventType.BUTTON_PRESS || etype === Clutter.EventType.TOUCH_BEGIN)
                        return Clutter.EVENT_PROPAGATE;
                }
                return original.call(this, actor, event);
            }
        );

        // Refresh already-attached QuickSettings & DateMenu captured-event bindings safely
        for (const menu of [Main.panel.statusArea.quickSettings?.menu, Main.panel.statusArea.dateMenu?.menu]) {
            if (!menu || menu.isOpen)
                continue;
            const idx = mm._menus?.indexOf(menu) ?? -1;
            if (idx >= 0) {
                mm.removeMenu(menu);
                mm.addMenu(menu, idx);
            }
        }
    }

    _bindSignals() {
        const addSig = (obj, sig, fn) => {
            if (obj)
                this._signals.push([obj, obj.connect(sig, fn)]);
        };

        addSig(this._settings, 'changed::notification-layer-enabled', () => this._syncAnchorTarget());
        addSig(this._settings, 'changed::notification-layer-anchor', () => this._syncAnchorTarget());

        addSig(this._list, 'notify::empty', () => {
            this._syncEmptyAndCount();
            this._queueReposition(true);
        });
        addSig(this._list, 'notify::can-clear', () => this._syncEmptyAndCount());
        addSig(this._list, 'child-added', (_list, item) => {
            this._syncEmptyAndCount();
            this._queueReposition(true);
            if (item && this._layer.visible)
                this._animateSingleCardDown(item);
        });
        addSig(this._list, 'child-removed', () => {
            this._syncEmptyAndCount();
            this._queueReposition(true);
        });

        // macOS scroll slider down card glide inside stack scrollview
        const vadj = this._scroll.vadjustment;
        if (vadj) {
            addSig(vadj, 'notify::value', () => {
                const cur = vadj.value;
                const delta = cur - this._lastScrollVal;
                this._lastScrollVal = cur;
                if (this._layer.visible && Math.abs(delta) > 1.0 && this._animsEnabled())
                    this._applyScrollSliderMotion(delta);
            });
        }

        // Dismiss anchor cleanly when user activates any notification inside our separate stack
        const watchSource = source => {
            addSig(source, 'notification-added', () => {
                this._syncEmptyAndCount();
                this._queueReposition(true);
            });
            addSig(source, 'notification-removed', () => {
                this._syncEmptyAndCount();
                this._queueReposition(true);
            });
            for (const notif of source.notifications || [])
                this._watchNotificationActivate(notif);
            addSig(source, 'notification-added', (_s, notif) => this._watchNotificationActivate(notif));
        };
        addSig(Main.messageTray, 'source-added', (_mt, src) => watchSource(src));
        for (const src of Main.messageTray.getSources?.() || [])
            watchSource(src);
    }

    _watchNotificationActivate(notification) {
        if (!notification || notification._ubacLayerWatched)
            return;
        notification._ubacLayerWatched = true;
        notification.connectObject('activated', () => {
            if (this._anchorMenu?.isOpen)
                this._anchorMenu.close(BoxPointer.PopupAnimation.FADE);
            this._closeLayer();
        }, this._layer);
    }

    _animsEnabled() {
        return Boolean(
            St.Settings.get().enable_animations &&
            this._settings.get_boolean('smooth-animations')
        );
    }

    syncThemeClasses(isDark) {
        const addCls = isDark ? 'ubac-cc-dark' : 'ubac-cc-light';
        const remCls = isDark ? 'ubac-cc-light' : 'ubac-cc-dark';
        const bmsAdd = isDark ? 'bms-popup-background-dark' : 'bms-popup-background-light';
        const bmsRem = isDark ? 'bms-popup-background-light' : 'bms-popup-background-dark';
        this._layer.add_style_class_name(addCls);
        this._layer.add_style_class_name(bmsAdd);
        this._layer.remove_style_class_name(remCls);
        this._layer.remove_style_class_name(bmsRem);
    }

    _detachAnchorSignals() {
        for (const [obj, sid] of this._anchorSignals) {
            try {
                obj?.disconnect(sid);
            } catch (_e) {
            }
        }
        this._anchorSignals = [];
    }

    _restoreDateMenuColumn() {
        const dateMenu = Main.panel.statusArea.dateMenu;
        if (this._hiddenDateMessageList) {
            try {
                this._hiddenDateMessageList.show();
            } catch (_e) {
            }
            this._hiddenDateMessageList = null;
        }
        if (dateMenu?.menu?.box && this._origDateMenuWidthStyle !== undefined) {
            dateMenu.menu.box.style = this._origDateMenuWidthStyle;
            this._origDateMenuWidthStyle = undefined;
        }
    }

    _syncAnchorTarget() {
        this._detachAnchorSignals();

        const enabled = this._settings.get_boolean('notification-layer-enabled');
        const anchorKey = this._settings.get_string('notification-layer-anchor');
        const qsMenu = Main.panel.statusArea.quickSettings?.menu ?? null;
        const dateMenu = Main.panel.statusArea.dateMenu;
        const dmMenu = dateMenu?.menu ?? null;

        if (!enabled) {
            this._restoreDateMenuColumn();
            this._anchorMenu = null;
            this._closeLayer(true);
            return;
        }

        const wantCalendar = anchorKey === 'calendar';
        this._anchorMenu = wantCalendar && dmMenu ? dmMenu : qsMenu;

        // Keep Calendar single-column & clean when the separate Notification Layer lives below Calendar
        if (wantCalendar && dateMenu?._messageList) {
            this._hiddenDateMessageList = dateMenu._messageList;
            this._hiddenDateMessageList.hide();
            if (this._origDateMenuWidthStyle === undefined)
                this._origDateMenuWidthStyle = dateMenu.menu.box.style ?? null;
            if (dateMenu._calendar) {
                const [, natW] = dateMenu._calendar.get_preferred_width(-1);
                dateMenu.menu.box.style = `min-width: ${Math.max(320, natW + 24)}px;`;
            }
        } else {
            this._restoreDateMenuColumn();
        }

        if (!this._anchorMenu)
            return;

        const addA = (obj, sig, fn) => {
            if (obj)
                this._anchorSignals.push([obj, obj.connect(sig, fn)]);
        };
        addA(this._anchorMenu, 'open-state-changed', (_m, isOpen) => {
            if (isOpen)
                this._openLayer();
            else
                this._closeLayer();
        });
        addA(this._anchorMenu._boxPointer, 'notify::allocation', () => {
            if (this._anchorMenu?.isOpen)
                this._queueReposition(false);
        });
        addA(this._anchorMenu._boxPointer, 'notify::translation-x', () => {
            if (this._layer?.visible && this._anchorMenu?._boxPointer)
                this._layer.translation_x = this._anchorMenu._boxPointer.translation_x || 0;
        });

        if (this._anchorMenu.isOpen)
            this._openLayer();
        else
            this._closeLayer(true);
    }

    _countNotifications() {
        let total = 0;
        for (const source of Main.messageTray.getSources?.() || [])
            total += source.notifications?.length || 0;
        if (total === 0)
            total = this._list.get_n_children();
        return total;
    }

    _syncEmptyAndCount() {
        const isEmpty = Boolean(this._list.empty);
        const count = this._countNotifications();
        this._emptyBox.visible = isEmpty;
        this._scroll.visible = !isEmpty;

        if (count > 0) {
            this._countPill.text = String(count);
            this._countPill.visible = true;
        } else {
            this._countPill.visible = false;
        }

        const canClear = Boolean(this._list.canClear);
        this._clearBtn.visible = !isEmpty;
        this._clearBtn.reactive = canClear;
        this._clearBtn.can_focus = canClear;
        this._clearBtn.opacity = canClear ? 255 : 135;
    }

    _openLayer() {
        if (!this._anchorMenu || !this._settings.get_boolean('notification-layer-enabled'))
            return;

        this._openToken++;
        this._syncEmptyAndCount();
        this._lastAnimatedHeight = -1;
        this._lastScrollVal = 0;
        if (this._scroll.vadjustment)
            this._scroll.vadjustment.value = 0;

        if (this._anchorMenu.actor?.get_parent() === Main.layoutManager.uiGroup)
            Main.layoutManager.uiGroup.set_child_above_sibling(this._layer, this._anchorMenu.actor);

        this._repositionAndSize(false);

        if (this._animsEnabled()) {
            this._layer.remove_all_transitions();
            this._layer.set_pivot_point(0.5, 0.0);
            this._layer.opacity = 0;
            this._layer.translation_y = -20;
            this._layer.scale_y = 0.96;
            this._layer.show();
            this._layer.ease({
                opacity: 255,
                translation_y: 0,
                scale_y: 1.0,
                duration: 240,
                delay: 32,
                mode: Clutter.AnimationMode.EASE_OUT_CUBIC,
            });
            this._animateAllCardsSlideDown();
        } else {
            this._layer.opacity = 255;
            this._layer.translation_y = 0;
            this._layer.scale_y = 1.0;
            this._layer.show();
        }

        // Re-measure cleanly right after anchor finishes its opening transition
        const tok = this._openToken;
        GLib.timeout_add(GLib.PRIORITY_DEFAULT, 180, () => {
            if (!this._destroyed && tok === this._openToken && this._anchorMenu?.isOpen)
                this._repositionAndSize(false);
            return GLib.SOURCE_REMOVE;
        });
    }

    _closeLayer(instant = false) {
        this._openToken++;
        if (!this._layer.visible)
            return;

        if (!instant && this._animsEnabled()) {
            this._layer.remove_all_transitions();
            this._layer.ease({
                opacity: 0,
                translation_y: -16,
                scale_y: 0.97,
                duration: 155,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
                onComplete: () => {
                    if (!this._destroyed && !this._anchorMenu?.isOpen) {
                        this._layer.hide();
                        this._layer.translation_y = 0;
                        this._layer.scale_y = 1.0;
                    }
                },
            });
        } else {
            this._layer.remove_all_transitions();
            this._layer.opacity = 0;
            this._layer.translation_y = 0;
            this._layer.scale_y = 1.0;
            this._layer.hide();
        }
    }

    _queueReposition(animateHeight = false) {
        if (this._repositionLaterId || this._destroyed)
            return;
        this._repositionLaterId = global.compositor.get_laters().add(Meta.LaterType.BEFORE_REDRAW, () => {
            this._repositionLaterId = 0;
            if (!this._destroyed && this._anchorMenu?.isOpen)
                this._repositionAndSize(animateHeight);
            return GLib.SOURCE_REMOVE;
        });
    }

    _getSteadyAnchorRect(anchorActor) {
        let sx = 0;
        let sy = 0;
        let cur = anchorActor;
        while (cur && cur !== Main.layoutManager.uiGroup && cur !== global.stage) {
            sx += cur.x || 0;
            sy += cur.y || 0;
            cur = cur.get_parent();
        }
        const [rawW, rawH] = anchorActor.get_size();
        const [, natW] = anchorActor.get_preferred_width(-1);
        const w = rawW > 40 ? rawW : natW;
        const [, natH] = anchorActor.get_preferred_height(w);
        const h = rawH > 40 ? rawH : natH;
        return {x: sx, y: sy, width: w, height: h};
    }

    _repositionAndSize(animateHeight) {
        const anchorActor = this._anchorMenu?._boxPointer;
        if (!anchorActor)
            return;

        const monitor = Main.layoutManager.findIndexForActor(anchorActor);
        const area = Main.layoutManager.getWorkAreaForMonitor(monitor);

        const rect = this._getSteadyAnchorRect(anchorActor);
        const rawX = rect.x;
        const rawY = rect.y;
        const anchorW = rect.width;
        const anchorH = rect.height;

        const targetW = Math.round(Math.max(348, Math.min(440, anchorW || 360)));
        const maxLeft = area.x + area.width - targetW - 8;
        const alignedX = Math.round(rawX + Math.max(0, anchorW - targetW));
        const targetX = Math.max(area.x + 8, Math.min(maxLeft, alignedX));

        const gap = 10;
        const targetY = Math.round(rawY + anchorH + gap);

        // Box expands up to half the screen height for 4-5 visible notification stacks
        const halfScreenCap = Math.round(area.height * 0.50);
        const roomBelow = Math.max(76, (area.y + area.height) - targetY - 12);
        const maxBlockHeight = Math.min(halfScreenCap, roomBelow);

        let desiredH = 92;
        if (!this._list.empty) {
            const [, headerNatH] = this._header.get_preferred_height(targetW - 28);
            const [, listNatH] = this._list.get_preferred_height(targetW - 28);
            const paddedListH = listNatH + 22;
            desiredH = Math.max(150, Math.min(maxBlockHeight, headerNatH + paddedListH));
        } else {
            desiredH = Math.min(92, maxBlockHeight);
        }

        this._layer.x = targetX;
        this._layer.y = targetY;
        this._layer.translation_x = anchorActor.translation_x || 0;
        this._layer.width = targetW;

        if (animateHeight && this._animsEnabled() && this._layer.visible && this._lastAnimatedHeight > 0 && Math.abs(this._lastAnimatedHeight - desiredH) > 4) {
            this._lastAnimatedHeight = desiredH;
            this._layer.ease({
                height: desiredH,
                duration: 230,
                mode: Clutter.AnimationMode.EASE_OUT_CUBIC,
            });
        } else {
            this._lastAnimatedHeight = desiredH;
            this._layer.height = desiredH;
        }
    }

    _animateAllCardsSlideDown() {
        if (!this._animsEnabled() || this._list.empty)
            return;
        const children = this._list.get_children();
        let idx = 0;
        for (const child of children) {
            if (!child.visible)
                continue;
            child.remove_all_transitions?.();
            child.translation_y = -14;
            child.opacity = 135;
            child.ease({
                translation_y: 0,
                opacity: 255,
                duration: 220,
                delay: Math.min(idx * 34, 150),
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            });
            idx++;
        }
    }

    _animateSingleCardDown(item) {
        if (!this._animsEnabled())
            return;
        item.remove_all_transitions?.();
        item.translation_y = -18;
        item.opacity = 0;
        item.ease({
            translation_y: 0,
            opacity: 255,
            duration: 230,
            mode: Clutter.AnimationMode.EASE_OUT_CUBIC,
        });
    }

    _applyScrollSliderMotion(delta) {
        const kick = Math.max(-12, Math.min(12, delta > 0 ? Math.max(4, delta * 0.25) : Math.min(-4, delta * 0.25)));
        for (const child of this._list.get_children()) {
            if (!child.visible)
                continue;
            child.translation_y = kick;
            child.ease({
                translation_y: 0,
                duration: 180,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            });
        }
    }

    _clearAllWithAnimation() {
        if (this._list.empty)
            return;
        this._list.clear();
        if (this._animsEnabled()) {
            this._clearBtn.set_pivot_point(0.5, 0.5);
            this._clearBtn.scale_x = 0.92;
            this._clearBtn.scale_y = 0.92;
            this._clearBtn.ease({
                scale_x: 1.0,
                scale_y: 1.0,
                duration: 180,
                mode: Clutter.AnimationMode.EASE_OUT_BACK,
            });
        }
    }

    destroy() {
        this._destroyed = true;
        if (this._repositionLaterId) {
            global.compositor.get_laters().remove(this._repositionLaterId);
            this._repositionLaterId = 0;
        }
        this._detachAnchorSignals();
        for (const [obj, sid] of this._signals) {
            try {
                obj?.disconnect(sid);
            } catch (_e) {
            }
        }
        this._signals = [];
        this._restoreDateMenuColumn();

        const mm = Main.panel?.menuManager;
        this._injections.clear();
        if (mm) {
            for (const menu of [Main.panel.statusArea.quickSettings?.menu, Main.panel.statusArea.dateMenu?.menu]) {
                if (!menu || menu.isOpen)
                    continue;
                const idx = mm._menus?.indexOf(menu) ?? -1;
                if (idx >= 0) {
                    mm.removeMenu(menu);
                    mm.addMenu(menu, idx);
                }
            }
        }

        this._layer?.destroy();
        this._layer = null;
        this._list = null;
        this._scroll = null;
        this._extension = null;
        this._settings = null;
    }
}
