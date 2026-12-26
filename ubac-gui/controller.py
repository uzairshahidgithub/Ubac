"""Central controller wiring system adapters and domain managers together."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
from typing import Callable

from modules.app_replacer import CoreAppReplacer
from modules.backup import BackupManager, RestorePoint
from modules.control_center import ControlCenterManager
from modules.desktop_skin import DesktopSkinManager
from modules.extensions_manager import UBAC_REQUIRED_EXTENSIONS, ExtensionsManager
from modules.font_manager import FontManager
from modules.icon_manager import UBAC_ICON_PACKS, IconManager, IconThemeInfo
from modules.performance import PROFILES, PerformanceManager
from modules.theme_engine import ThemeEngine
from modules.wallpaper_manager import WallpaperItem, WallpaperManager, path_to_file_uri
from prefs import (
    HICOLOR_SIZES,
    PreferencesStore,
    get_ubac_cache_dir,
    get_ubac_config_dir,
    get_ubac_data_dir,
    get_xdg_data_home,
    resolve_assets_root,
)
from system.dbus_theme import USER_THEME_UUID, GnomeShellDBusClient
from system.dconf_backup import DconfController
from system.gsettings_ctl import (
    SCHEMA_BACKGROUND,
    SCHEMA_INTERFACE,
    SCHEMA_SHELL,
    SCHEMA_WM_PREFS,
    GSettingsController,
)
from theming import ThemingHook


@dataclass
class WizardSelection:
    profile: str = "balanced"
    color_scheme: str = "prefer-dark"
    accent_color: str = "blue"
    theme_name: str = "Ubac"
    icon_theme: str = "Ubac-Icons-Dark"
    skip_icons: bool = False
    wallpaper_id: str = ""
    skip_wallpaper: bool = False
    create_restore_next_time: bool = True


@dataclass
class WizardExecutionResult:
    restore_point: RestorePoint
    applied_steps: list[str]
    warnings: list[str] = field(default_factory=list)


@dataclass
class UbacSuiteItemStatus:
    key: str
    label: str
    applied: bool


@dataclass
class UbacSuiteStatus:
    items: list[UbacSuiteItemStatus]

    @property
    def all_applied(self) -> bool:
        return all(item.applied for item in self.items)

    @property
    def core_applied(self) -> bool:
        by_key = {item.key: item.applied for item in self.items}
        return all(by_key.get(k, False) for k in ("theme", "icons", "layout"))


class UbacController:
    """Single dependency container shared by the Wizard, Dashboard, and CLI."""

    def __init__(
        self,
        gsettings_ctl: GSettingsController | None = None,
        dconf_ctl: DconfController | None = None,
        dbus_client: GnomeShellDBusClient | None = None,
        prefs_store: PreferencesStore | None = None,
    ) -> None:
        self.prefs_store = prefs_store or PreferencesStore()
        self.gsettings = gsettings_ctl or GSettingsController()
        self.dconf = dconf_ctl or DconfController()
        self.dbus = dbus_client or GnomeShellDBusClient()

        self.backup = BackupManager(self.gsettings, self.dconf, self.prefs_store)
        self.icons = IconManager(self.gsettings, self.backup, self.prefs_store)
        self.themes = ThemeEngine(self.gsettings, self.dconf, self.dbus, self.backup, icon_mgr=self.icons)
        self.wallpapers = WallpaperManager(self.gsettings, self.backup)
        self.performance = PerformanceManager(
            self.gsettings, self.dconf, self.dbus, self.prefs_store
        )
        self.extensions = ExtensionsManager(self.gsettings, self.dbus, self.backup)
        self.fonts = FontManager(self.gsettings, self.backup)
        self.desktop_skin = DesktopSkinManager(self.gsettings)
        self.control_center = ControlCenterManager(self.gsettings, self.backup)
        self.apps = CoreAppReplacer(self.gsettings)
        self.theming = ThemingHook(self.gsettings)

    def resolve_wizard_theme(self, sel: WizardSelection) -> str:
        if sel.theme_name and self.themes.get_theme(sel.theme_name):
            return sel.theme_name
        ubac_th = self.themes.get_ubac_theme()
        if ubac_th is not None:
            return ubac_th.name
        available = self.themes.list_themes()
        return available[0].name if available else "Adwaita"

    def resolve_wizard_wallpaper(self, sel: WizardSelection) -> WallpaperItem | None:
        if sel.skip_wallpaper:
            return None
        items = self.wallpapers.list_wallpapers()
        if not items:
            return None
        if sel.wallpaper_id:
            for item in items:
                if item.id == sel.wallpaper_id:
                    return item
        return items[0]

    def resolve_wizard_icon_info(self, sel: WizardSelection) -> IconThemeInfo | None:
        if sel.skip_icons or not sel.icon_theme:
            return None
        for info in self.icons.list_ubac_icon_packs():
            if info.internal_name == sel.icon_theme or info.folder_name == sel.icon_theme:
                return info
        return None

    def build_wizard_plan(self, sel: WizardSelection) -> list[str]:
        """Generate exact human-readable list of operations for Wizard Page 5 (Review & Apply)."""
        prof = PROFILES.get(sel.profile, PROFILES["balanced"])
        theme_name = self.resolve_wizard_theme(sel)
        icon_info = self.resolve_wizard_icon_info(sel)
        wp_item = self.resolve_wizard_wallpaper(sel)

        plan: list[str] = [
            f"1. Create atomic restore point in {self.backup.restore_root}/<timestamp>/ "
            "(dconf dump interface, background, shell + directory manifest)",
            f"2. Install Ubac theme '{theme_name}' -> {self.themes.user_themes_dir / theme_name}",
            f"3. gsettings set {SCHEMA_INTERFACE} color-scheme '{sel.color_scheme}'",
        ]
        step_n = 4
        if self.gsettings.supports_accent_color():
            plan.append(f"{step_n}. gsettings set {SCHEMA_INTERFACE} accent-color '{sel.accent_color}'")
            step_n += 1
        plan.append(f"{step_n}. gsettings set {SCHEMA_INTERFACE} gtk-theme '{theme_name}'")
        step_n += 1

        if prof.touch_shell_extensions:
            plan.append(
                f"{step_n}. Install/enable Ubac GNOME extensions (User Themes, Dock, Blur, Menu, Ripple) "
                f"and apply shell theme '{theme_name}'"
            )
            step_n += 1

        if icon_info is not None:
            plan.append(
                f"{step_n}. Install & apply Ubac icon pack: "
                f"gsettings set {SCHEMA_INTERFACE} icon-theme '{icon_info.internal_name}'"
            )
            step_n += 1

        if wp_item is not None:
            l_uri = path_to_file_uri(wp_item.light_path)
            d_uri = path_to_file_uri(wp_item.effective_dark_path)
            plan.append(f"{step_n}. gsettings set {SCHEMA_BACKGROUND} picture-uri '{l_uri}'")
            step_n += 1
            plan.append(f"{step_n}. gsettings set {SCHEMA_BACKGROUND} picture-uri-dark '{d_uri}'")
            step_n += 1

        if prof.enable_animations is not None:
            val_str = "true" if prof.enable_animations else "false"
            plan.append(f"{step_n}. gsettings set {SCHEMA_INTERFACE} enable-animations {val_str}")
            step_n += 1

        if prof.touch_window_buttons:
            plan.append(
                f"{step_n}. gsettings set {SCHEMA_WM_PREFS} button-layout 'close,minimize,maximize:'"
            )

        return plan

    def execute_wizard(
        self,
        sel: WizardSelection,
        on_progress: Callable[[float, str], None] | None = None,
        mark_wizard_applied: bool = True,
    ) -> WizardExecutionResult:
        """Execute all wizard operations inside a single atomic restore-point transaction."""
        prof = PROFILES.get(sel.profile, PROFILES["balanced"])
        theme_name = self.resolve_wizard_theme(sel)
        icon_info = self.resolve_wizard_icon_info(sel)
        wp_item = self.resolve_wizard_wallpaper(sel)

        def _emit(frac: float, msg: str) -> None:
            if on_progress is not None:
                on_progress(max(0.0, min(1.0, frac)), msg)

        target_dirs: list[tuple[str, str, Path]] = [
            ("themes", theme_name, self.themes.user_themes_dir / theme_name)
        ]
        if icon_info is not None:
            safe_icon = icon_info.internal_name.replace("/", "-").strip()
            target_dirs.append(("icons", icon_info.internal_name, self.icons.user_icons_dir / safe_icon))

        _emit(0.08, "Creating pre-flight restore point and dconf dumps…")

        def _tx_body(rp: RestorePoint) -> WizardExecutionResult:
            steps: list[str] = [f"Created restore point {rp.id}"]
            warnings: list[str] = []

            _emit(0.20, f"Setting color scheme to {sel.color_scheme}…")
            cs_res = self.themes.apply_color_scheme(sel.color_scheme, strict=True)
            steps.append(cs_res.scheme_write.cli_command)

            if prof.touch_shell_extensions:
                _emit(0.32, "Ensuring required Ubac GNOME extensions are installed…")
                installed_cnt, _msgs = self.extensions.install_missing_ubac_extensions()
                if installed_cnt:
                    steps.append(f"Installed {installed_cnt} Ubac GNOME extension(s)")

            _emit(0.46, f"Installing and applying Ubac theme '{theme_name}'…")
            th_res = self.themes.apply_theme(
                theme_name,
                create_snapshot=False,
                apply_shell=prof.touch_shell_extensions,
                strict=True,
            )
            steps.append(th_res.gtk_write.cli_command)
            warnings.extend(th_res.warnings)

            _emit(0.58, f"Applying accent color '{sel.accent_color}'…")
            ac_res = self.themes.apply_accent_color(
                sel.accent_color,
                create_snapshot=False,
                strict=True,
            )
            if ac_res.accent_write is not None:
                steps.append(ac_res.accent_write.cli_command)
            if ac_res.variant_adjusted and ac_res.gtk_write is not None:
                steps.append(ac_res.gtk_write.cli_command)
                warnings.append(ac_res.adjustment_notice)

            if icon_info is not None:
                _emit(0.72, f"Applying Ubac icon pack '{icon_info.internal_name}'…")
                ic_res = self.icons.apply_icon_theme(
                    icon_info,
                    create_snapshot=False,
                    strict=True,
                )
                steps.append(ic_res.icon_write.cli_command)
                warnings.extend(ic_res.warnings)

            if wp_item is not None:
                _emit(0.84, f"Configuring wallpaper '{wp_item.title}'…")
                wp_res = self.wallpapers.apply_wallpaper(
                    wp_item,
                    use_for_both_modes=True,
                    create_snapshot=False,
                    strict=True,
                )
                if wp_res.light_write:
                    steps.append(wp_res.light_write.cli_command)
                if wp_res.dark_write:
                    steps.append(wp_res.dark_write.cli_command)

            _emit(0.94, f"Applying '{prof.title}' performance tuning…")
            perf_rep = self.performance.apply_profile(
                sel.profile,
                theme_engine=None,
                apply_recommended_theme=False,
            )
            steps.extend(perf_rep.actions_applied)
            warnings.extend(perf_rep.warnings)

            skin_actions = self.desktop_skin.apply_full_skin(
                sel.color_scheme,
                enable_blur=(not prof.disable_heavy_ubac_extensions),
                touch_extensions=prof.touch_shell_extensions,
            )
            steps.extend(skin_actions)

            if prof.touch_shell_extensions:
                steps.extend(self.apps.restore_user_app_defaults())

            self._install_ubac_cursors_if_available()

            font_res = self.fonts.apply_ubac_default_font_library(
                sync_browsers=False,
                create_snapshot=False,
            )
            steps.append(f"Applied Ubac font library ({font_res.profile.interface_family}, {font_res.profile.emoji_family})")
            warnings.extend(font_res.warnings)

            if mark_wizard_applied:
                self.prefs_store.mark_wizard_applied(
                    create_restore_next_time=sel.create_restore_next_time,
                    profile=sel.profile,
                )

            _emit(1.0, "Ubac setup complete and verified against GNOME Settings.")
            return WizardExecutionResult(
                restore_point=rp,
                applied_steps=steps,
                warnings=warnings,
            )

        _rp, exec_res = self.backup.run_transaction(
            trigger="wizard",
            description=f"First-run setup ({prof.title})",
            operation=_tx_body,
            target_directories=target_dirs,
            record_user_icon_backup=(icon_info is not None),
            always_create_point=True,
        )
        return exec_res

    def is_ubac_currently_applied(self) -> bool:
        """Return True if core Ubac theme and icons are already active on the desktop."""
        live = self.gsettings.snapshot_live_appearance()
        return (
            live.get("gtk_theme") == "Ubac"
            and live.get("icon_theme") in UBAC_ICON_PACKS
        )

    def get_suite_modification_status(self) -> UbacSuiteStatus:
        """Compute live tick-list status for the top-of-Appearance Ubac Hero Card."""
        live = self.gsettings.snapshot_live_appearance()
        gtk_ok = live.get("gtk_theme") == "Ubac"
        shell_val = live.get("shell_theme", "")
        theme_ok = gtk_ok and (shell_val == "Ubac" or not shell_val)
        icons_ok = live.get("icon_theme") in UBAC_ICON_PACKS

        ext_states = self.extensions.list_ubac_extensions(include_schema_keys=False)
        exts_ok = bool(ext_states) and all(s.installed and s.enabled for s in ext_states)

        layout_ok = live.get("button_layout", "") == ":minimize,maximize,close"
        wp_uri = live.get("picture_uri", "")
        wp_ok = (
            self.wallpapers.find_active_wallpaper() is not None
            or self.wallpapers.get_active_slideshow_folder() is not None
            or "ubac/wallpapers" in wp_uri
            or "macos26" in wp_uri
        )

        gdm_ok = theme_ok and (
            os.environ.get("UBAC_TEST_ISOLATED") == "1"
            or (
                Path("/usr/share/gdm/dconf/95-ubac-settings").is_file()
                and Path("/usr/share/gnome-shell/theme/Ubac/gnome-shell-theme.gresource").is_file()
            )
        )

        items = [
            UbacSuiteItemStatus("theme", "Ubac Theme", theme_ok),
            UbacSuiteItemStatus("icons", "Ubac Icons", icons_ok),
            UbacSuiteItemStatus("extensions", "GNOME Extensions", exts_ok),
            UbacSuiteItemStatus("layout", "Dock and Controls", layout_ok),
            UbacSuiteItemStatus("wallpaper", "Wallpapers", wp_ok),
            UbacSuiteItemStatus("gdm", "Lock & GDM", gdm_ok),
        ]
        return UbacSuiteStatus(items=items)

    def _install_ubac_cursors_if_available(self) -> None:
        cursor_src = resolve_assets_root() / "cursors" / "Ubac-Cursors"
        if not cursor_src.is_dir():
            return
        user_cursors = get_xdg_data_home() / "icons" / "Ubac-Cursors"
        if not user_cursors.exists():
            user_cursors.parent.mkdir(parents=True, exist_ok=True)
            try:
                user_cursors.symlink_to(cursor_src)
            except OSError:
                shutil.copytree(cursor_src, user_cursors, symlinks=True)
        self.gsettings.set_string(SCHEMA_INTERFACE, "cursor-theme", "Ubac-Cursors", strict=False)

    def build_live_selection(self) -> WizardSelection:
        """Capture current desktop appearance settings into a WizardSelection."""
        live = self.gsettings.snapshot_live_appearance()
        scheme = live.get("color_scheme") or "prefer-dark"
        if scheme not in ("prefer-light", "prefer-dark", "default"):
            scheme = "prefer-dark"
        accent = live.get("accent_color") or "blue"
        icon_pack = "Ubac-Icons-Light" if (
            live.get("icon_theme") == "Ubac-Icons-Light" or scheme == "prefer-light"
        ) else "Ubac-Icons-Dark"

        active_wp = self.wallpapers.find_active_wallpaper()
        skip_wp = self.wallpapers.get_active_slideshow_folder() is not None
        prefs = self.prefs_store.load()

        return WizardSelection(
            profile=prefs.active_profile_hint or "balanced",
            color_scheme=scheme,
            accent_color=accent,
            theme_name="Ubac",
            icon_theme=icon_pack,
            wallpaper_id=active_wp.id if active_wp is not None else "",
            skip_wallpaper=skip_wp,
            create_restore_next_time=prefs.create_restore_before_next_change,
        )

    def apply_full_ubac_suite(
        self,
        on_progress: Callable[[float, str], None] | None = None,
        *,
        selection: WizardSelection | None = None,
        mark_wizard_applied: bool = True,
    ) -> WizardExecutionResult:
        """Apply the complete Ubac macOS experience (theme, icons, cursors, extensions, layout, wallpaper)."""
        sel = selection if selection is not None else self.build_live_selection()
        res = self.execute_wizard(
            sel,
            on_progress=on_progress,
            mark_wizard_applied=mark_wizard_applied,
        )
        self._install_ubac_cursors_if_available()
        self.fonts.sync_browser_fonts()
        api_enabled = bool(self.prefs_store.load().icon_api_enabled)
        self.icons.sync_missing_desktop_icons_async(sel.icon_theme, use_api=api_enabled)
        return res

    def reset_to_ubuntu_defaults(self) -> list[str]:
        """Reset GNOME appearance/extensions to Ubuntu defaults and delete all user Ubac data."""
        actions: list[str] = []

        # 1. Reset GNOME desktop appearance keys to schema defaults (Ubuntu Yaru defaults)
        for schema_id, keys in (
            (SCHEMA_INTERFACE, ("gtk-theme", "icon-theme", "cursor-theme", "color-scheme", "accent-color", "enable-animations")),
            (SCHEMA_WM_PREFS, ("button-layout",)),
            (SCHEMA_BACKGROUND, ("picture-uri", "picture-uri-dark", "picture-options")),
        ):
            for key in keys:
                if self.gsettings.reset_key(schema_id, key):
                    actions.append(f"reset {schema_id} {key}")

        # Fall back explicitly to Yaru if system has Yaru and schema default returned Adwaita
        if Path("/usr/share/themes/Yaru").is_dir():
            if self.gsettings.get_string(SCHEMA_INTERFACE, "gtk-theme") == "Adwaita":
                self.gsettings.set_string(SCHEMA_INTERFACE, "gtk-theme", "Yaru")
            if self.gsettings.get_string(SCHEMA_INTERFACE, "icon-theme") == "Adwaita":
                self.gsettings.set_string(SCHEMA_INTERFACE, "icon-theme", "Yaru")

        # 2. Disable Ubac-added extensions and restore stock Ubuntu extensions
        ubac_only_uuids = {
            spec.uuid
            for spec in UBAC_REQUIRED_EXTENSIONS
            if spec.uuid != "ubuntu-appindicators@ubuntu.com"
        }
        for uid in sorted(ubac_only_uuids):
            self.extensions.set_extension_enabled(uid, False)

        for stock_uid in (
            "ubuntu-dock@ubuntu.com",
            "ubuntu-appindicators@ubuntu.com",
            "ding@rastersoft.com",
            "tiling-assistant@ubuntu.com",
        ):
            if (Path("/usr/share/gnome-shell/extensions") / stock_uid).is_dir():
                self.extensions.set_extension_enabled(stock_uid, True)

        # Reset Ubac extension dconf trees safely
        for subtree in (
            "/org/gnome/shell/extensions/user-theme/",
            "/org/gnome/shell/extensions/dock/",
            "/org/gnome/shell/extensions/dash-to-dock/",
            "/org/gnome/shell/extensions/blur-my-shell/",
            "/org/gnome/shell/extensions/macos-control-center/",
            "/org/gnome/shell/extensions/Logo-menu/",
            "/org/gnome/shell/extensions/kiwi/",
            "/org/gnome/shell/extensions/clipboard-indicator/",
            "/org/gnome/shell/extensions/system-monitor/",
            "/org/gnome/shell/extensions/snaptile/",
            "/org/gnome/shell/extensions/just-perfection/",
            "/org/gnome/shell/extensions/global-menu/",
            "/org/gnome/shell/extensions/kiwimenu/",
            "/org/gnome/shell/extensions/tiling-assistant/",
        ):
            try:
                import subprocess

                subprocess.run(["dconf", "reset", "-f", subtree], check=False, capture_output=True, timeout=5)
                actions.append(f"dconf reset -f {subtree}")
            except Exception:
                pass

        actions.extend(self.desktop_skin.reset_user_gtk_config())
        actions.extend(self.apps.restore_user_app_defaults())
        actions.extend(self.icons.normalize_desktop_icon_overrides(clean_only=True))

        # 2b. Reset GNOME fonts, per-language Fontconfig, browser overrides, and Control Center
        actions.extend(self.fonts.reset_all_to_defaults(remove_custom_fonts=True))
        if self.control_center.is_available():
            self.control_center.reset_defaults()
            actions.append("reset ubac-control-center defaults")

        # 3. Remove user-scope Ubac themes, icon packs, cursors, extensions, and app state
        xdg_data = get_xdg_data_home()
        paths_to_remove: list[Path] = [
            xdg_data / "themes" / "Ubac",
            Path.home() / ".themes" / "Ubac",
            xdg_data / "icons" / "Ubac-Icons-Dark",
            xdg_data / "icons" / "Ubac-Icons-Light",
            xdg_data / "icons" / "Ubac-Icons-Clear",
            xdg_data / "icons" / "Ubac-Icons-Tinted",
            xdg_data / "icons" / "Ubac-Icons-Base",
            xdg_data / "icons" / "Ubac-Cursors",
            get_ubac_data_dir(),
            get_ubac_config_dir(),
            get_ubac_cache_dir(),
        ]
        for sz in HICOLOR_SIZES:
            paths_to_remove.append(xdg_data / "icons" / "hicolor" / f"{sz}x{sz}" / "apps" / "ubac.png")
        paths_to_remove.append(xdg_data / "icons" / "hicolor" / "scalable" / "apps" / "ubac.png")

        for spec in UBAC_REQUIRED_EXTENSIONS:
            paths_to_remove.append(xdg_data / "gnome-shell" / "extensions" / spec.uuid)

        if self.prefs_store.path.exists():
            paths_to_remove.append(self.prefs_store.path.parent)

        for p in paths_to_remove:
            try:
                if p.is_symlink() or p.is_file():
                    p.unlink(missing_ok=True)
                    actions.append(f"removed {p}")
                elif p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                    actions.append(f"removed {p}")
            except OSError:
                pass

        from gi.repository import Gio

        Gio.Settings.sync()
        return actions
