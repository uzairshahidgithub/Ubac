#!/usr/bin/env python3
"""Ubac Adw.Application entry point (`ubac`)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

from typing import Callable  # noqa: E402

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Adw, Gdk, GLib, Gio, Gtk  # noqa: E402

# Set Wayland/X11 prgname & application name BEFORE Adw.Application instantiation
# so GNOME Shell / Ubuntu Dock matches `StartupWMClass=ubac` and `ubac.desktop` cleanly.
GLib.set_prgname("ubac")
GLib.set_application_name("Ubac")

from controller import UbacController  # noqa: E402
from prefs import asset_path, ensure_user_hicolor_icons  # noqa: E402
from system.apple_icons import register_apple_icon_search_paths  # noqa: E402
from system.session_ctl import request_session_logout  # noqa: E402
from system.sysinfo import probe_system  # noqa: E402
from window import UbacMainWindow  # noqa: E402
from wizard.get_started import GetStartedScreen  # noqa: E402
from wizard.wizard_window import UbacWizardWindow  # noqa: E402

APPLICATION_ID = "io.ubac.Desktop"
VERSION = "1.0.0"


class GetStartedWindow(Adw.Window):
    """Post-apply 'Ubac 1.0' animated welcome popup opening Home on Continue."""

    def __init__(self, app: Adw.Application, controller: UbacController, on_continue: Callable[[], None]) -> None:
        super().__init__(
            application=app,
            title="Ubac 1.0",
            icon_name="ubac",
            default_width=680,
            default_height=540,
            resizable=False,
        )
        self.set_size_request(640, 500)
        self.set_resizable(False)
        overlay = Gtk.Overlay(hexpand=True, vexpand=True)
        hb = Adw.HeaderBar()
        hb.set_show_title(False)
        hb.add_css_class("flat")
        hb.set_valign(Gtk.Align.START)

        def _finish() -> None:
            # Open Home BEFORE closing the popup so Gtk.Application stays active smoothly.
            on_continue()
            self.close()

        screen = GetStartedScreen(
            theming=controller.theming,
            on_get_started=_finish,
        )
        overlay.set_child(screen)
        overlay.add_overlay(hb)
        self.set_content(overlay)


class UbacApplication(Adw.Application):
    """Main libadwaita application managing 3-stage onboarding -> dashboard lifecycle."""

    def __init__(
        self,
        force_wizard: bool = False,
        force_get_started: bool = False,
        force_dashboard: bool = False,
        force_section: str | None = None,
        force_edit_controls: bool = False,
        application_id: str = APPLICATION_ID,
    ) -> None:
        super().__init__(
            application_id=application_id,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._force_wizard = force_wizard
        self._force_get_started = force_get_started
        self._force_dashboard = force_dashboard
        self._force_section = force_section
        self._force_edit_controls = force_edit_controls
        self._controller = UbacController()
        self._main_window: UbacMainWindow | None = None
        self._css_loaded = False

    def _register_icon_paths_and_css(self) -> None:
        if self._css_loaded:
            return
        ensure_user_hicolor_icons()
        Gtk.Window.set_default_icon_name("ubac")

        display = Gdk.Display.get_default()
        if display is not None:
            register_apple_icon_search_paths(display)
            icon_theme = Gtk.IconTheme.get_for_display(display)
            user_icons = Path.home() / ".local" / "share" / "icons"
            if user_icons.is_dir():
                search_paths = list(icon_theme.get_search_path() or [])
                if str(user_icons) not in search_paths:
                    icon_theme.add_search_path(str(user_icons))

            css_path = APP_DIR / "style.css"
            if css_path.is_file():
                provider = Gtk.CssProvider()
                provider.load_from_path(str(css_path))
                Gtk.StyleContext.add_provider_for_display(
                    display,
                    provider,
                    Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
                )
            self._theme_css_provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(
                display,
                self._theme_css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_THEME + 5,
            )
            self._sync_applied_gtk_theme_css()
            self._controller.theming.subscribe(
                lambda: GLib.idle_add(lambda: (self._sync_applied_gtk_theme_css(), GLib.SOURCE_REMOVE)[1])
            )
            self._css_loaded = True

    def _sync_applied_gtk_theme_css(self) -> None:
        """Ensure Ubac follows the currently applied GNOME gtk-theme and color-scheme live."""
        prov = getattr(self, "_theme_css_provider", None)
        if prov is None:
            return
        gtk_theme = self._controller.gsettings.get_string("org.gnome.desktop.interface", "gtk-theme", "")
        is_dark = self._controller.theming.is_dark_mode()
        css_file: Path | None = None
        if gtk_theme and gtk_theme not in ("Adwaita", "Yaru"):
            from prefs import get_xdg_data_home, resolve_assets_root

            sub = "gtk-dark.css" if is_dark else "gtk.css"
            for cand in (
                get_xdg_data_home() / "themes" / gtk_theme / "gtk-4.0" / sub,
                resolve_assets_root() / "themes" / gtk_theme / "gtk-4.0" / sub,
                Path.home() / ".themes" / gtk_theme / "gtk-4.0" / sub,
                Path("/usr/share/themes") / gtk_theme / "gtk-4.0" / sub,
            ):
                if cand.is_file():
                    css_file = cand
                    break
        if css_file is not None:
            prov.load_from_path(str(css_file))
        else:
            prov.load_from_data(b"")

    def _sync_adw_color_scheme(self, force_dark: bool = False) -> None:
        mgr = Adw.StyleManager.get_default()
        if force_dark:
            mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            return
        scheme = self._controller.gsettings.get_string("org.gnome.desktop.interface", "color-scheme", "default")
        if scheme == "prefer-dark":
            mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        elif scheme == "prefer-light":
            mgr.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        else:
            mgr.set_color_scheme(Adw.ColorScheme.DEFAULT)

    def do_activate(self) -> None:  # type: ignore[override]
        self._register_icon_paths_and_css()
        stage = self._controller.prefs_store.get_onboarding_stage()

        if self._force_wizard or (not self._force_get_started and not self._force_dashboard and stage == "wizard"):
            self._force_wizard = False
            self.present_wizard()
        elif self._force_get_started or (not self._force_dashboard and stage == "get_started"):
            self._force_get_started = False
            self.present_get_started()
        else:
            sec = self._force_section
            edit_cc = self._force_edit_controls
            self._force_dashboard = False
            self._force_section = None
            self._force_edit_controls = False
            self.present_dashboard(
                animate_entrance=False,
                initial_section=sec,
                focus_controls=edit_cc,
            )

    def _logout_after_first_apply(self, on_fallback_popup: Callable[[], None] | None = None) -> None:
        """Automatically log out after first-time apply while keeping stage='get_started'."""
        Gio.Settings.sync()

        # Hold Adw.Application across logout call so session teardown is never aborted early
        self.hold()
        fallback_shown = [False]

        def _on_not_triggered(_reason: str) -> None:
            fallback_shown[0] = True
            if on_fallback_popup is not None:
                on_fallback_popup()
            else:
                self.present_get_started()
            GLib.idle_add(lambda: (self.release(), GLib.SOURCE_REMOVE)[1])

        ok, _method = request_session_logout(
            delay_ms=0,
            on_not_triggered=_on_not_triggered,
        )
        if ok and not fallback_shown[0]:
            GLib.timeout_add(3000, lambda: (self.release(), GLib.SOURCE_REMOVE)[1])

    def _enter_home_from_popup(self) -> None:
        """Mark Ubac 1.0 welcome complete, open Home smoothly, and keep session active."""
        self.present_dashboard(animate_entrance=True)
        self._controller.prefs_store.mark_get_started_completed()
        Gio.Settings.sync()

    def present_wizard(self) -> None:
        self._sync_adw_color_scheme(force_dark=True)
        wiz = UbacWizardWindow(
            app=self,
            controller=self._controller,
            on_finished=self._enter_home_from_popup,
            auto_start=False,
            on_first_apply_logout=self._logout_after_first_apply,
        )
        wiz.present()

    def present_apply_popup(self, selection: object | None = None) -> UbacWizardWindow:
        """Show the animated Apply/Reapply popup with live loading and automatic session logout."""
        self._sync_adw_color_scheme(force_dark=True)
        wiz = UbacWizardWindow(
            app=self,
            controller=self._controller,
            on_finished=self._enter_home_from_popup,
            auto_start=True,
            on_first_apply_logout=self._logout_after_first_apply,
            selection=selection,  # type: ignore[arg-type]
        )
        wiz.present()
        return wiz

    def present_get_started(self) -> None:
        self._sync_adw_color_scheme(force_dark=True)
        win = GetStartedWindow(
            app=self,
            controller=self._controller,
            on_continue=self._enter_home_from_popup,
        )
        win.present()

    def present_dashboard(
        self,
        animate_entrance: bool = False,
        initial_section: str | None = None,
        focus_controls: bool = False,
    ) -> None:
        self._sync_adw_color_scheme(force_dark=False)
        if self._main_window is None:
            self._main_window = UbacMainWindow(
                app=self,
                controller=self._controller,
                on_launch_wizard=self.present_wizard,
            )
            self._main_window.connect(
                "destroy",
                lambda _w: setattr(self, "_main_window", None),
            )
            if initial_section:
                self._main_window.switch_section(initial_section, focus_controls=focus_controls)
            elif focus_controls:
                self._main_window.switch_section("appearance", focus_controls=True)
        else:
            self._main_window.switch_section(
                initial_section or self._main_window._active_section,
                focus_controls=focus_controls,
            )

        if animate_entrance and self._controller.theming.animations_enabled():
            self._main_window.set_opacity(0.0)
            self._main_window.present()
            target = Adw.CallbackAnimationTarget.new(
                lambda v: self._main_window.set_opacity(v) if self._main_window else None
            )
            fade = Adw.TimedAnimation.new(self._main_window, 0.0, 1.0, 340, target)
            fade.set_easing(Adw.Easing.EASE_OUT_CUBIC)
            fade.connect(
                "done",
                lambda _a: self._controller.prefs_store.mark_get_started_completed(),
            )
            fade.play()
        else:
            self._main_window.set_opacity(1.0)
            self._main_window.present()
            if animate_entrance:
                GLib.idle_add(
                    lambda: (
                        self._controller.prefs_store.mark_get_started_completed(),
                        GLib.SOURCE_REMOVE,
                    )[1]
                )


def run_self_check() -> int:
    """Fast headless diagnostic verifying cold-start speed, schemas, icons, and Ubac assets."""
    t0 = time.perf_counter()
    ctl = UbacController()
    rep = probe_system(ctl.dbus)
    ubac_th = ctl.themes.get_ubac_theme()
    icons = ctl.icons.list_ubac_icon_packs()
    wallpapers = ctl.wallpapers.list_wallpapers()
    exts = ctl.extensions.list_ubac_extensions(include_schema_keys=False)
    ubac_icon = asset_path("icons/ubac.png")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    print(f"Ubac {VERSION} self-check completed in {elapsed_ms:.1f} ms")
    print(f"  OS / GNOME / Session : {rep.distro_name} / {rep.gnome_version} / {rep.session_type}")
    print(f"  Canonical app icon   : {ubac_icon} (exists={ubac_icon.is_file()})")
    print(f"  Ubac theme           : {ubac_th.name if ubac_th else 'missing'}")
    print(f"  Ubac icon packs      : {[i.internal_name for i in icons]}")
    print(f"  MacOS-26 wallpapers  : {len(wallpapers)}")
    print(f"  Ubac extensions      : {sum(1 for e in exts if e.installed)}/{len(exts)} installed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ubac", description="Ubac macOS experience controller for Ubuntu GNOME")
    parser.add_argument("--wizard", action="store_true", help="Open the first-run setup wizard directly")
    parser.add_argument("--get-started", action="store_true", help="Open the Get Started screen directly")
    parser.add_argument("--dashboard", action="store_true", help="Open the main dashboard directly")
    parser.add_argument("--edit-controls", action="store_true", help="Open Appearance directly to Edit Controls")
    parser.add_argument("--about", action="store_true", help="Open the About section directly")
    parser.add_argument("--reset-wizard", action="store_true", help="Reset onboarding flags and launch wizard")
    parser.add_argument("--self-check", action="store_true", help="Run headless capability & cold-start check")
    parser.add_argument("--version", action="version", version=f"Ubac {VERSION}")

    known, gtk_argv = parser.parse_known_args(argv[1:] if argv else sys.argv[1:])

    if known.self_check:
        return run_self_check()

    if known.reset_wizard:
        ctl = UbacController()
        ctl.prefs_store.reset_onboarding()

    force_wizard = known.wizard or known.reset_wizard
    force_get_started = known.get_started
    force_edit_controls = known.edit_controls
    force_dashboard = known.dashboard or known.about or known.edit_controls
    force_section: str | None = "appearance" if known.edit_controls else ("about" if known.about else None)

    clean_gtk_argv: list[str] = []
    for item in gtk_argv:
        if item.startswith("ubac://"):
            route = item.removeprefix("ubac://").strip("/").split("?")[0].lower()
            if route in ("wizard", "setup"):
                force_wizard = True
            elif route in ("get-started", "get_started", "welcome"):
                force_get_started = True
            elif route in ("edit-controls", "control-center", "controls"):
                force_dashboard = True
                force_section = "appearance"
                force_edit_controls = True
            elif route in ("dashboard", "appearance"):
                force_dashboard = True
                force_section = "appearance"
            elif route in ("fonts", "typography", "extensions", "performance", "restore", "backups", "about"):
                force_dashboard = True
                force_section = "fonts" if route == "typography" else ("restore" if route == "backups" else route)
        else:
            clean_gtk_argv.append(item)

    app = UbacApplication(
        force_wizard=force_wizard,
        force_get_started=force_get_started,
        force_dashboard=force_dashboard,
        force_section=force_section,
        force_edit_controls=force_edit_controls,
    )
    return app.run([sys.argv[0], *clean_gtk_argv])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
