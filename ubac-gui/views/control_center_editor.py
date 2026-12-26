"""Native macOS-style Control Center editor embedded inside Ubac Appearance.

Renders:
1. Header actions (`+ Add Control`, `Reset`, and `✓ Save`) scoped directly to
   `org.gnome.shell.extensions.ubac-control-center`.
2. Clean, frosted Control Center preview stage (`Adw.Clamp(maximum_size=420)`) with
   natural drag-to-reorder spacing, click selection bar (`◀`, `▶`, `1x / 2x`),
   and macOS-style hover minus badge (`−`), with zero dashed outlines or HUD clutter.
3. Responsive `Available Controls` gallery (`Gtk.FlowBox`) containing hidden system
   controls, disabled Ubac widgets, and ready-to-add Shortcuts & App Actions.
4. Native Add Control dialog for custom Shortcuts, Installed App Actions, and Commands.
5. Authoritative extension behavior switches inside Ubac.
"""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
gi.require_version("GObject", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from controller import UbacController  # noqa: E402
from modules.control_center import (  # noqa: E402
    CUSTOM_ICON_CHOICES,
    ControlCenterDraft,
    ControlCenterManager,
    ControlItemView,
    PINNED_SYSTEM_IDS,
)
from system.apple_icons import sf_icon_name  # noqa: E402


class ControlCenterEditorSection:
    """Self-contained Control Center editor section mounted in Appearance."""

    def __init__(
        self,
        controller: UbacController,
        toast_cb: Callable[[str], None],
        parent_window_cb: Callable[[], Gtk.Window | None],
        on_check_warnings_cb: Callable[[list[str]], None] | None = None,
    ) -> None:
        self._ctl = controller
        self._toast = toast_cb
        self._get_window = parent_window_cb
        self._on_warnings = on_check_warnings_cb
        self._draft: ControlCenterDraft = self._ctl.control_center.load_draft()
        self._selected_id: str | None = None
        self._dirty = False
        self._updating_switches = False

        self.group = Adw.PreferencesGroup(
            title="Control Center",
            description="Drag controls to make space and reorder, pick a width, or add shortcuts and app actions.",
        )

        self._save_btn = Gtk.Button(
            valign=Gtk.Align.CENTER,
            tooltip_text="Save and apply Control Center changes live",
            css_classes=["ubac-macos-btn"],
        )
        self._save_btn.connect("clicked", lambda _b: self._commit_draft())

        self._add_btn = Gtk.Button(
            valign=Gtk.Align.CENTER,
            tooltip_text="Create a shortcut, app action, or system command control",
            css_classes=["ubac-macos-btn"],
        )
        add_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        add_box.append(Gtk.Image.new_from_icon_name(sf_icon_name("add")))
        add_box.append(Gtk.Label(label="Add Control"))
        self._add_btn.set_child(add_box)
        self._add_btn.connect("clicked", lambda _b: self.open_add_control_dialog())

        self._reset_btn = Gtk.Button(
            label="Reset",
            valign=Gtk.Align.CENTER,
            tooltip_text="Restore default macOS 26 Control Center layout",
            css_classes=["ubac-macos-btn"],
        )
        self._reset_btn.connect("clicked", lambda _b: self._reset_to_defaults())

        header_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, valign=Gtk.Align.CENTER)
        header_actions.append(self._add_btn)
        header_actions.append(self._reset_btn)
        header_actions.append(self._save_btn)
        self.group.set_header_suffix(header_actions)

        # Main editor card (Stage + contextual selection bar + Available Controls gallery)
        editor_root = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_top=6,
            margin_bottom=6,
            margin_start=6,
            margin_end=6,
        )

        stage_clamp = Adw.Clamp(maximum_size=460, tightening_threshold=340)
        self._stage_frame = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            css_classes=["ubac-cc-editor-stage"],
        )
        self._install_stage_drop_target(self._stage_frame)

        # Subtle static header bar preview mirroring real Control Center top icons
        top_bar_preview = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            css_classes=["ubac-cc-stage-topbar"],
        )
        top_lbl = Gtk.Label(
            label="Preview Layout",
            xalign=0,
            hexpand=True,
            css_classes=["caption", "dim-label", "heading"],
        )
        self._count_badge = Gtk.Label(
            label="",
            xalign=1,
            css_classes=["caption", "dim-label"],
        )
        top_bar_preview.append(top_lbl)
        top_bar_preview.append(self._count_badge)
        self._stage_frame.append(top_bar_preview)

        self._stage_grid = Gtk.Grid(
            column_spacing=8,
            row_spacing=8,
            column_homogeneous=True,
            hexpand=True,
        )
        self._stage_frame.append(self._stage_grid)
        stage_clamp.set_child(self._stage_frame)
        editor_root.append(stage_clamp)

        # Smooth contextual bar for the selected tile (move earlier/later, 1x/2x resize, remove)
        self._selection_bar = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            halign=Gtk.Align.CENTER,
            margin_top=2,
            css_classes=["ubac-cc-selection-bar"],
        )
        self._sel_title_lbl = Gtk.Label(
            label="Click any control to resize or adjust position",
            css_classes=["caption", "dim-label"],
        )
        self._sel_actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, visible=False)

        self._move_prev_btn = Gtk.Button(
            icon_name=sf_icon_name("chevron-left"),
            tooltip_text="Move earlier",
            css_classes=["ubac-macos-btn"],
        )
        self._move_prev_btn.connect("clicked", lambda _b: self._nudge_selected(-1))

        self._move_next_btn = Gtk.Button(
            icon_name=sf_icon_name("chevron-right"),
            tooltip_text="Move later",
            css_classes=["ubac-macos-btn"],
        )
        self._move_next_btn.connect("clicked", lambda _b: self._nudge_selected(1))

        self._width_toggle_btn = Gtk.Button(
            label="Width: 1×",
            tooltip_text="Switch between 1-column and 2-column width",
            css_classes=["ubac-macos-btn"],
        )
        self._width_toggle_btn.connect("clicked", lambda _b: self._toggle_selected_width())

        self._sel_remove_btn = Gtk.Button(
            label="Remove",
            tooltip_text="Move control back to Available Controls",
            css_classes=["ubac-macos-btn"],
        )
        self._sel_remove_btn.connect("clicked", lambda _b: self._remove_selected())

        for w in (self._move_prev_btn, self._move_next_btn, self._width_toggle_btn, self._sel_remove_btn):
            self._sel_actions_box.append(w)

        self._selection_bar.append(self._sel_title_lbl)
        self._selection_bar.append(self._sel_actions_box)
        editor_root.append(self._selection_bar)

        # Available Controls gallery (supports click-to-add & drag-out-to-remove)
        avail_section = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            margin_top=2,
            css_classes=["ubac-cc-available-panel"],
        )
        self._install_available_drop_target(avail_section)

        avail_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        avail_hdr.append(
            Gtk.Label(
                label="Available Controls",
                xalign=0,
                hexpand=True,
                css_classes=["heading"],
            )
        )
        self._avail_sub_lbl = Gtk.Label(
            label="Click or drag up to add · Drag a tile down here to remove",
            xalign=1,
            css_classes=["caption", "dim-label"],
        )
        avail_hdr.append(self._avail_sub_lbl)
        avail_section.append(avail_hdr)

        self._avail_flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=False,
            row_spacing=8,
            column_spacing=8,
            min_children_per_line=1,
            max_children_per_line=4,
            valign=Gtk.Align.START,
        )
        avail_section.append(self._avail_flow)
        editor_root.append(avail_section)

        editor_row = Adw.PreferencesRow(
            activatable=False,
            child=editor_root,
            css_classes=["ubac-cc-editor-host-row"],
        )
        self.group.add(editor_row)

        # Separate Notification Stack Layer settings (attached cleanly below Control Center or Calendar)
        notif_enabled, notif_anchor = self._ctl.control_center.get_notification_layer_config()
        self._notif_layer_switch = Adw.SwitchRow(
            title="Separate Notification Layer",
            subtitle="Floating frosted stack below the chosen panel popup, expanding up to half screen height",
            active=notif_enabled,
        )
        self._notif_layer_switch.connect("notify::active", self._on_notif_layer_toggled)
        self.group.add(self._notif_layer_switch)

        anchor_labels = ["Below Control Center", "Below Calendar"]
        anchor_values = ["control-center", "calendar"]
        self._notif_anchor_row = Adw.ComboRow(
            title="Notification Stack Position",
            subtitle="Share the notification layer smoothly below Control Center or Calendar",
            model=Gtk.StringList.new(anchor_labels),
            sensitive=notif_enabled,
        )
        self._notif_anchor_row.set_selected(0 if notif_anchor == "control-center" else 1)
        self._notif_anchor_row.connect("notify::selected", self._on_notif_anchor_changed, anchor_values)
        self.group.add(self._notif_anchor_row)

        # Behavior settings right inside Ubac -> Appearance -> Control Center
        self._switch_rows: list[tuple[str, Adw.SwitchRow]] = []
        for key, title, subtitle, active in self._ctl.control_center.get_behavior_switches():
            row = Adw.SwitchRow(title=title, subtitle=subtitle, active=active)
            row.connect("notify::active", self._on_behavior_switch_toggled, key)
            self._switch_rows.append((key, row))
            self.group.add(row)

        self._sync_dirty_ui()
        self._rebuild_grid()
        self._rebuild_available()

    # ------------------------------------------------------------------
    # State Sync & Persistence
    # ------------------------------------------------------------------
    def _mark_dirty(self, dirty: bool = True) -> None:
        self._dirty = dirty
        self._sync_dirty_ui()

    def _sync_dirty_ui(self) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        box.append(Gtk.Image.new_from_icon_name(sf_icon_name("check")))
        box.append(Gtk.Label(label="Save" if self._dirty else "Saved"))
        self._save_btn.set_child(box)
        self._save_btn.set_sensitive(self._dirty)
        if self._dirty:
            self._save_btn.remove_css_class("ubac-macos-btn")
            self._save_btn.add_css_class("suggested-action")
        else:
            self._save_btn.remove_css_class("suggested-action")
            self._save_btn.add_css_class("ubac-macos-btn")

    def _commit_draft(self) -> None:
        try:
            writes, _rp = self._ctl.control_center.save_draft(self._draft, create_snapshot=False)
            warnings = [w.warning for w in writes if not w.matched and w.warning]
            if self._on_warnings is not None:
                self._on_warnings(warnings)
            self._mark_dirty(False)
            self._toast("Control Center updated live")
        except Exception as exc:
            self._toast(f"Failed to save Control Center: {exc}")

    def _reset_to_defaults(self) -> None:
        try:
            self._draft = self._ctl.control_center.reset_defaults()
            self._selected_id = None
            self._mark_dirty(False)
            self._rebuild_all()
            self._toast("Control Center restored to macOS 26 defaults")
        except Exception as exc:
            self._toast(f"Reset failed: {exc}")

    def _on_notif_layer_toggled(self, row: Adw.SwitchRow, _pspec: object) -> None:
        if self._updating_switches:
            return
        active = bool(row.get_active())
        self._notif_anchor_row.set_sensitive(active)
        try:
            wr = self._ctl.control_center.set_notification_layer_enabled(active)
            if self._on_warnings is not None and not wr.matched and wr.warning:
                self._on_warnings([wr.warning])
        except Exception as exc:
            self._toast(f"Notification layer update failed: {exc}")

    def _on_notif_anchor_changed(self, row: Adw.ComboRow, _pspec: object, values: list[str]) -> None:
        if self._updating_switches:
            return
        idx = int(row.get_selected())
        anchor = values[idx] if 0 <= idx < len(values) else "control-center"
        try:
            wr = self._ctl.control_center.set_notification_layer_anchor(anchor)
            if self._on_warnings is not None and not wr.matched and wr.warning:
                self._on_warnings([wr.warning])
            lbl = "Control Center" if anchor == "control-center" else "Calendar"
            self._toast(f"Notification Stack Layer anchored below {lbl}")
        except Exception as exc:
            self._toast(f"Notification position update failed: {exc}")

    def _on_behavior_switch_toggled(self, row: Adw.SwitchRow, _pspec: object, key: str) -> None:
        if self._updating_switches:
            return
        try:
            wr = self._ctl.control_center.set_behavior_switch(key, bool(row.get_active()))
            if self._on_warnings is not None and not wr.matched and wr.warning:
                self._on_warnings([wr.warning])
        except Exception as exc:
            self._toast(f"Setting update failed: {exc}")

    # ------------------------------------------------------------------
    # Stage Rendering (Clean 2-Column Mac-Style Tiles + Hover Remove)
    # ------------------------------------------------------------------
    def _rebuild_all(self) -> None:
        self._rebuild_grid()
        self._rebuild_available()
        self._sync_selection_bar()

    def _rebuild_grid(self) -> None:
        while child := self._stage_grid.get_first_child():
            self._stage_grid.remove(child)

        items = self._draft.active_controls()
        self._count_badge.set_label(f"{len(items)} active")

        if self._selected_id and not any(c.id == self._selected_id for c in items):
            self._selected_id = None

        row = 0
        col = 0
        for item in items:
            span = 2 if item.wide else 1
            if col + span > 2:
                row += 1
                col = 0
            tile_widget = self._make_stage_tile(item)
            self._stage_grid.attach(tile_widget, col, row, span, 1)
            col += span
            if col >= 2:
                row += 1
                col = 0

        self._sync_selection_bar()

    def _make_stage_tile(self, item: ControlItemView) -> Gtk.Widget:
        is_selected = item.id == self._selected_id
        classes = ["ubac-cc-stage-tile"]
        if item.id == "do-not-disturb":
            classes.append("ubac-cc-stage-focus")
        elif item.id == "ubac-caffeine":
            classes.append("ubac-cc-stage-amber")
        if is_selected:
            classes.append("ubac-cc-tile-selected")

        card = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=10,
            hexpand=True,
            css_classes=classes,
        )

        icon_badge = Gtk.Box(
            valign=Gtk.Align.CENTER,
            halign=Gtk.Align.CENTER,
            css_classes=["ubac-cc-stage-icon-badge"],
        )
        icon_badge.append(Gtk.Image(icon_name=item.icon_name, pixel_size=16))
        card.append(icon_badge)

        text_col = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=1,
            valign=Gtk.Align.CENTER,
            hexpand=True,
        )
        text_col.append(
            Gtk.Label(
                label=item.title,
                xalign=0,
                ellipsize=3,
                css_classes=["heading"],
            )
        )
        text_col.append(
            Gtk.Label(
                label=item.subtitle,
                xalign=0,
                ellipsize=3,
                css_classes=["caption", "dim-label"],
            )
        )
        card.append(text_col)

        # Top-right clean macOS minus badge shown only on hover or selection (keeps left icon clear)
        overlay = Gtk.Overlay(hexpand=True)
        overlay.set_child(card)

        remove_btn = Gtk.Button(
            label="−",
            tooltip_text=f"Remove {item.title} to Available Controls",
            halign=Gtk.Align.END,
            valign=Gtk.Align.START,
            margin_top=6,
            margin_end=6,
            opacity=1.0 if is_selected else 0.0,
            sensitive=True,
            css_classes=["ubac-cc-stage-remove-dot", "circular"],
        )
        remove_btn.update_property([Gtk.AccessibleProperty.LABEL], [f"Remove {item.title}"])
        remove_btn.connect("clicked", lambda _b, cid=item.id: self._remove_control_by_id(cid))
        overlay.add_overlay(remove_btn)

        # Hover show/hide for the minus badge
        motion = Gtk.EventControllerMotion.new()
        motion.connect("enter", lambda *_a, rb=remove_btn: rb.set_opacity(1.0))
        motion.connect(
            "leave",
            lambda *_a, rb=remove_btn, cid=item.id: rb.set_opacity(1.0 if self._selected_id == cid else 0.0),
        )
        overlay.add_controller(motion)

        # Click-to-select (smoothly pops selection bar without adding ugly boxes)
        click = Gtk.GestureClick.new()
        click.connect("released", lambda _g, _n, _x, _y, cid=item.id: self._select_tile(cid))
        card.add_controller(click)

        # Drag-to-move source
        drag_src = Gtk.DragSource.new()
        drag_src.set_actions(Gdk.DragAction.MOVE)
        drag_src.connect(
            "prepare",
            lambda _s, _x, _y, cid=item.id: Gdk.ContentProvider.new_for_value(
                GObject.Value(GObject.TYPE_STRING, f"active:{cid}")
            ),
        )

        def _on_drag_begin(_src: Gtk.DragSource, _drag: Gdk.Drag, widget: Gtk.Widget = card) -> None:
            widget.add_css_class("ubac-cc-tile-dragging")
            try:
                if widget.get_realized():
                    drag_src.set_icon(Gtk.WidgetPaintable.new(widget), 20, 20)
            except Exception:
                pass

        def _on_drag_end(_src: Gtk.DragSource, _drag: Gdk.Drag, _del: bool, widget: Gtk.Widget = card) -> None:
            widget.remove_css_class("ubac-cc-tile-dragging")

        drag_src.connect("drag-begin", _on_drag_begin)
        drag_src.connect("drag-end", _on_drag_end)
        card.add_controller(drag_src)

        # Drop target on tile: highlights cleanly and shifts layout to make space
        drop_tgt = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)
        drop_tgt.connect(
            "enter",
            lambda _t, _x, _y, widget=card: (widget.add_css_class("ubac-cc-drop-slot"), Gdk.DragAction.MOVE)[1],
        )
        drop_tgt.connect(
            "leave",
            lambda _t, widget=card: widget.remove_css_class("ubac-cc-drop-slot"),
        )
        drop_tgt.connect(
            "drop",
            lambda _t, val, _x, _y, target_cid=item.id, widget=card: self._handle_tile_drop(
                val, target_cid, widget
            ),
        )
        card.add_controller(drop_tgt)
        return overlay

    def _install_stage_drop_target(self, stage_box: Gtk.Widget) -> None:
        drop_tgt = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)
        drop_tgt.connect("drop", lambda _t, val, _x, _y: self._handle_stage_drop(val))
        stage_box.add_controller(drop_tgt)

    def _install_available_drop_target(self, avail_box: Gtk.Widget) -> None:
        drop_tgt = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
        drop_tgt.connect(
            "enter",
            lambda _t, _x, _y, widget=avail_box: (widget.add_css_class("ubac-cc-drop-slot"), Gdk.DragAction.MOVE)[1],
        )
        drop_tgt.connect(
            "leave",
            lambda _t, widget=avail_box: widget.remove_css_class("ubac-cc-drop-slot"),
        )
        drop_tgt.connect("drop", lambda _t, val, _x, _y, widget=avail_box: self._handle_available_drop(val, widget))
        avail_box.add_controller(drop_tgt)

    @staticmethod
    def _unwrap_dnd_payload(raw_val: object) -> str:
        if hasattr(raw_val, "get_string"):
            return str(raw_val.get_string() or "")
        return str(raw_val or "")

    def _handle_tile_drop(self, raw_val: object, target_cid: str, widget: Gtk.Widget) -> bool:
        widget.remove_css_class("ubac-cc-drop-slot")
        payload = self._unwrap_dnd_payload(raw_val)
        if payload.startswith("active:"):
            src_cid = payload.removeprefix("active:")
            if self._draft.move_control(src_cid, target_cid):
                self._selected_id = src_cid
                self._mark_dirty(True)
                self._rebuild_all()
                return True
            return False
        if payload.startswith("avail:"):
            avail_id = payload.removeprefix("avail:")
            added_id = self._draft.add_from_available(avail_id, insert_before_id=target_cid)
            self._selected_id = added_id
            self._mark_dirty(True)
            self._rebuild_all()
            return True
        return False

    def _handle_stage_drop(self, raw_val: object) -> bool:
        payload = self._unwrap_dnd_payload(raw_val)
        if payload.startswith("avail:"):
            avail_id = payload.removeprefix("avail:")
            added_id = self._draft.add_from_available(avail_id)
            self._selected_id = added_id
            self._mark_dirty(True)
            self._rebuild_all()
            return True
        return False

    def _handle_available_drop(self, raw_val: object, widget: Gtk.Widget) -> bool:
        widget.remove_css_class("ubac-cc-drop-slot")
        payload = self._unwrap_dnd_payload(raw_val)
        if payload.startswith("active:"):
            src_cid = payload.removeprefix("active:")
            return self._remove_control_by_id(src_cid)
        return False

    # ------------------------------------------------------------------
    # Contextual Tile Actions (Click / Nudge / Width / Remove)
    # ------------------------------------------------------------------
    def _select_tile(self, cid: str) -> None:
        self._selected_id = None if self._selected_id == cid else cid
        self._rebuild_grid()

    def _sync_selection_bar(self) -> None:
        active = {c.id: c for c in self._draft.active_controls()}
        sel = active.get(self._selected_id or "")
        if sel is None:
            self._sel_title_lbl.set_label("Click a control to resize or nudge, or drag tiles smoothly")
            self._sel_actions_box.set_visible(False)
            return

        self._sel_title_lbl.set_label(sel.title)
        self._sel_actions_box.set_visible(True)
        ordered = list(active.keys())
        idx = ordered.index(sel.id)
        self._move_prev_btn.set_sensitive(idx > 0)
        self._move_next_btn.set_sensitive(idx < len(ordered) - 1)
        self._width_toggle_btn.set_visible(sel.resizable)
        self._width_toggle_btn.set_label("Size: 2× Wide" if sel.wide else "Size: 1× Tile")
        self._sel_remove_btn.set_sensitive(sel.id not in PINNED_SYSTEM_IDS)

    def _nudge_selected(self, delta: int) -> None:
        if self._selected_id and self._draft.move_step(self._selected_id, delta):
            self._mark_dirty(True)
            self._rebuild_all()

    def _toggle_selected_width(self) -> None:
        if self._selected_id and self._draft.toggle_width(self._selected_id):
            self._mark_dirty(True)
            self._rebuild_all()

    def _remove_selected(self) -> None:
        if self._selected_id:
            self._remove_control_by_id(self._selected_id)

    def _remove_control_by_id(self, cid: str) -> bool:
        if self._draft.remove_to_available(cid):
            if self._selected_id == cid:
                self._selected_id = None
            self._mark_dirty(True)
            self._rebuild_all()
            return True
        return False

    # ------------------------------------------------------------------
    # Available Controls Gallery
    # ------------------------------------------------------------------
    def _rebuild_available(self) -> None:
        while child := self._avail_flow.get_first_child():
            self._avail_flow.remove(child)

        available = self._draft.available_controls()
        for item in available:
            self._avail_flow.append(self._make_available_chip(item))

        # Dedicated "+ New Shortcut / App Action" card at the end
        new_btn = Gtk.Button(
            tooltip_text="Create custom shortcut, installed app launcher, or action control",
            css_classes=["ubac-cc-avail-card", "ubac-cc-avail-add"],
        )
        nbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        nbox.append(Gtk.Image.new_from_icon_name(sf_icon_name("add")))
        nbox.append(Gtk.Label(label="New Shortcut / App…", css_classes=["heading"]))
        new_btn.set_child(nbox)
        new_btn.connect("clicked", lambda _b: self.open_add_control_dialog())
        self._avail_flow.append(new_btn)

    def _make_available_chip(self, item: ControlItemView) -> Gtk.Widget:
        btn = Gtk.Button(
            tooltip_text=f"Add {item.title} ({item.subtitle}) to Control Center",
            css_classes=["ubac-cc-avail-card"],
        )
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.append(Gtk.Image(icon_name=item.icon_name, pixel_size=15))

        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, hexpand=True)
        col.append(Gtk.Label(label=item.title, xalign=0, ellipsize=3, css_classes=["heading"]))
        col.append(Gtk.Label(label=item.subtitle, xalign=0, ellipsize=3, css_classes=["caption", "dim-label"]))
        row.append(col)

        row.append(Gtk.Image.new_from_icon_name(sf_icon_name("add")))
        btn.set_child(row)
        btn.connect("clicked", lambda _b, it=item: self._add_available_item(it))

        drag_src = Gtk.DragSource.new()
        drag_src.set_actions(Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        drag_src.connect(
            "prepare",
            lambda _s, _x, _y, cid=item.id: Gdk.ContentProvider.new_for_value(
                GObject.Value(GObject.TYPE_STRING, f"avail:{cid}")
            ),
        )
        btn.add_controller(drag_src)
        return btn

    def _add_available_item(self, item: ControlItemView) -> None:
        added_id = self._draft.add_from_available(item)
        self._selected_id = added_id
        self._mark_dirty(True)
        self._rebuild_all()

    # ------------------------------------------------------------------
    # Add Control Modal (Shortcuts, Installed Apps, Commands)
    # ------------------------------------------------------------------
    def open_add_control_dialog(self) -> None:
        parent = self._get_window()
        win = Adw.Window(
            title="Add Control",
            transient_for=parent,
            modal=True,
            default_width=480,
            default_height=660,
        )
        tview = Adw.ToolbarView()
        hb = Adw.HeaderBar()
        cancel_btn = Gtk.Button(label="Cancel", css_classes=self._ctl.theming.button_classes("flat"))
        cancel_btn.connect("clicked", lambda _b: win.close())
        hb.pack_start(cancel_btn)

        create_btn = Gtk.Button(
            label="Add Control",
            css_classes=self._ctl.theming.button_classes("primary"),
        )
        hb.pack_end(create_btn)
        tview.add_top_bar(hb)

        page = Adw.PreferencesPage()
        kind_state = ["shortcut"]
        selected_icon = [CUSTOM_ICON_CHOICES[0][0]]

        # 1. Kind selector + preset shortcuts or installed apps picker
        source_group = Adw.PreferencesGroup(
            title="Control Type",
            description="Add an instant Shortcut, an installed App Action, or a custom command.",
        )

        kind_labels = ["Shortcut / System Action", "Installed App Action", "Custom Command"]
        kind_values = ["shortcut", "app", "action"]
        kind_row = Adw.ComboRow(
            title="Kind",
            model=Gtk.StringList.new(kind_labels),
        )
        source_group.add(kind_row)

        quick_shortcuts: list[tuple[str, str, str, str]] = [
            ("Screenshot", "Capture screen or region", "camera-photo-symbolic", "action:screenshot"),
            ("Lock Screen", "Lock display immediately", "changes-prevent-symbolic", "action:lock-screen"),
            ("Mission Control", "Show open windows overview", "view-grid-symbolic", "action:overview"),
            ("App Grid", "Show installed applications", "view-app-grid-symbolic", "action:apps-grid"),
            ("Display Settings", "Open Display preferences", "preferences-desktop-display-symbolic", "gnome-display-panel.desktop"),
            ("Sound Settings", "Open Audio preferences", "audio-speakers-symbolic", "gnome-sound-panel.desktop"),
        ]
        shortcut_row = Adw.ComboRow(
            title="Preset Shortcut",
            model=Gtk.StringList.new([f"{t} ({s})" for t, s, _i, _c in quick_shortcuts]),
        )
        source_group.add(shortcut_row)

        apps_list = ControlCenterManager.list_installable_apps()
        app_labels = [name for _id, name, _ic in apps_list] or ["Files"]
        app_row = Adw.ComboRow(
            title="Application",
            model=Gtk.StringList.new(app_labels),
            visible=False,
        )
        source_group.add(app_row)
        page.add(source_group)

        # 2. Details
        details_group = Adw.PreferencesGroup(title="Appearance and Action")
        title_entry = Adw.EntryRow(title="Control Name")
        subtitle_entry = Adw.EntryRow(title="Subtitle")
        command_entry = Adw.EntryRow(title="Command or Desktop ID")
        wide_switch = Adw.SwitchRow(
            title="Wide Two-Column Tile",
            subtitle="Stretch this control across two columns",
            active=False,
        )

        # Fill initial values from first preset shortcut
        title_entry.set_text(quick_shortcuts[0][0])
        subtitle_entry.set_text("Shortcut · " + quick_shortcuts[0][1])
        command_entry.set_text(quick_shortcuts[0][3])
        selected_icon[0] = quick_shortcuts[0][2]

        details_group.add(title_entry)
        details_group.add(subtitle_entry)
        details_group.add(command_entry)
        details_group.add(wide_switch)

        # Icon gallery picker
        icon_flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            column_spacing=8,
            row_spacing=8,
            min_children_per_line=4,
            max_children_per_line=6,
            margin_top=10,
            margin_bottom=10,
            margin_start=12,
            margin_end=12,
        )
        icon_btns: list[tuple[str, Gtk.ToggleButton]] = []
        first_group: Gtk.ToggleButton | None = None
        for ic_name, ic_label in CUSTOM_ICON_CHOICES:
            tb = Gtk.ToggleButton(
                tooltip_text=ic_label,
                css_classes=["ubac-macos-btn"],
                child=Gtk.Image(icon_name=ic_name, pixel_size=16),
            )
            if first_group is None:
                first_group = tb
            else:
                tb.set_group(first_group)
            tb.set_active(ic_name == selected_icon[0])

            def _pick_icon(btn: Gtk.ToggleButton, name: str = ic_name) -> None:
                if btn.get_active():
                    selected_icon[0] = name

            tb.connect("toggled", _pick_icon)
            icon_btns.append((ic_name, tb))
            icon_flow.append(tb)

        details_group.add(Adw.PreferencesRow(activatable=False, child=icon_flow))
        page.add(details_group)

        def _sync_icon_selection(target_ic: str) -> None:
            for ic_n, tb in icon_btns:
                if ic_n == target_ic:
                    tb.set_active(True)
                    break

        def _apply_shortcut_sel() -> None:
            idx = shortcut_row.get_selected()
            if 0 <= idx < len(quick_shortcuts):
                t, sub, ic, cmd = quick_shortcuts[idx]
                title_entry.set_text(t)
                subtitle_entry.set_text(f"Shortcut · {sub}")
                command_entry.set_text(cmd)
                selected_icon[0] = ic
                _sync_icon_selection(ic)

        def _apply_app_sel() -> None:
            idx = app_row.get_selected()
            if 0 <= idx < len(apps_list):
                app_id, app_name, app_ic = apps_list[idx]
                title_entry.set_text(app_name[:28])
                subtitle_entry.set_text("App Action")
                command_entry.set_text(app_id)
                selected_icon[0] = app_ic or "applications-system-symbolic"

        def _on_kind_changed(dd: Adw.ComboRow, _pspec: object) -> None:
            k = kind_values[dd.get_selected()]
            kind_state[0] = k
            shortcut_row.set_visible(k == "shortcut")
            app_row.set_visible(k == "app")
            if k == "shortcut":
                _apply_shortcut_sel()
            elif k == "app":
                _apply_app_sel()
            else:
                title_entry.set_text("")
                subtitle_entry.set_text("System Action")
                command_entry.set_text("")

        kind_row.connect("notify::selected", _on_kind_changed)
        shortcut_row.connect("notify::selected", lambda *_a: _apply_shortcut_sel())
        app_row.connect("notify::selected", lambda *_a: _apply_app_sel())

        def _on_create(_btn: Gtk.Button) -> None:
            title_val = title_entry.get_text().strip()
            cmd_val = command_entry.get_text().strip()
            if not title_val or not cmd_val:
                self._toast("Please enter both a control name and an action or command")
                return
            cid = self._draft.add_custom_control(
                title=title_val,
                subtitle=subtitle_entry.get_text().strip(),
                command=cmd_val,
                icon_name=selected_icon[0],
                kind=kind_state[0],
                wide=bool(wide_switch.get_active()),
            )
            self._selected_id = cid
            self._mark_dirty(True)
            self._rebuild_all()
            win.close()

        create_btn.connect("clicked", _on_create)
        tview.set_content(page)
        win.set_content(tview)
        win.present()
