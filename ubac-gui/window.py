"""Main Experience Module Dashboard Window built on Adw.OverlaySplitView.

Focused 4-tab Apple macOS Experience Controller for Ubuntu GNOME:
1. Appearance     : Hero Suite Card (Apply/Reapply/Remove), Mode and Accent,
                    Ubac Icon Pack, and Wallpaper Gallery (folder groups + slideshows)
2. Extensions     : Only the 10 Ubac-required GNOME extensions with Install/Enable,
                    native Preferences launcher, and authentic GSettings schema controls
3. Performance    : Ubac Balanced / Performance / Minimal hardware profiles, animations
                    toggle, and per-change undo log
4. Restore Points : Snapshots, key diffs, pin/unpin, one-click restore, .tar.zst export/import
"""

from __future__ import annotations

from pathlib import Path
import threading
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Adw, GLib, Gio, Gtk  # noqa: E402

from controller import UbacController  # noqa: E402
from errors import MissingDirectoryWarning, UbacError  # noqa: E402
from modules.backup import RestorePoint  # noqa: E402
from modules.extensions_manager import ExtensionSchemaKey, UbacExtensionState  # noqa: E402
from modules.icon_manager import PREVIEW_ICON_NAMES, IconThemeInfo  # noqa: E402
from modules.performance import PROFILES  # noqa: E402
from modules.wallpaper_manager import (  # noqa: E402
    PICTURE_OPTIONS,
    WallpaperGroup,
    WallpaperItem,
    path_to_file_uri,
)
from system.gsettings_ctl import (  # noqa: E402
    SCHEMA_INTERFACE,
    STANDARD_ACCENT_PALETTE,
)
from system.privileged import (  # noqa: E402
    install_system_asset_async,
    schedule_package_uninstall_async,
)
from system.session_ctl import request_session_logout  # noqa: E402
from system.sysinfo import probe_system  # noqa: E402
from theming import ACCENT_HEX_LOOKUP  # noqa: E402
from views.about_view import AboutModuleView  # noqa: E402
from views.fonts_view import FontsModuleView  # noqa: E402
from widgets.status_widgets import (  # noqa: E402
    AnimatedSidebarIcon,
    AnimatedUpwardArrowIcon,
    BlueCircleTickWidget,
    FrostedGlassBox,
    ModePreviewArtwork,
    make_sidebar_icon_badge,
)

NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("appearance", "Appearance", "applications-graphics-symbolic"),
    ("fonts", "Fonts & Emojis", "preferences-desktop-font-symbolic"),
    ("extensions", "Extensions", "application-x-addon-symbolic"),
    ("performance", "Performance", "preferences-system-symbolic"),
    ("restore", "Restore Points", "document-revert-symbolic"),
    ("about", "About", "help-about-symbolic"),
)

_EXT_CATEGORY_MAP: dict[str, str] = {
    "user-theme@gnome-shell-extensions.gcampax.github.com": "Appearance",
    "rounded-window-corners@fxgn": "Appearance",
    "grid-desktop@pelach.github.com": "Appearance",
    "ubuntu-dock@ubuntu.com": "Dock",
    "dash-to-dock@micxgx.gmail.com": "Dock",
    "arcmenu@arcmenu.com": "Dock",
    "blur-my-shell@aunetx": "Menu Bar",
    "global-menu@unmade.space": "Menu Bar",
    "kiwimenu@kemma": "Menu Bar",
    "just-perfection-desktop@just-perfection": "Menu Bar",
    "notification-banner-re-reloaded@chrhuang": "Menu Bar",
    "ubuntu-appindicators@ubuntu.com": "Menu Bar",
    "ripple@nick-redwill": "Effects",
    "compiz-alike-magic-lamp-effect@hermes83.github.com": "Effects",
    "gnome-clipboard@b00f.github.io": "Utilities",
    "emoji-copy@felipeftn": "Utilities",
}
_EXT_FILTER_CATEGORIES: tuple[str, ...] = (
    "All",
    "Appearance",
    "Dock",
    "Menu Bar",
    "Effects",
    "Utilities",
)


class UbacMainWindow(Adw.ApplicationWindow):
    """Native GTK4/libadwaita Ubac Experience Module Dashboard."""

    def __init__(
        self,
        app: Adw.Application,
        controller: UbacController,
        on_launch_wizard: Callable[[], None],
    ) -> None:
        super().__init__(
            application=app,
            title="Ubac",
            icon_name="ubac",
            default_width=1040,
            default_height=700,
            resizable=True,
        )
        self.set_size_request(420, 460)
        self._ctl = controller
        self._on_launch_wizard = on_launch_wizard
        self._reapply_callback: Callable[[], None] | None = None
        self._updating_controls = False
        self._active_section = "appearance"
        self._ext_filter = "All"
        self._hero_actions_expanded = False
        self._section_anim: Adw.TimedAnimation | None = None

        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))

        self._toast_overlay = Adw.ToastOverlay()
        self.set_content(self._toast_overlay)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._toast_overlay.set_child(outer)

        self._mismatch_banner = Adw.Banner(button_label="Re-apply", revealed=False)
        self._mismatch_banner.connect("button-clicked", self._on_banner_reapply)
        outer.append(self._mismatch_banner)

        self._split = Adw.OverlaySplitView(
            vexpand=True,
            min_sidebar_width=180,
            max_sidebar_width=250,
            sidebar_width_fraction=0.38,
            show_sidebar=True,
        )
        bp.add_setter(self._split, "collapsed", True)
        self.add_breakpoint(bp)
        outer.append(self._split)

        self._sidebar_icon_open = AnimatedSidebarIcon(sidebar_open=True, size=20)
        self._sidebar_btn_open = Gtk.Button(
            child=self._sidebar_icon_open,
            tooltip_text="Minimize Left Pane",
            css_classes=["flat"],
        )
        self._sidebar_btn_open.connect("clicked", lambda _b: self.toggle_sidebar())

        self._sidebar_icon_closed = AnimatedSidebarIcon(sidebar_open=False, size=20)
        self._sidebar_btn_closed = Gtk.Button(
            child=self._sidebar_icon_closed,
            tooltip_text="Show Left Pane",
            css_classes=["flat"],
            visible=False,
        )
        self._sidebar_btn_closed.connect("clicked", lambda _b: self.toggle_sidebar())

        self._split.set_sidebar(self._build_sidebar())
        self._content_toolbar = Adw.ToolbarView()
        self._content_header = Adw.HeaderBar()
        self._content_title = Adw.WindowTitle(title="Appearance")
        self._content_header.set_title_widget(self._content_title)
        self._content_header.pack_start(self._sidebar_btn_closed)
        self._header_actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._content_header.pack_end(self._header_actions_box)
        self._content_toolbar.add_top_bar(self._content_header)

        self._split.set_content(self._content_toolbar)
        self._split.connect("notify::show-sidebar", self._on_split_state_changed)
        self._split.connect("notify::collapsed", self._on_split_state_changed)

        self._install_window_actions()
        self._sync_watcher_preference()
        self._sync_sidebar_toggle_buttons(animate=False)

        style_mgr = Adw.StyleManager.get_default()
        self._apply_window_theme_classes(style_mgr)
        style_mgr.connect("notify::dark", lambda mgr, _p: self._apply_window_theme_classes(mgr))

        self.switch_section("appearance")

    def _apply_window_theme_classes(self, mgr: Adw.StyleManager) -> None:
        if mgr.get_dark():
            self.add_css_class("ubac-theme-dark")
            self.remove_css_class("ubac-theme-light")
        else:
            self.add_css_class("ubac-theme-light")
            self.remove_css_class("ubac-theme-dark")

    @property
    def sidebar_visible(self) -> bool:
        return bool(self._split.get_show_sidebar())

    def toggle_sidebar(self) -> None:
        self._split.set_show_sidebar(not self._split.get_show_sidebar())
        self._sync_sidebar_toggle_buttons(animate=True)

    def _on_split_state_changed(self, *_args: object) -> None:
        self._sync_sidebar_toggle_buttons(animate=True)

    def _sync_sidebar_toggle_buttons(self, animate: bool = True) -> None:
        is_open = bool(self._split.get_show_sidebar())
        self._sidebar_btn_open.set_visible(is_open)
        self._sidebar_btn_closed.set_visible(not is_open)
        self._sidebar_icon_open.set_sidebar_open(is_open, animate=animate)
        self._sidebar_icon_closed.set_sidebar_open(is_open, animate=animate)

    # ------------------------------------------------------------------
    # Sidebar & Window Actions
    # ------------------------------------------------------------------
    def _install_window_actions(self) -> None:
        actions: list[tuple[str, Callable[[], None]]] = [
            ("preferences", self._open_preferences_dialog),
            ("rerun-wizard", self._on_launch_wizard),
            ("refresh", lambda: self.switch_section(self._active_section)),
            ("about", lambda: self.switch_section("about")),
        ]
        for idx, (slug, _lbl, _ic) in enumerate(NAV_ITEMS, start=1):
            actions.append((f"nav-{idx}", lambda s=slug: self.switch_section(s)))
            app = self.get_application()
            if app is not None:
                app.set_accels_for_action(f"win.nav-{idx}", [f"<Primary>{idx}"])
        for name, cb in actions:
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda _a, _p, fn=cb: fn())
            self.add_action(act)

    def _build_sidebar(self) -> Gtk.Widget:
        tb = Adw.ToolbarView()
        hb = Adw.HeaderBar()
        hb.pack_start(self._sidebar_btn_open)
        hb.set_title_widget(Gtk.Label(label="Ubac", css_classes=["ubac-sidebar-header"]))

        menu = Gio.Menu()
        menu.append("Refresh from GNOME Settings", "win.refresh")
        menu.append("Re-run Setup Wizard...", "win.rerun-wizard")
        menu.append("Preferences...", "win.preferences")
        menu.append("About Ubac", "win.about")

        menu_btn = Gtk.MenuButton(
            icon_name="open-menu-symbolic",
            menu_model=menu,
            tooltip_text="Menu",
        )
        hb.pack_end(menu_btn)
        tb.add_top_bar(hb)

        sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, vexpand=True)
        self._sidebar_search = Gtk.SearchEntry(
            placeholder_text="Search",
            margin_start=10,
            margin_end=10,
            margin_top=2,
            margin_bottom=2,
            css_classes=["ubac-sidebar-search"],
        )
        sidebar_box.append(self._sidebar_search)

        self._nav_list = Gtk.ListBox(
            selection_mode=Gtk.SelectionMode.SINGLE,
            css_classes=["navigation-sidebar"],
        )
        for slug, label, icon_name in NAV_ITEMS:
            row = Gtk.ListBoxRow()
            row._ubac_slug = slug  # type: ignore[attr-defined]
            row._ubac_label = label.lower()  # type: ignore[attr-defined]
            hbox = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL,
                spacing=11,
                margin_top=6,
                margin_bottom=6,
                margin_start=8,
                margin_end=8,
            )
            hbox.append(make_sidebar_icon_badge(slug, icon_name))
            hbox.append(
                Gtk.Label(
                    label=label,
                    xalign=0.0,
                    halign=Gtk.Align.START,
                    hexpand=True,
                )
            )
            row.set_child(hbox)
            self._nav_list.append(row)

        self._nav_list.set_filter_func(
            lambda r: (
                not self._sidebar_search.get_text().strip()
                or self._sidebar_search.get_text().strip().lower() in getattr(r, "_ubac_label", "")
            )
        )
        self._sidebar_search.connect("search-changed", lambda _e: self._nav_list.invalidate_filter())

        self._nav_list.connect("row-selected", self._on_nav_row_selected)
        first_row = self._nav_list.get_row_at_index(0)
        if first_row is not None:
            self._nav_list.select_row(first_row)

        scroller = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            vexpand=True,
            child=self._nav_list,
        )
        sidebar_box.append(scroller)
        tb.set_content(sidebar_box)

        sidebar_footer = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            css_classes=["ubac-sidebar-footer"],
        )
        sys_rep = probe_system(self._ctl.dbus)
        sess_lbl = sys_rep.session_type.capitalize() if sys_rep.session_type != "unknown" else "Linux"
        sidebar_footer.append(
            Gtk.Label(
                label=f"Ubac 1.0 · GNOME {sys_rep.gnome_version} · {sess_lbl}",
                xalign=0,
                hexpand=True,
                ellipsize=3,
                css_classes=["caption", "dim-label"],
            )
        )
        tb.add_bottom_bar(sidebar_footer)
        return tb

    def _on_nav_row_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row is None:
            return
        slug = getattr(row, "_ubac_slug", "appearance")
        if slug != self._active_section:
            self.switch_section(slug)
        if self._split.get_collapsed():
            self._split.set_show_sidebar(False)

    def _clear_header_actions(self) -> None:
        while child := self._header_actions_box.get_first_child():
            self._header_actions_box.remove(child)

    def switch_section(self, slug: str) -> None:
        """Tear down previous view and mount the requested module."""
        self._active_section = slug
        for idx, (nav_slug, _lbl, _ic) in enumerate(NAV_ITEMS):
            if nav_slug == slug:
                row = self._nav_list.get_row_at_index(idx)
                if row is not None and self._nav_list.get_selected_row() is not row:
                    self._nav_list.select_row(row)
                break
        self._clear_header_actions()
        self._content_toolbar.set_content(None)

        builders: dict[str, tuple[str, Callable[[], Gtk.Widget]]] = {
            "appearance": ("Appearance", self._build_appearance_view),
            "fonts": ("Fonts & Emojis", self._build_fonts_view),
            "extensions": ("Extensions", self._build_extensions_view),
            "performance": ("Performance", self._build_performance_view),
            "restore": ("Restore Points", self._build_restore_view),
            "about": ("About", self._build_about_view),
        }
        title, builder = builders.get(slug, builders["appearance"])
        self._content_title.set_title(title)
        mounted = builder()
        self._content_toolbar.set_content(mounted)
        if self._section_anim is not None:
            self._section_anim.skip()
            self._section_anim = None
        if self._ctl.theming.animations_enabled():
            mounted.set_opacity(0.0)
            target = Adw.CallbackAnimationTarget.new(lambda v: mounted.set_opacity(v))
            anim = Adw.TimedAnimation.new(mounted, 0.0, 1.0, 170, target)
            anim.set_easing(Adw.Easing.EASE_OUT_CUBIC)
            self._section_anim = anim
            anim.play()
        else:
            mounted.set_opacity(1.0)

    # ------------------------------------------------------------------
    # Toast, Mismatch Banner, and Watcher Helpers
    # ------------------------------------------------------------------
    def _toast(self, message: str, timeout: int = 3) -> None:
        toast = Adw.Toast.new(message)
        toast.set_timeout(timeout)
        self._toast_overlay.add_toast(toast)

    def _check_warnings_and_mismatch(
        self,
        warnings: list[str],
        reapply_fn: Callable[[], None] | None = None,
    ) -> None:
        mismatch_msgs = [w for w in warnings if "Read-back mismatch" in w]
        if mismatch_msgs:
            self._reapply_callback = reapply_fn
            self._mismatch_banner.set_title(mismatch_msgs[0])
            self._mismatch_banner.set_revealed(True)
        else:
            self._mismatch_banner.set_revealed(False)

        for w in warnings:
            if "Read-back mismatch" not in w:
                self._toast(w, timeout=5)

    def _on_banner_reapply(self, _banner: Adw.Banner) -> None:
        self._mismatch_banner.set_revealed(False)
        if self._reapply_callback is not None:
            self._reapply_callback()

    def _sync_watcher_preference(self) -> None:
        prefs = self._ctl.prefs_store.load()
        if prefs.watch_external_changes:
            self._ctl.gsettings.set_watch_enabled(
                True,
                lambda _schema, _key: GLib.idle_add(self._on_external_gsettings_changed),
            )
        else:
            self._ctl.gsettings.set_watch_enabled(False)

    def _on_external_gsettings_changed(self) -> bool:
        if not self._updating_controls:
            self.switch_section(self._active_section)
        return GLib.SOURCE_REMOVE

    # ==================================================================
    # 1. Appearance Module (Glass Hero Tile + Theme Mode + Icons + Wallpapers)
    # ==================================================================
    def _build_appearance_view(self) -> Gtk.Widget:
        live = self._ctl.gsettings.snapshot_live_appearance()
        suite_status = self._ctl.get_suite_modification_status()
        page = Adw.PreferencesPage()

        # Pure Frosty Glass Hero Tile with Live 2-Color Gradient & Corner Upward Arrow Reveal
        hero_group = Adw.PreferencesGroup()
        self.hero_tile = FrostedGlassBox(
            self._ctl.theming,
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=24,
        )
        self.hero_backdrop = self.hero_tile

        left_col = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            hexpand=True,
            valign=Gtk.Align.START,
            margin_top=20,
            margin_bottom=20,
            margin_start=24,
        )
        left_col.append(
            Gtk.Label(
                label="macOS Desktop",
                xalign=0,
                css_classes=["ubac-suite-title"],
            )
        )
        checklist = Gtk.Grid(
            column_spacing=22,
            row_spacing=6,
            valign=Gtk.Align.CENTER,
            margin_top=2,
            margin_start=2,
        )
        for idx, mod in enumerate(suite_status.items):
            mrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            mrow.append(BlueCircleTickWidget(size=18, checked=mod.applied))
            mrow.append(
                Gtk.Label(
                    label=mod.label,
                    xalign=0,
                    css_classes=["ubac-checklist-label"],
                )
            )
            checklist.attach(mrow, idx % 2, idx // 2, 1, 1)
        left_col.append(checklist)
        self.hero_tile.append(left_col)

        right_col = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            halign=Gtk.Align.END,
            valign=Gtk.Align.FILL,
            margin_top=20,
            margin_bottom=20,
            margin_end=24,
        )
        status_pill = Gtk.Label(
            label="Applied" if suite_status.core_applied else "Ready",
            halign=Gtk.Align.END,
            valign=Gtk.Align.START,
            css_classes=["ubac-glass-pill"],
        )
        right_col.append(status_pill)

        right_col.append(Gtk.Box(vexpand=True))

        self.hero_actions_revealer = Gtk.Revealer(
            transition_type=Gtk.RevealerTransitionType.SLIDE_UP,
            transition_duration=240,
            reveal_child=self._hero_actions_expanded,
            halign=Gtk.Align.END,
            valign=Gtk.Align.END,
        )
        action_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            halign=Gtk.Align.END,
            margin_bottom=4,
        )
        self.hero_apply_button = Gtk.Button(
            label="Reapply" if suite_status.core_applied else "Apply",
            width_request=116,
            css_classes=["ubac-glass-btn"],
        )
        self.hero_apply_button.connect("clicked", lambda _b: self._apply_full_suite_action())
        action_box.append(self.hero_apply_button)

        self.hero_remove_button = Gtk.Button(
            label="Remove",
            width_request=116,
            css_classes=["ubac-glass-btn"],
            tooltip_text="Restore Ubuntu defaults, uninstall Ubac, and log out",
        )
        self.hero_remove_button.connect("clicked", lambda _b: self._confirm_remove_ubac())
        action_box.append(self.hero_remove_button)
        self.hero_actions_revealer.set_child(action_box)
        right_col.append(self.hero_actions_revealer)

        self.hero_more_arrow = AnimatedUpwardArrowIcon(
            expanded=self._hero_actions_expanded,
            size=18,
        )
        self.hero_more_button = Gtk.Button(
            child=self.hero_more_arrow,
            halign=Gtk.Align.END,
            valign=Gtk.Align.END,
            css_classes=["ubac-glass-btn", "ubac-glass-corner-btn"],
            tooltip_text="Hide actions" if self._hero_actions_expanded else "Show actions",
        )
        self.hero_more_button.update_property(
            [Gtk.AccessibleProperty.LABEL],
            ["Toggle Ubac actions"],
        )
        self.hero_more_button.connect("clicked", lambda _b: self._toggle_hero_actions())
        right_col.append(self.hero_more_button)

        self.hero_tile.append(right_col)

        hero_group.add(self.hero_tile)
        page.add(hero_group)

        # macOS System Settings Grouped Appearance Card (Auto/Light/Dark + Accent Color + Icon Style)
        mode_group = Adw.PreferencesGroup(title="Appearance")
        accent_hex = ACCENT_HEX_LOOKUP.get(live["accent_color"], "#007aff")

        appearance_row_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=12,
            margin_top=10,
            margin_bottom=10,
            margin_start=14,
            margin_end=14,
        )
        appearance_row_box.append(
            Gtk.Label(
                label="Appearance",
                xalign=0,
                hexpand=True,
                valign=Gtk.Align.CENTER,
                css_classes=["heading"],
            )
        )
        mode_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, valign=Gtk.Align.CENTER)
        for val, lbl in (
            ("default", "Auto"),
            ("prefer-light", "Light"),
            ("prefer-dark", "Dark"),
        ):
            is_sel = live["color_scheme"] == val
            card_btn = Gtk.Button(
                css_classes=["ubac-mode-card", "ubac-mode-card-active"] if is_sel else ["ubac-mode-card"],
                tooltip_text=f"Switch appearance to {lbl}",
            )
            cbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, halign=Gtk.Align.CENTER)
            cbox.append(ModePreviewArtwork(val, accent_hex=accent_hex, width=74, height=48))
            cbox.append(Gtk.Label(label=lbl, css_classes=["ubac-mode-caption"]))
            card_btn.set_child(cbox)
            card_btn.update_property([Gtk.AccessibleProperty.LABEL], [f"{lbl} appearance mode"])
            card_btn.connect("clicked", lambda _b, s=val: self._apply_color_scheme_action(s))
            mode_strip.append(card_btn)
        appearance_row_box.append(mode_strip)
        mode_group.add(Adw.PreferencesRow(activatable=False, child=appearance_row_box))

        accent_container = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=12,
            margin_top=10,
            margin_bottom=10,
            margin_start=14,
            margin_end=14,
        )
        accent_container.append(
            Gtk.Label(
                label="Accent color",
                xalign=0,
                hexpand=True,
                valign=Gtk.Align.CENTER,
                css_classes=["heading"],
            )
        )

        swatch_flow = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
            valign=Gtk.Align.CENTER,
            halign=Gtk.Align.END,
        )
        allowed_accents = set(self._ctl.gsettings.supported_accent_colors())
        first_sw: Gtk.ToggleButton | None = None
        for slug, title, _hex in STANDARD_ACCENT_PALETTE:
            if allowed_accents and slug not in allowed_accents:
                continue
            sw = Gtk.ToggleButton(
                tooltip_text=title,
                css_classes=["flat", "circular", "ubac-swatch-btn"],
            )
            dot = Gtk.Box(
                halign=Gtk.Align.CENTER,
                valign=Gtk.Align.CENTER,
                css_classes=["ubac-swatch-dot", f"ubac-swatch-{slug}"],
            )
            chk = Gtk.Image.new_from_icon_name("object-select-symbolic")
            chk.set_pixel_size(12)
            chk.set_hexpand(True)
            chk.set_vexpand(True)
            chk.set_visible(live["accent_color"] == slug)
            dot.append(chk)
            sw.set_child(dot)
            sw.update_property([Gtk.AccessibleProperty.LABEL], [f"{title} accent color"])
            if first_sw is not None:
                sw.set_group(first_sw)
            else:
                first_sw = sw
            sw.set_active(live["accent_color"] == slug)

            def _on_sw(b: Gtk.ToggleButton, s: str = slug, icon: Gtk.Image = chk) -> None:
                icon.set_visible(b.get_active())
                if not b.get_active() or self._updating_controls:
                    return
                self._apply_accent_action(s)

            sw.connect("toggled", _on_sw)
            swatch_flow.append(sw)
        accent_container.append(swatch_flow)
        mode_group.add(Adw.PreferencesRow(activatable=False, child=accent_container))

        # Icons Style Row inside Appearance Group (Compact Tiles + Restore button)
        icons_row_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=12,
            margin_top=10,
            margin_bottom=10,
            margin_start=14,
            margin_end=14,
        )
        icons_lbl_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        icons_lbl_col.append(Gtk.Label(label="Icon style", xalign=0, css_classes=["heading"]))
        prev_icon_rp = self._ctl.backup.get_previous_icon_restore_point()
        if prev_icon_rp is not None:
            prev_name = prev_icon_rp.icon_state.get("previous_icon_theme", "previous")
            restore_btn = Gtk.Button(
                label="Restore Previous",
                tooltip_text=f"Restore '{prev_name}' icons",
                halign=Gtk.Align.START,
                css_classes=self._ctl.theming.button_classes("flat"),
            )
            restore_btn.connect(
                "clicked",
                lambda _b, pid=prev_icon_rp.id: self._restore_point_action(pid),
            )
            icons_lbl_col.append(restore_btn)
        icons_row_box.append(icons_lbl_col)

        icon_tiles_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, valign=Gtk.Align.CENTER)
        for pack in self._ctl.icons.list_ubac_icon_packs():
            is_pack_active = live["icon_theme"] == pack.internal_name
            is_dark_pack = pack.internal_name.endswith("Dark")
            pack_label = "Dark" if is_dark_pack else (
                "Light" if pack.internal_name.endswith("Light") else pack.internal_name
            )
            tile_btn = Gtk.Button(
                tooltip_text=f"Apply {pack.internal_name} icons",
                css_classes=["ubac-mode-card", "ubac-mode-card-active"] if is_pack_active else ["ubac-mode-card"],
            )
            tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, halign=Gtk.Align.CENTER)
            tray = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL,
                spacing=6,
                halign=Gtk.Align.CENTER,
                css_classes=["ubac-icon-shelf-dark" if is_dark_pack else "ubac-icon-shelf-light"],
            )
            previews = self._ctl.icons.resolve_preview_icons(pack)
            for ic_key in PREVIEW_ICON_NAMES[:2]:
                fpath = previews.get(ic_key)
                img = Gtk.Image.new_from_file(str(fpath)) if (fpath and fpath.is_file()) else Gtk.Image.new_from_icon_name(ic_key)
                img.set_pixel_size(22)
                img.set_valign(Gtk.Align.CENTER)
                tray.append(img)
            tbox.append(tray)
            tbox.append(Gtk.Label(label=pack_label, css_classes=["ubac-mode-caption"]))
            tile_btn.set_child(tbox)
            tile_btn.connect("clicked", lambda _b, item=pack: self._apply_icon_action(item))
            icon_tiles_box.append(tile_btn)
        icons_row_box.append(icon_tiles_box)
        mode_group.add(Adw.PreferencesRow(activatable=False, child=icons_row_box))
        page.add(mode_group)

        # Wallpapers Section (macOS System Settings Style: Top Preview + Quick Grid + Show All)
        all_wps = self._ctl.wallpapers.list_wallpapers()
        wp_group = Adw.PreferencesGroup(title="Wallpaper")
        show_all_btn = Gtk.Button(
            label=f"Show All ({len(all_wps)})",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("flat"),
        )
        show_all_btn.connect("clicked", lambda _b: self._open_wallpaper_selector_dialog())
        wp_group.set_header_suffix(show_all_btn)

        active_slideshow = self._ctl.wallpapers.get_active_slideshow_folder()
        active_wp = self._ctl.wallpapers.find_active_wallpaper()
        cur_light, _cur_dark = self._ctl.wallpapers.get_current_uris()
        if active_slideshow:
            wp_title = f"Slideshow: {active_slideshow}"
            wp_sub = "Rotating automatically from folder"
        elif active_wp is not None:
            wp_title = active_wp.title
            wp_sub = "Paired Light & Dark" if active_wp.is_paired else "Desktop background"
        else:
            wp_title = Path(cur_light.replace("file://", "")).name or "Default"
            wp_sub = "Desktop background"

        wp_hero_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=14,
            margin_top=12,
            margin_bottom=12,
            margin_start=14,
            margin_end=14,
        )
        thumb_pic = Gtk.Picture(
            content_fit=Gtk.ContentFit.COVER,
            overflow=Gtk.Overflow.HIDDEN,
            valign=Gtk.Align.CENTER,
        )
        thumb_pic.set_size_request(132, 82)
        thumb_pic.add_css_class("ubac-wallpaper-thumb")
        if active_wp is not None:
            self._ctl.wallpapers.get_or_create_thumbnail_async(
                active_wp.light_path,
                lambda p, target=thumb_pic: target.set_filename(str(p)) if p else None,
                width=220,
                height=136,
            )
        wp_hero_row.append(thumb_pic)

        wp_info_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True, valign=Gtk.Align.CENTER)
        wp_info_col.append(Gtk.Label(label=wp_title, xalign=0, css_classes=["heading"]))
        wp_info_col.append(Gtk.Label(label=wp_sub, xalign=0, css_classes=["caption", "dim-label"]))

        wp_ctrl_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, margin_top=4)
        cur_opt = self._ctl.wallpapers.get_picture_options()
        opt_dd = Gtk.DropDown(model=Gtk.StringList.new(list(PICTURE_OPTIONS)), valign=Gtk.Align.CENTER)
        if cur_opt in PICTURE_OPTIONS:
            opt_dd.set_selected(PICTURE_OPTIONS.index(cur_opt))

        def _on_pic_opt(dd: Gtk.DropDown, _pspec: object) -> None:
            idx = dd.get_selected()
            if 0 <= idx < len(PICTURE_OPTIONS):
                wr = self._ctl.wallpapers.set_picture_options(PICTURE_OPTIONS[idx])
                self._check_warnings_and_mismatch([wr.warning] if not wr.matched else [])
                self._toast(f"Fill style set to {wr.actual}")

        opt_dd.connect("notify::selected", _on_pic_opt)
        wp_ctrl_bar.append(opt_dd)

        add_photo_btn = Gtk.Button(
            label="Add Photo...",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        add_photo_btn.connect("clicked", lambda _b: self._add_wallpaper_dialog())
        wp_ctrl_bar.append(add_photo_btn)

        gallery_btn = Gtk.Button(
            label="Gallery...",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )
        gallery_btn.connect("clicked", lambda _b: self._open_wallpaper_selector_dialog())
        wp_ctrl_bar.append(gallery_btn)
        wp_info_col.append(wp_ctrl_bar)
        wp_hero_row.append(wp_info_col)
        wp_group.add(Adw.PreferencesRow(activatable=False, child=wp_hero_row))

        # Quick Wallpaper Strip (matching Screenshot 2 horizontal row)
        if all_wps:
            strip_box = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL,
                spacing=10,
                homogeneous=True,
                margin_top=6,
                margin_bottom=12,
                margin_start=14,
                margin_end=14,
            )
            add_tile = Gtk.Button(
                css_classes=["ubac-wallpaper-quick-tile", "ubac-wallpaper-add-tile"],
                tooltip_text="Add a wallpaper image",
            )
            add_inner = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL,
                spacing=4,
                halign=Gtk.Align.CENTER,
                valign=Gtk.Align.CENTER,
            )
            add_inner.append(Gtk.Image.new_from_icon_name("list-add-symbolic"))
            add_inner.append(Gtk.Label(label="Add Photo...", css_classes=["caption"]))
            add_tile.set_child(add_inner)
            add_tile.connect("clicked", lambda _b: self._add_wallpaper_dialog())
            strip_box.append(add_tile)

            for witem in all_wps[:3]:
                is_cur_wp = active_wp is not None and active_wp.id == witem.id
                qbtn = Gtk.Button(
                    css_classes=(
                        ["ubac-wallpaper-quick-tile", "ubac-wallpaper-quick-tile-active"]
                        if is_cur_wp
                        else ["ubac-wallpaper-quick-tile"]
                    ),
                    tooltip_text=witem.title,
                )
                qbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                qpic = Gtk.Picture(
                    content_fit=Gtk.ContentFit.COVER,
                    overflow=Gtk.Overflow.HIDDEN,
                    hexpand=True,
                )
                qpic.set_size_request(96, 54)
                qpic.add_css_class("ubac-wallpaper-thumb")
                self._ctl.wallpapers.get_or_create_thumbnail_async(
                    witem.light_path,
                    lambda p, target=qpic: target.set_filename(str(p)) if p else None,
                    width=180,
                    height=104,
                )
                qbox.append(qpic)
                qbox.append(
                    Gtk.Label(
                        label=witem.title,
                        ellipsize=3,
                        xalign=0.5,
                        css_classes=["caption"],
                    )
                )
                qbtn.set_child(qbox)
                qbtn.connect("clicked", lambda _b, item=witem: self._apply_wallpaper_action(item))
                strip_box.append(qbtn)
            wp_group.add(Adw.PreferencesRow(activatable=False, child=strip_box))

        page.add(wp_group)
        return page

    def _toggle_hero_actions(self) -> None:
        self._hero_actions_expanded = not self._hero_actions_expanded
        self.hero_actions_revealer.set_reveal_child(self._hero_actions_expanded)
        self.hero_more_arrow.set_expanded(self._hero_actions_expanded, animate=True)
        self.hero_more_button.set_tooltip_text(
            "Hide actions" if self._hero_actions_expanded else "Show actions"
        )

    def _apply_full_suite_action(self) -> None:
        was_first_time = self._ctl.prefs_store.get_onboarding_stage() == "wizard"
        try:
            res = self._ctl.apply_full_ubac_suite()
            self._check_warnings_and_mismatch(res.warnings, reapply_fn=self._apply_full_suite_action)
            if was_first_time:
                self._toast("First-time Ubac setup complete. Logging out...")
                app = self.get_application()
                if app is not None and hasattr(app, "_logout_after_first_apply"):
                    app._logout_after_first_apply(None)  # type: ignore[attr-defined]
                    self.close()
                else:
                    request_session_logout(delay_ms=350)
                return
            self._toast("Ubac macOS experience applied and synchronized")
            self.switch_section("appearance")
        except UbacError as exc:
            self._toast(str(exc), timeout=5)

    def _confirm_remove_ubac(self) -> None:
        heading = "Remove Ubac and Restore Default Ubuntu?"
        body = (
            "This will reset your GTK theme, icons, cursor, dock, extensions, and wallpaper back to "
            "default Ubuntu settings, uninstall the Ubac package and user configuration, and log out automatically."
        )
        if hasattr(Adw, "AlertDialog"):
            dlg = Adw.AlertDialog.new(heading, body)
            dlg.add_response("cancel", "Cancel")
            dlg.add_response("remove", "Remove Ubac")
            dlg.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
            dlg.connect(
                "response",
                lambda _d, resp: self._execute_remove_ubac() if resp == "remove" else None,
            )
            dlg.present(self)
        else:
            md = Adw.MessageDialog.new(self, heading, body)
            md.add_response("cancel", "Cancel")
            md.add_response("remove", "Remove Ubac")
            md.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
            md.connect(
                "response",
                lambda _d, resp: self._execute_remove_ubac() if resp == "remove" else None,
            )
            md.present()

    def _execute_remove_ubac(self) -> None:
        self._toast("Authorizing full Ubac removal...")

        def _after_auth(ok: bool, msg: str) -> None:
            if not ok:
                self._toast(msg, timeout=5)
                return
            self._ctl.reset_to_ubuntu_defaults()
            self.close()
            request_session_logout(delay_ms=250)

        schedule_package_uninstall_async(_after_auth)

    def _save_pref(self, attr: str, value: object) -> None:
        p = self._ctl.prefs_store.load()
        setattr(p, attr, value)
        self._ctl.prefs_store.save(p)

    def _open_wallpaper_selector_dialog(self) -> None:
        """Open two-level Wallpaper Gallery (Folder Groups -> Opened Wallpaper Folder)."""
        win = Adw.Window(
            transient_for=self,
            modal=True,
            title="Wallpaper Gallery",
            default_width=780,
            default_height=580,
        )
        win.set_size_request(420, 440)
        nav = Adw.NavigationView()
        win.set_content(nav)

        def _refresh_root() -> None:
            new_root = _build_groups_page()
            nav.replace([new_root])

        def _build_groups_page() -> Adw.NavigationPage:
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()

            add_group_btn = Gtk.Button(
                label="Add Folder",
                css_classes=self._ctl.theming.button_classes("secondary"),
            )
            add_group_btn.connect(
                "clicked",
                lambda _b: self._pick_wallpaper_group_folder(
                    parent=win,
                    on_added=lambda grp: (_refresh_root(), _open_group(grp)),
                ),
            )
            hb.pack_start(add_group_btn)

            add_repo_btn = Gtk.Button(
                label="Add Repo",
                css_classes=self._ctl.theming.button_classes("primary"),
            )
            add_repo_btn.connect(
                "clicked",
                lambda _b: self._prompt_add_repo_dialog(
                    parent=win,
                    on_fetched=lambda _grps: _refresh_root(),
                ),
            )
            hb.pack_end(add_repo_btn)
            tb.add_top_bar(hb)

            scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
            flow = Gtk.FlowBox(
                selection_mode=Gtk.SelectionMode.NONE,
                homogeneous=True,
                valign=Gtk.Align.START,
                max_children_per_line=2,
                min_children_per_line=1,
                column_spacing=14,
                row_spacing=14,
                margin_top=16,
                margin_bottom=20,
                margin_start=16,
                margin_end=16,
            )
            scroller.set_child(flow)
            tb.set_content(scroller)

            groups = self._ctl.wallpapers.list_wallpaper_groups()
            active_slideshow = self._ctl.wallpapers.get_active_slideshow_folder()
            for grp in groups:
                flow.append(
                    self._create_wallpaper_group_card(
                        grp,
                        is_slideshow=(active_slideshow == grp.folder_name),
                        on_open=lambda g=grp: _open_group(g),
                    )
                )

            page = Adw.NavigationPage.new(tb, "Wallpaper Gallery")
            page.set_tag("gallery-groups")
            return page

        def _open_group(group: WallpaperGroup) -> None:
            # Re-fetch group list so fresh folder changes are reflected cleanly
            fresh = next(
                (g for g in self._ctl.wallpapers.list_wallpaper_groups() if g.folder_name == group.folder_name),
                group,
            )
            nav.push(_build_folder_page(fresh))

        def _build_folder_page(group: WallpaperGroup) -> Adw.NavigationPage:
            tb = Adw.ToolbarView()
            hb = Adw.HeaderBar()

            # Credits button is shown ONLY inside an opened wallpaper folder
            credits_btn = Gtk.Button(
                label="Credits",
                css_classes=self._ctl.theming.button_classes("secondary"),
                tooltip_text=f"View credits for {group.folder_name}",
            )
            credits_btn.connect("clicked", lambda _b, g=group: self._show_folder_credits_dialog(g))
            hb.pack_end(credits_btn)

            active_slideshow = self._ctl.wallpapers.get_active_slideshow_folder()
            is_slideshow = active_slideshow == group.folder_name

            apply_all_btn = Gtk.Button(
                label="Slideshow Active" if is_slideshow else "Apply All",
                sensitive=not is_slideshow,
                css_classes=self._ctl.theming.button_classes("secondary" if is_slideshow else "primary"),
                tooltip_text="Automatically rotate all wallpapers in this folder as a GNOME slideshow",
            )

            def _on_apply_all(_b: Gtk.Button) -> None:
                try:
                    res = self._ctl.wallpapers.apply_group_slideshow(group)
                    self._check_warnings_and_mismatch(res.warnings)
                    self._toast(f"Slideshow enabled for '{group.folder_name}'")
                    self.switch_section("appearance")
                    win.close()
                except UbacError as exc:
                    self._toast(str(exc), timeout=5)

            apply_all_btn.connect("clicked", _on_apply_all)
            hb.pack_end(apply_all_btn)
            tb.add_top_bar(hb)

            scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
            flow = Gtk.FlowBox(
                selection_mode=Gtk.SelectionMode.NONE,
                homogeneous=True,
                valign=Gtk.Align.START,
                max_children_per_line=2,
                min_children_per_line=1,
                column_spacing=14,
                row_spacing=14,
                margin_top=16,
                margin_bottom=20,
                margin_start=16,
                margin_end=16,
            )
            scroller.set_child(flow)
            tb.set_content(scroller)

            cur_light, cur_dark = self._ctl.wallpapers.get_current_uris()
            for wp in group.items:
                l_uri = path_to_file_uri(wp.light_path)
                d_uri = path_to_file_uri(wp.effective_dark_path)
                is_active = cur_light == l_uri and cur_dark == d_uri
                flow.append(self._create_wallpaper_card(wp, is_active, on_applied=win.close))

            page = Adw.NavigationPage.new(tb, group.folder_name)
            page.set_tag(f"folder-{group.folder_name}")
            return page

        nav.push(_build_groups_page())
        win.present()

    def _create_wallpaper_group_card(
        self,
        group: WallpaperGroup,
        is_slideshow: bool,
        on_open: Callable[[], None],
    ) -> Gtk.Widget:
        card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            css_classes=(
                ["ubac-gallery-card", "ubac-gallery-card-active"]
                if is_slideshow
                else ["ubac-gallery-card"]
            ),
        )
        cover_item = group.items[0]
        pic = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, overflow=Gtk.Overflow.HIDDEN)
        pic.set_size_request(-1, 126)
        pic.add_css_class("ubac-wallpaper-thumb")
        card.append(pic)
        self._ctl.wallpapers.get_or_create_thumbnail_async(
            cover_item.light_path,
            lambda path, target=pic: target.set_filename(str(path)) if path else None,
            width=360,
            height=202,
        )

        meta_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, valign=Gtk.Align.CENTER)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title_box.append(
            Gtk.Label(
                label=group.folder_name,
                xalign=0,
                hexpand=True,
                ellipsize=3,
                max_width_chars=24,
                css_classes=self._ctl.theming.label_classes("card_title"),
            )
        )
        cnt = len(group.items)
        title_box.append(
            Gtk.Label(
                label=f"{cnt} wallpaper{'s' if cnt != 1 else ''}",
                xalign=0,
                css_classes=self._ctl.theming.label_classes("card_subtitle"),
            )
        )
        meta_box.append(title_box)

        if is_slideshow:
            meta_box.append(
                Gtk.Label(
                    label="Slideshow",
                    valign=Gtk.Align.CENTER,
                    css_classes=[*self._ctl.theming.label_classes("badge"), "ubac-pill-blue"],
                )
            )

        open_btn = Gtk.Button(
            label="Open",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("primary"),
        )
        open_btn.connect("clicked", lambda _b: on_open())
        meta_box.append(open_btn)
        card.append(meta_box)
        return card

    def _create_wallpaper_card(
        self,
        item: WallpaperItem,
        is_active: bool,
        on_applied: Callable[[], None] | None = None,
    ) -> Gtk.Widget:
        card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            css_classes=(
                ["ubac-gallery-card", "ubac-gallery-card-active"]
                if is_active
                else ["ubac-gallery-card"]
            ),
        )

        thumb_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, homogeneous=True)
        p_light = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, overflow=Gtk.Overflow.HIDDEN)
        p_light.set_size_request(-1, 118)
        p_light.add_css_class("ubac-wallpaper-thumb")
        thumb_row.append(p_light)
        self._ctl.wallpapers.get_or_create_thumbnail_async(
            item.light_path,
            lambda path, pic=p_light: pic.set_filename(str(path)) if path else None,
            width=320,
            height=180,
        )

        if item.is_paired and item.dark_path is not None:
            p_dark = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, overflow=Gtk.Overflow.HIDDEN)
            p_dark.set_size_request(-1, 118)
            p_dark.add_css_class("ubac-wallpaper-thumb")
            thumb_row.append(p_dark)
            self._ctl.wallpapers.get_or_create_thumbnail_async(
                item.dark_path,
                lambda path, pic=p_dark: pic.set_filename(str(path)) if path else None,
                width=320,
                height=180,
            )
        card.append(thumb_row)

        meta_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, valign=Gtk.Align.CENTER)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title_box.append(
            Gtk.Label(
                label=item.title,
                xalign=0,
                hexpand=True,
                ellipsize=3,
                max_width_chars=24,
                css_classes=self._ctl.theming.label_classes("card_title"),
            )
        )
        if item.is_paired:
            title_box.append(
                Gtk.Label(
                    label="Dynamic",
                    xalign=0,
                    css_classes=self._ctl.theming.label_classes("card_subtitle"),
                )
            )
        meta_box.append(title_box)

        set_btn = Gtk.Button(
            label="Applied" if is_active else "Apply",
            sensitive=not is_active,
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary" if is_active else "primary"),
        )
        set_btn.connect(
            "clicked",
            lambda _b, wp=item: (self._apply_wallpaper_action(wp), on_applied() if on_applied else None),
        )
        meta_box.append(set_btn)
        card.append(meta_box)
        return card

    def _pick_wallpaper_group_folder(
        self,
        parent: Gtk.Window,
        on_added: Callable[[WallpaperGroup], None],
    ) -> None:
        dialog = Gtk.FileDialog(title="Select Wallpaper Folder")

        def _on_folder(dlg: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                gfile = dlg.select_folder_finish(result)
            except GLib.Error:
                return
            if gfile is None or gfile.get_path() is None:
                return
            src = Path(gfile.get_path())
            try:
                grp = self._ctl.wallpapers.add_local_wallpaper_group(src)
                self._toast(f"Added wallpaper folder '{grp.folder_name}'")
                on_added(grp)
            except UbacError as exc:
                self._show_error_alert("Could Not Add Wallpaper Folder", f"{exc.message}\n\n{exc.details}")

        dialog.select_folder(parent, None, _on_folder)

    def _prompt_add_repo_dialog(
        self,
        parent: Gtk.Window,
        on_fetched: Callable[[list[WallpaperGroup]], None],
    ) -> None:
        dlg = Adw.Window(
            transient_for=parent,
            modal=True,
            title="Add Wallpapers from Repo",
            default_width=460,
            default_height=220,
            resizable=False,
        )
        tb = Adw.ToolbarView()
        hb = Adw.HeaderBar()
        tb.add_top_bar(hb)

        box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_top=16,
            margin_bottom=16,
            margin_start=18,
            margin_end=18,
        )
        box.append(
            Gtk.Label(
                label="Enter a Git repository or GitHub folder URL. Folders are saved using their wallpaper folder name.",
                xalign=0,
                wrap=True,
                css_classes=["dim-label"],
            )
        )
        url_entry = Gtk.Entry(placeholder_text="https://github.com/owner/repo/tree/main/Wallpapers")
        box.append(url_entry)

        status_lbl = Gtk.Label(label="", xalign=0, wrap=True, css_classes=["caption", "dim-label"])
        box.append(status_lbl)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.END)
        cancel_btn = Gtk.Button(label="Cancel", css_classes=self._ctl.theming.button_classes("secondary"))
        cancel_btn.connect("clicked", lambda _b: dlg.close())
        fetch_btn = Gtk.Button(label="Fetch Folder", css_classes=self._ctl.theming.button_classes("primary"))
        btn_row.append(cancel_btn)
        btn_row.append(fetch_btn)
        box.append(btn_row)

        def _do_fetch(_b: Gtk.Widget) -> None:
            raw_url = url_entry.get_text().strip()
            if not raw_url:
                status_lbl.set_text("Enter a repository or folder URL first.")
                return
            fetch_btn.set_sensitive(False)
            url_entry.set_sensitive(False)
            status_lbl.set_text("Fetching wallpaper folder...")

            def _worker() -> None:
                try:
                    groups = self._ctl.wallpapers.fetch_repo_wallpaper_groups(raw_url)
                    GLib.idle_add(lambda: (_finish_ok(groups), GLib.SOURCE_REMOVE)[1])
                except Exception as exc:
                    err_txt = str(exc)
                    GLib.idle_add(lambda: (_finish_err(err_txt), GLib.SOURCE_REMOVE)[1])

            def _finish_ok(groups: list[WallpaperGroup]) -> None:
                names = ", ".join(g.folder_name for g in groups)
                self._toast(f"Fetched wallpaper folder: {names}")
                dlg.close()
                on_fetched(groups)

            def _finish_err(err_txt: str) -> None:
                fetch_btn.set_sensitive(True)
                url_entry.set_sensitive(True)
                status_lbl.set_text(err_txt)

            threading.Thread(target=_worker, daemon=True).start()

        fetch_btn.connect("clicked", _do_fetch)
        url_entry.connect("activate", _do_fetch)

        tb.set_content(box)
        dlg.set_content(tb)
        dlg.present()

    def _show_folder_credits_dialog(self, group: WallpaperGroup) -> None:
        credits_text = group.credits_text.strip() or f"Wallpaper folder: {group.folder_name}"
        if group.commit_sha:
            credits_text = f"{credits_text}\n\nVerified Commit: {group.commit_sha}"
        self._show_error_alert(f"Credits: {group.folder_name}", credits_text)

    def _apply_color_scheme_action(self, scheme: str) -> None:
        self._updating_controls = True
        try:
            prefs = self._ctl.prefs_store.load()
            res = self._ctl.themes.apply_color_scheme(
                scheme,
                wallpaper_mgr=self._ctl.wallpapers,
                pair_wallpapers=prefs.pair_wallpapers_with_mode,
            )
            mgr = Adw.StyleManager.get_default()
            if scheme == "prefer-dark":
                mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            elif scheme == "prefer-light":
                mgr.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
            else:
                mgr.set_color_scheme(Adw.ColorScheme.DEFAULT)
            self._check_warnings_and_mismatch(
                res.warnings,
                reapply_fn=lambda: self._apply_color_scheme_action(scheme),
            )
            msg = f"Color scheme set to {res.scheme_write.actual}"
            if res.wallpaper_synced:
                msg += " (paired wallpaper synchronized)"
            self._toast(msg)
            self.switch_section("appearance")
        except UbacError as exc:
            self._toast(str(exc), timeout=5)
        finally:
            self._updating_controls = False

    def _apply_accent_action(self, accent: str) -> None:
        self._updating_controls = True
        try:
            prefs = self._ctl.prefs_store.load()
            res = self._ctl.themes.apply_accent_color(
                accent,
                create_snapshot=prefs.create_restore_before_next_change,
            )
            self._check_warnings_and_mismatch(
                res.warnings,
                reapply_fn=lambda: self._apply_accent_action(accent),
            )
            if res.variant_adjusted:
                self._toast(res.adjustment_notice, timeout=5)
            else:
                self._toast(f"Accent color set to {accent.title()}")
            self.switch_section("appearance")
        except UbacError as exc:
            self._toast(str(exc), timeout=5)
        finally:
            self._updating_controls = False

    def _apply_theme_action(self, theme_name: str) -> None:
        self._updating_controls = True
        try:
            res = self._ctl.themes.apply_theme(theme_name, create_snapshot=True)
            self._check_warnings_and_mismatch(
                res.warnings,
                reapply_fn=lambda: self._apply_theme_action(theme_name),
            )
            self._toast(f"Active Ubac theme updated to '{res.gtk_write.actual}'")
            self.switch_section("appearance")
        except UbacError as exc:
            self._toast(str(exc), timeout=5)
        finally:
            self._updating_controls = False

    def _apply_icon_action(self, info: IconThemeInfo) -> None:
        try:
            res = self._ctl.icons.apply_icon_theme(info, create_snapshot=True)
            self._check_warnings_and_mismatch(
                res.warnings,
                reapply_fn=lambda: self._apply_icon_action(info),
            )
            self._toast(f"Ubac icon pack set to '{res.icon_write.actual}' (restore point saved)")
            self.switch_section("appearance")
        except UbacError as exc:
            self._toast(str(exc), timeout=5)

    def _apply_wallpaper_action(self, item: WallpaperItem) -> None:
        try:
            prefs = self._ctl.prefs_store.load()
            res = self._ctl.wallpapers.apply_wallpaper(
                item,
                use_for_both_modes=prefs.use_single_wallpaper_both_modes,
                create_snapshot=prefs.create_restore_before_next_change,
            )
            self._check_warnings_and_mismatch(
                res.warnings,
                reapply_fn=lambda: self._apply_wallpaper_action(item),
            )
            self._toast(f"Wallpaper '{item.title}' applied to GNOME background")
            self.switch_section("appearance")
        except UbacError as exc:
            self._toast(str(exc), timeout=5)

    def _pick_wallpaper_file(self) -> None:
        dialog = Gtk.FileDialog(title="Add Wallpaper (PNG, JPEG, WebP)")
        img_filter = Gtk.FileFilter()
        img_filter.set_name("Supported Images (PNG, JPEG, WebP)")
        for pat in ("*.png", "*.PNG", "*.jpg", "*.JPG", "*.jpeg", "*.JPEG", "*.webp", "*.WEBP"):
            img_filter.add_pattern(pat)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(img_filter)
        dialog.set_filters(filters)

        def _on_opened(dlg: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                gfile = dlg.open_finish(result)
            except GLib.Error:
                return
            if gfile is None or gfile.get_path() is None:
                return
            src = Path(gfile.get_path())
            try:
                added = self._ctl.wallpapers.add_user_wallpaper(src)
                self._toast(f"Added wallpaper '{added.title}'")
                self.switch_section("appearance")
            except UbacError as exc:
                self._show_error_alert("Unsupported Wallpaper File", f"{exc.message}\n\n{exc.details}")

        dialog.open(self, None, _on_opened)

    def _install_system_wide(self, asset_type: str, source_dir: Path, name: str) -> None:
        self._toast(f"Requesting Polkit authorization to install '{name}' system-wide…")

        def _done(ok: bool, msg: str) -> None:
            self._toast(msg, timeout=5)
            if ok:
                self.switch_section(self._active_section)

        install_system_asset_async(asset_type, source_dir, name, _done)

    # ==================================================================
    # 1b. Fonts Module (System, Multi-Language, Library & Open Fonts)
    # ==================================================================
    def _build_fonts_view(self) -> Gtk.Widget:
        return FontsModuleView(
            controller=self._ctl,
            parent_window=self,
            header_actions_box=self._header_actions_box,
            toast_cb=self._toast,
            warning_cb=lambda warns: self._check_warnings_and_mismatch(warns),
        )

    # ==================================================================
    # 2. Extensions Module (Category Filters + Schema Controls)
    # ==================================================================
    def _build_extensions_view(self) -> Gtk.Widget:
        states = self._ctl.extensions.list_ubac_extensions(include_schema_keys=True)
        missing = [s for s in states if not s.installed]
        enabled_cnt = sum(1 for s in states if s.installed and s.enabled)

        if missing or any(s.installed and not s.enabled for s in states):
            install_all_btn = Gtk.Button(
                label=f"Install Missing ({len(missing)})" if missing else "Enable All",
                css_classes=self._ctl.theming.button_classes("primary"),
            )
            install_all_btn.connect("clicked", lambda _b: self._install_all_ubac_extensions())
            self._header_actions_box.append(install_all_btn)

        page = Adw.PreferencesPage()

        # Summary & Category Filter Chips
        summary_group = Adw.PreferencesGroup()
        sum_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            css_classes=["ubac-suite-card"],
        )
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        top.append(Gtk.Label(label="Shell Extensions", xalign=0, hexpand=True, css_classes=["heading"]))
        top.append(
            Gtk.Label(
                label=f"{enabled_cnt} of {len(states)} enabled",
                css_classes=["ubac-pill", "ubac-pill-green" if enabled_cnt == len(states) else "ubac-pill-blue"],
            )
        )
        sum_box.append(top)

        chips = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            min_children_per_line=3,
            max_children_per_line=6,
            column_spacing=6,
            row_spacing=6,
        )
        for cat in _EXT_FILTER_CATEGORIES:
            is_cur = self._ext_filter == cat
            cnt = len(states) if cat == "All" else sum(
                1 for s in states if _EXT_CATEGORY_MAP.get(s.spec.uuid, "Appearance") == cat
            )
            if cat != "All" and cnt == 0:
                continue
            chip = Gtk.Button(
                label=f"All ({cnt})" if cat == "All" else cat,
                css_classes=["ubac-filter-chip", "ubac-filter-chip-active"] if is_cur else ["ubac-filter-chip"],
            )
            chip.connect("clicked", lambda _b, c=cat: (setattr(self, "_ext_filter", c), self.switch_section("extensions")))
            chips.append(chip)
        sum_box.append(chips)
        summary_group.add(sum_box)
        page.add(summary_group)

        group = Adw.PreferencesGroup(title=f"{self._ext_filter} Extensions" if self._ext_filter != "All" else "Extensions")
        for st in states:
            cat = _EXT_CATEGORY_MAP.get(st.spec.uuid, "Appearance")
            if self._ext_filter != "All" and cat != self._ext_filter:
                continue
            group.add(self._build_extension_row(st))

        page.add(group)
        return page

    def _build_extension_row(self, st: UbacExtensionState) -> Gtk.Widget:
        cat = _EXT_CATEGORY_MAP.get(st.spec.uuid, "Appearance")
        exp = Adw.ExpanderRow(
            title=GLib.markup_escape_text(st.spec.display_name),
            subtitle=GLib.markup_escape_text(f"{cat} · {st.spec.role}"),
            tooltip_text=st.spec.uuid,
            enable_expansion=st.installed,
        )

        if not st.installed:
            exp.add_suffix(
                Gtk.Label(
                    label="Missing",
                    valign=Gtk.Align.CENTER,
                    css_classes=[*self._ctl.theming.label_classes("badge"), "ubac-pill-warn"],
                )
            )
            inst_btn = Gtk.Button(
                label="Install",
                valign=Gtk.Align.CENTER,
                css_classes=self._ctl.theming.button_classes("secondary"),
            )
            inst_btn.connect("clicked", lambda _b, uid=st.spec.uuid: self._install_single_extension(uid))
            exp.add_suffix(inst_btn)
        else:
            if st.keys:
                exp.add_suffix(
                    Gtk.Label(
                        label=f"Options ({len(st.keys)})",
                        valign=Gtk.Align.CENTER,
                        css_classes=["caption", "dim-label"],
                    )
                )
            if st.has_prefs:
                prefs_btn = Gtk.Button(
                    icon_name="emblem-system-symbolic",
                    valign=Gtk.Align.CENTER,
                    tooltip_text=f"{st.spec.display_name} preferences",
                    css_classes=self._ctl.theming.button_classes("flat"),
                )
                prefs_btn.connect("clicked", lambda _b, uid=st.spec.uuid: self._open_ext_native_prefs(uid))
                exp.add_suffix(prefs_btn)

            toggle = Gtk.Switch(active=st.enabled, valign=Gtk.Align.CENTER)
            toggle.connect(
                "notify::active",
                lambda sw, _p, uid=st.spec.uuid: self._toggle_ubac_extension(uid, sw.get_active()),
            )
            exp.add_suffix(toggle)

        if st.installed and st.keys:
            for skey in st.keys:
                exp.add_row(self._build_extension_key_row(st, skey))
        elif st.installed:
            exp.add_row(Adw.ActionRow(title="Uses extension defaults"))
        return exp

    def _build_extension_key_row(self, st: UbacExtensionState, skey: ExtensionSchemaKey) -> Adw.ActionRow:
        if skey.value_type == "b":
            srow = Adw.SwitchRow(
                title=GLib.markup_escape_text(skey.summary),
                active=bool(skey.current_value),
            )
            srow.connect(
                "notify::active",
                lambda r, _p, u=st.spec.uuid, sid=skey.schema_id, kn=skey.name: self._apply_ext_key(
                    u, sid, kn, r.get_active()
                ),
            )
            return srow

        if skey.value_type in ("i", "d"):
            is_int = skey.value_type == "i"
            lo, hi = (0.0, 60000.0) if is_int else (0.0, 100.0)
            if skey.range_kind == "range" and isinstance(skey.range_values, tuple) and len(skey.range_values) == 2:
                lo, hi = float(skey.range_values[0]), float(skey.range_values[1])
            step = 1.0 if is_int else 0.05
            adj = Gtk.Adjustment.new(float(skey.current_value), lo, hi, step, step * 5, 0.0)
            spin = Gtk.SpinButton(
                adjustment=adj,
                digits=0 if is_int else 2,
                numeric=True,
                valign=Gtk.Align.CENTER,
            )
            row = Adw.ActionRow(title=GLib.markup_escape_text(skey.summary))
            btn = Gtk.Button(
                label="Set",
                valign=Gtk.Align.CENTER,
                css_classes=self._ctl.theming.button_classes("secondary"),
            )
            btn.connect(
                "clicked",
                lambda _b, u=st.spec.uuid, sid=skey.schema_id, kn=skey.name, sp=spin, ii=is_int: self._apply_ext_key(
                    u, sid, kn, int(sp.get_value()) if ii else float(sp.get_value())
                ),
            )
            row.add_suffix(spin)
            row.add_suffix(btn)
            return row

        if skey.value_type == "s" and skey.range_kind == "enum" and isinstance(skey.range_values, list):
            choices = [str(v) for v in skey.range_values]
            combo = Adw.ComboRow(
                title=GLib.markup_escape_text(skey.summary),
                model=Gtk.StringList.new(choices),
            )
            if str(skey.current_value) in choices:
                combo.set_selected(choices.index(str(skey.current_value)))

            def _on_combo(r: Adw.ComboRow, _p: object, u: str = st.spec.uuid, sid: str = skey.schema_id, kn: str = skey.name, opts: list[str] = choices) -> None:
                idx = r.get_selected()
                if 0 <= idx < len(opts) and opts[idx] != str(skey.current_value):
                    self._apply_ext_key(u, sid, kn, opts[idx])

            combo.connect("notify::selected", _on_combo)
            return combo

        if skey.value_type == "as" and st.spec.uuid == "ripple@nick-redwill" and st.available_ripple_effects:
            options = ["Random (All Effects)", *st.available_ripple_effects]
            cur_list = list(skey.current_value) if isinstance(skey.current_value, list) else []
            cur_sel = cur_list[0] if cur_list else "Random (All Effects)"
            combo = Adw.ComboRow(
                title=GLib.markup_escape_text(skey.summary),
                model=Gtk.StringList.new(options),
            )
            if cur_sel in options:
                combo.set_selected(options.index(cur_sel))

            def _on_ripple_choice(r: Adw.ComboRow, _p: object, u: str = st.spec.uuid, sid: str = skey.schema_id, kn: str = skey.name, opts: list[str] = options, orig: str = cur_sel) -> None:
                idx = r.get_selected()
                if 0 <= idx < len(opts) and opts[idx] != orig:
                    val = [] if idx == 0 else [opts[idx]]
                    self._apply_ext_key(u, sid, kn, val)

            combo.connect("notify::selected", _on_ripple_choice)
            return combo

        # Generic string or string-list editor backed directly by extension schema
        cur_text = ", ".join(skey.current_value) if isinstance(skey.current_value, list) else str(skey.current_value)
        row = Adw.ActionRow(title=GLib.markup_escape_text(skey.summary))
        entry = Gtk.Entry(text=cur_text, valign=Gtk.Align.CENTER, width_chars=18)
        btn = Gtk.Button(
            label="Set",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("secondary"),
        )

        def _commit_text(_b: Gtk.Button, u: str = st.spec.uuid, sid: str = skey.schema_id, kn: str = skey.name, vt: str = skey.value_type, ent: Gtk.Entry = entry) -> None:
            raw = ent.get_text()
            val: object = [part.strip() for part in raw.split(",") if part.strip()] if vt == "as" else raw
            self._apply_ext_key(u, sid, kn, val)

        btn.connect("clicked", _commit_text)
        row.add_suffix(entry)
        row.add_suffix(btn)
        return row

    def _install_all_ubac_extensions(self) -> None:
        cnt, _msgs = self._ctl.extensions.install_missing_ubac_extensions()
        self._toast(f"Prepared Ubac extensions ({cnt} newly installed)")
        self.switch_section("extensions")

    def _install_single_extension(self, uuid: str) -> None:
        ok, msg = self._ctl.extensions.install_extension(uuid, enable_after=True)
        self._toast(msg, timeout=5)
        if ok:
            self.switch_section("extensions")

    def _toggle_ubac_extension(self, uuid: str, enabled: bool) -> None:
        ok = self._ctl.extensions.set_extension_enabled(uuid, enabled)
        self._toast(f"{'Enabled' if enabled else 'Disabled'} {uuid}" if ok else f"Could not update {uuid}")
        self.switch_section("extensions")

    def _open_ext_native_prefs(self, uuid: str) -> None:
        ok, msg = self._ctl.extensions.open_extension_prefs(uuid)
        if not ok:
            self._toast(msg, timeout=4)

    def _apply_ext_key(self, uuid: str, schema_id: str, key_name: str, new_val: object) -> None:
        try:
            res = self._ctl.extensions.set_extension_key(uuid, schema_id, key_name, new_val)
            if not res.write_result.matched:
                self._check_warnings_and_mismatch(
                    [res.write_result.warning],
                    reapply_fn=lambda: self._apply_ext_key(uuid, schema_id, key_name, new_val),
                )
            self._toast(f"Updated {key_name} = {res.write_result.actual!r} (restore point saved)")
            self.switch_section("extensions")
        except Exception as exc:
            self._toast(str(exc), timeout=5)

    # ==================================================================
    # 3. Performance Module (Hardware + Profiles + Motion + Undo Log)
    # ==================================================================
    def _build_performance_view(self) -> Gtk.Widget:
        prefs = self._ctl.prefs_store.load()
        sys_rep = probe_system(self._ctl.dbus)
        page = Adw.PreferencesPage()

        hw_group = Adw.PreferencesGroup()
        hw_row = Adw.ActionRow(
            title=GLib.markup_escape_text(f"{sys_rep.gpu_vendor}"),
            subtitle=GLib.markup_escape_text(
                f"{sys_rep.ram_gb:.1f} GB RAM · Recommended profile: {PROFILES[sys_rep.recommended_profile].title}"
            ),
        )
        hw_row.add_suffix(
            Gtk.Label(
                label=PROFILES.get(prefs.active_profile_hint, PROFILES["balanced"]).title,
                valign=Gtk.Align.CENTER,
                css_classes=["ubac-pill", "ubac-pill-blue"],
            )
        )
        hw_group.add(hw_row)
        page.add(hw_group)

        prof_group = Adw.PreferencesGroup(title="Profiles")
        for slug in ("balanced", "performance", "minimal"):
            prof = PROFILES[slug]
            row = Adw.ActionRow(title=prof.title, subtitle=prof.subtitle)
            is_cur = prefs.active_profile_hint == slug
            anim_txt = (
                "Animations On"
                if prof.enable_animations is True
                else ("Off · No Blur" if prof.enable_animations is False else "Unchanged")
            )
            row.add_suffix(
                Gtk.Label(
                    label=anim_txt,
                    use_markup=True,
                    valign=Gtk.Align.CENTER,
                    css_classes=["caption", "dim-label"],
                )
            )
            btn = Gtk.Button(
                label="Selected" if is_cur else "Select",
                valign=Gtk.Align.CENTER,
                sensitive=not is_cur,
                css_classes=self._ctl.theming.button_classes("secondary" if is_cur else "primary"),
            )
            btn.connect("clicked", lambda _b, s=slug: self._apply_profile_action(s))
            row.add_suffix(btn)
            prof_group.add(row)
        page.add(prof_group)

        levers_group = Adw.PreferencesGroup(title="Motion")
        anim_row = Adw.SwitchRow(
            title="Desktop Animations",
            active=self._ctl.performance.get_animations_enabled(),
        )
        anim_row.connect(
            "notify::active",
            lambda r, _p: (
                self._ctl.performance.set_animations_enabled(r.get_active()),
                self._toast("Animations enabled" if r.get_active() else "Animations disabled for performance"),
                self.switch_section("performance"),
            ),
        )
        levers_group.add(anim_row)
        page.add(levers_group)

        journal_group = Adw.PreferencesGroup(title="History")
        entries = self._ctl.performance.list_journal()[:12]
        if not entries:
            journal_group.add(Adw.ActionRow(title="No recent performance changes"))
        else:
            for entry in entries:
                ts = entry.timestamp[:19].replace("T", " ")
                row = Adw.ActionRow(
                    title=GLib.markup_escape_text(entry.label),
                    subtitle=GLib.markup_escape_text(f"{ts} UTC · {entry.target}"),
                )
                undo_btn = Gtk.Button(
                    label="Reverted" if entry.reverted else "Undo",
                    sensitive=not entry.reverted,
                    valign=Gtk.Align.CENTER,
                )
                undo_btn.connect(
                    "clicked",
                    lambda _b, eid=entry.entry_id: self._undo_perf_entry_action(eid),
                )
                row.add_suffix(undo_btn)
                journal_group.add(row)
        page.add(journal_group)
        return page

    def _apply_profile_action(self, slug: str) -> None:
        rep = self._ctl.performance.apply_profile(slug, theme_engine=self._ctl.themes)
        self._check_warnings_and_mismatch(rep.warnings)
        self._toast(f"Activated '{PROFILES[slug].title}' ({len(rep.actions_applied)} settings tuned)")
        self.switch_section("performance")

    def _undo_perf_entry_action(self, entry_id: str) -> None:
        ok = self._ctl.performance.undo_journal_entry(entry_id, theme_engine=self._ctl.themes)
        self._toast("Reverted performance change" if ok else "Could not revert change")
        self.switch_section("performance")

    # ==================================================================
    # 4. Restore Points & Backup Manager
    # ==================================================================
    def _build_restore_view(self) -> Gtk.Widget:
        snap_btn = Gtk.Button(
            child=Adw.ButtonContent(icon_name="list-add-symbolic", label="New Snapshot"),
            css_classes=self._ctl.theming.button_classes("primary"),
        )
        snap_btn.connect("clicked", lambda _b: self._create_manual_snapshot())
        self._header_actions_box.append(snap_btn)

        imp_btn = Gtk.Button(
            child=Adw.ButtonContent(icon_name="document-open-symbolic", label="Import")
        )
        imp_btn.connect("clicked", lambda _b: self._import_restore_archive())
        self._header_actions_box.append(imp_btn)

        prefs = self._ctl.prefs_store.load()
        points = self._ctl.backup.list_restore_points()

        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(
            title="Snapshots",
            description=f"Keeping last {prefs.effective_retention_limit} unpinned snapshots.",
        )

        if not points:
            status = Adw.StatusPage(
                icon_name="document-revert-symbolic",
                title="No Restore Points",
                description="Saved snapshots appear automatically before each change.",
            )
            create_btn = Gtk.Button(
                label="Save Snapshot",
                halign=Gtk.Align.CENTER,
                css_classes=self._ctl.theming.button_classes("primary"),
            )
            create_btn.connect("clicked", lambda _b: self._create_manual_snapshot())
            status.set_child(create_btn)
            group.add(status)
        else:
            for rp in points:
                group.add(self._create_restore_row(rp))

        page.add(group)
        return page

    # ==================================================================
    # 5. About Module (macOS About This Mac + Software Update + Support)
    # ==================================================================
    def _build_about_view(self) -> Gtk.Widget:
        return AboutModuleView(
            controller=self._ctl,
            toast_cb=self._toast,
            version="1.0.0",
        )

    def _create_restore_row(self, rp: RestorePoint) -> Gtk.Widget:
        ts = rp.created_at[:19].replace("T", " ")
        title = GLib.markup_escape_text(rp.description or f"Snapshot {rp.id}")
        sub = f"{ts} · {len(rp.changed_keys_summary)} changes"

        exp = Adw.ExpanderRow(title=title, subtitle=sub)
        if rp.pinned:
            exp.add_suffix(
                Gtk.Label(
                    label="Pinned",
                    valign=Gtk.Align.CENTER,
                    css_classes=[*self._ctl.theming.label_classes("badge"), "ubac-pill-accent"],
                )
            )

        pin_btn = Gtk.Button(
            icon_name="view-pin-symbolic",
            tooltip_text="Unpin snapshot" if rp.pinned else "Pin snapshot (prevents automatic pruning)",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("flat"),
        )
        pin_btn.connect("clicked", lambda _b, pid=rp.id, cur=rp.pinned: self._toggle_pin(pid, not cur))
        exp.add_suffix(pin_btn)

        export_btn = Gtk.Button(
            icon_name="document-save-symbolic",
            tooltip_text="Export portable .tar.zst archive",
            valign=Gtk.Align.CENTER,
            css_classes=self._ctl.theming.button_classes("flat"),
        )
        export_btn.connect("clicked", lambda _b, pid=rp.id: self._export_restore_archive(pid))
        exp.add_suffix(export_btn)

        restore_btn = Gtk.Button(label="Restore", valign=Gtk.Align.CENTER)
        restore_btn.connect("clicked", lambda _b, pid=rp.id: self._restore_point_action(pid))
        exp.add_suffix(restore_btn)

        if rp.changed_keys_summary:
            for line in rp.changed_keys_summary[:15]:
                krow = Adw.ActionRow(title=GLib.markup_escape_text(line))
                krow.set_title_lines(2)
                exp.add_row(krow)
        else:
            exp.add_row(Adw.ActionRow(title="Baseline snapshot (dconf interface, background, shell)"))

        return exp

    def _create_manual_snapshot(self) -> None:
        try:
            rp = self._ctl.backup.create_restore_point(
                trigger="manual",
                description="Manual user snapshot",
                record_user_icon_backup=True,
            )
            self._ctl.backup.finalize_restore_point(rp.id)
            self._toast(f"Created snapshot {rp.id}")
            self.switch_section("restore")
        except UbacError as exc:
            self._toast(str(exc), timeout=5)

    def _toggle_pin(self, point_id: str, pinned: bool) -> None:
        self._ctl.backup.set_pinned(point_id, pinned)
        self._toast("Restore point pinned" if pinned else "Restore point unpinned")
        self.switch_section("restore")

    def _restore_point_action(self, point_id: str, keys_only: bool = False) -> None:
        try:
            rp = self._ctl.backup.restore(point_id, keys_only=keys_only)
            self._toast(f"Restored desktop state from '{rp.description or rp.id}'")
            self.switch_section(self._active_section)
        except MissingDirectoryWarning as warn:
            self._prompt_missing_directory_fallback(point_id, warn.missing_paths)
        except UbacError as exc:
            self._show_error_alert("Restore Failed", str(exc))

    def _prompt_missing_directory_fallback(self, point_id: str, missing_paths: list[str]) -> None:
        body = (
            "The following recorded theme or icon directories were deleted from disk:\n\n"
            + "\n".join(f"• {p}" for p in missing_paths)
            + "\n\nWould you like to restore only the recorded GNOME GSettings / dconf keys?"
        )
        if hasattr(Adw, "AlertDialog"):
            dlg = Adw.AlertDialog.new("Recorded Directory Missing", body)
            dlg.add_response("cancel", "Cancel")
            dlg.add_response("keys_only", "Restore GSettings Keys Only")
            dlg.set_response_appearance("keys_only", Adw.ResponseAppearance.SUGGESTED)
            dlg.connect(
                "response",
                lambda _d, resp: (
                    self._restore_point_action(point_id, keys_only=True)
                    if resp == "keys_only"
                    else None
                ),
            )
            dlg.present(self)
        else:
            md = Adw.MessageDialog.new(self, "Recorded Directory Missing", body)
            md.add_response("cancel", "Cancel")
            md.add_response("keys_only", "Restore GSettings Keys Only")
            md.connect(
                "response",
                lambda _d, resp: (
                    self._restore_point_action(point_id, keys_only=True)
                    if resp == "keys_only"
                    else None
                ),
            )
            md.present()

    def _export_restore_archive(self, point_id: str) -> None:
        dialog = Gtk.FileDialog(
            title="Export Restore Point (.tar.zst)",
            initial_name=f"ubac-restore-{point_id}.tar.zst",
        )

        def _on_saved(dlg: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                gfile = dlg.save_finish(result)
            except GLib.Error:
                return
            if gfile is None or gfile.get_path() is None:
                return
            dest = Path(gfile.get_path())
            try:
                written = self._ctl.backup.export_archive(point_id, dest)
                self._toast(f"Exported archive to {written.name}")
            except UbacError as exc:
                self._show_error_alert("Export Failed", str(exc))

        dialog.save(self, None, _on_saved)

    def _import_restore_archive(self) -> None:
        dialog = Gtk.FileDialog(title="Import Restore Point (.tar.zst)")

        def _on_opened(dlg: Gtk.FileDialog, result: Gio.AsyncResult) -> None:
            try:
                gfile = dlg.open_finish(result)
            except GLib.Error:
                return
            if gfile is None or gfile.get_path() is None:
                return
            src = Path(gfile.get_path())
            try:
                rp = self._ctl.backup.import_archive(src)
                self._toast(f"Imported restore point '{rp.id}'")
                self.switch_section("restore")
            except UbacError as exc:
                self._show_error_alert("Invalid Restore Archive", f"{exc.message}\n\n{exc.details}")

        dialog.open(self, None, _on_opened)

    # ==================================================================
    # Preferences & About Dialogs
    # ==================================================================
    def _open_preferences_dialog(self) -> None:
        prefs = self._ctl.prefs_store.load()
        win = Adw.Window(
            transient_for=self,
            modal=True,
            title="Ubac Preferences",
            default_width=520,
            default_height=430,
        )
        tb = Adw.ToolbarView()
        tb.add_top_bar(Adw.HeaderBar())

        pp = Adw.PreferencesPage()
        bgroup = Adw.PreferencesGroup(
            title="Restore Point Retention",
            description="Pinned snapshots are always preserved regardless of pruning limits.",
        )

        adj = Gtk.Adjustment.new(prefs.max_restore_points, 1, 50, 1, 5, 0)
        spin = Gtk.SpinButton(adjustment=adj, numeric=True, valign=Gtk.Align.CENTER)
        max_row = Adw.ActionRow(
            title="Retain Last N Restore Points",
            subtitle="Older unpinned snapshots are pruned after a new snapshot succeeds",
        )
        max_row.add_suffix(spin)
        bgroup.add(max_row)

        latest_row = Adw.SwitchRow(
            title="Keep Only the Latest Restore Point",
            subtitle="Overrides N to retain only the most recent unpinned snapshot",
            active=prefs.keep_only_latest_restore_point,
        )
        bgroup.add(latest_row)

        auto_row = Adw.SwitchRow(
            title="Create a Restore Point Before Changes",
            subtitle="Automatically snapshot dconf before accent or wallpaper updates",
            active=prefs.create_restore_before_next_change,
        )
        bgroup.add(auto_row)
        pp.add(bgroup)

        sgroup = Adw.PreferencesGroup(title="GNOME Settings Synchronization")
        watch_row = Adw.SwitchRow(
            title="Watch for External Theme Changes",
            subtitle="Connects Gio.Settings 'changed' signals (zero background polling)",
            active=prefs.watch_external_changes,
        )
        sgroup.add(watch_row)
        pp.add(sgroup)

        def _persist(*_args: object) -> None:
            p = self._ctl.prefs_store.load()
            p.max_restore_points = int(spin.get_value())
            p.keep_only_latest_restore_point = latest_row.get_active()
            p.create_restore_before_next_change = auto_row.get_active()
            p.watch_external_changes = watch_row.get_active()
            self._ctl.prefs_store.save(p)
            self._ctl.backup.prune_restore_points()
            self._sync_watcher_preference()

        spin.connect("value-changed", _persist)
        latest_row.connect("notify::active", _persist)
        auto_row.connect("notify::active", _persist)
        watch_row.connect("notify::active", _persist)

        tb.set_content(pp)
        win.set_content(tb)
        win.present()

    def _show_about_dialog(self) -> None:
        if hasattr(Adw, "AboutDialog"):
            about = Adw.AboutDialog(
                application_name="Ubac",
                application_icon="ubac",
                developer_name="Muhammad Uzair (@uzairshahidgithub)",
                version="1.0.0",
                comments=(
                    "High-fidelity, performance-tuned macOS experience controller for Ubuntu GNOME 45+."
                ),
                license_type=Gtk.License.GPL_3_0,
            )
            about.present(self)
        else:
            win = Adw.AboutWindow(
                transient_for=self,
                application_name="Ubac",
                application_icon="ubac",
                developer_name="Muhammad Uzair (@uzairshahidgithub)",
                version="1.0.0",
                license_type=Gtk.License.GPL_3_0,
            )
            win.present()

    def _show_error_alert(self, heading: str, body: str) -> None:
        if hasattr(Adw, "AlertDialog"):
            dlg = Adw.AlertDialog.new(heading, body)
            dlg.add_response("ok", "OK")
            dlg.present(self)
        else:
            md = Adw.MessageDialog.new(self, heading, body)
            md.add_response("ok", "OK")
            md.present()
