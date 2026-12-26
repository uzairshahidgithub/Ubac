"""Desktop Skin Orchestrator (`DesktopSkinManager`) for macOS 26 Tahoe aesthetics.

Coordinates GNOME Shell & GTK desktop parameters authoritatively via GSettings/dconf:
- Dock spacing, size, running dots, separation, and Light/Dark glass transparency
- Top Status Bar transparency on Home, icon sizing, and tight indicator spacing
- Blur my Shell Light/Dark auto pipelines for Dock, Panel, App Folders, Popups, and Apps
- Parallel tiled window gaps & animation spacing via Tiling Assistant + Mutter
- Live GTK3 & GTK4 user CSS Light/Dark synchronization
"""

from __future__ import annotations

from pathlib import Path
import shutil

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from prefs import get_xdg_config_home, resolve_assets_root  # noqa: E402
from system.gsettings_ctl import GSettingsController  # noqa: E402

SCHEMA_NIRO_DOCK = "org.gnome.shell.extensions.dock"
SCHEMA_DTD = "org.gnome.shell.extensions.dash-to-dock"
SCHEMA_BMS = "org.gnome.shell.extensions.blur-my-shell"
SCHEMA_BMS_DOCK = "org.gnome.shell.extensions.blur-my-shell.dash-to-dock"
SCHEMA_BMS_PANEL = "org.gnome.shell.extensions.blur-my-shell.panel"
SCHEMA_BMS_APPFOLDER = "org.gnome.shell.extensions.blur-my-shell.appfolder"
SCHEMA_BMS_POPUP = "org.gnome.shell.extensions.blur-my-shell.popup"
SCHEMA_BMS_OVERVIEW = "org.gnome.shell.extensions.blur-my-shell.overview"
SCHEMA_BMS_APPS = "org.gnome.shell.extensions.blur-my-shell.applications"
SCHEMA_MACOS_CC = "org.gnome.shell.extensions.macos-control-center"
SCHEMA_MACOS_CC_GLASS = "org.gnome.shell.extensions.macos-control-center.glass"
SCHEMA_MACOS_CC_WIDGETS = "org.gnome.shell.extensions.macos-control-center.widgets"
SCHEMA_LOGO_MENU = "org.gnome.shell.extensions.logo-menu"
SCHEMA_KIWI_MAIN = "org.gnome.shell.extensions.kiwi"
SCHEMA_UBAC_CC = "org.gnome.shell.extensions.ubac-control-center"
SCHEMA_CLIPBOARD = "org.gnome.shell.extensions.clipboard-indicator"
SCHEMA_SYSMON = "org.gnome.shell.extensions.system-monitor"
SCHEMA_SNAPTILE = "org.gnome.shell.extensions.snaptile"
SCHEMA_TILING = "org.gnome.shell.extensions.tiling-assistant"
SCHEMA_MUTTER = "org.gnome.mutter"

SCHEMA_PTYXIS = "org.gnome.Ptyxis"
SCHEMA_TEXT_EDITOR = "org.gnome.TextEditor"

_UBAC_MARKER_COMMENT = "/* UBAC-MANAGED-GTK-SKIN */"

# Blur my Shell Applications component exclusions (case-insensitive wildcards):
# blur every desktop application EXCEPT IDEs/code editors, web browsers, and desktop helpers.
UBAC_APPS_BLUR_BLACKLIST: tuple[str, ...] = (
    # Browsers & web shells
    "brave*",
    "google-chrome*",
    "chromium*",
    "chrome-*",
    "crx_*",
    "firefox*",
    "microsoft-edge*",
    "msedge*",
    "vivaldi*",
    "opera*",
    "zen*",
    "floorp*",
    "librewolf*",
    "waterfox*",
    "thorium*",
    "tor-browser*",
    "tor browser*",
    "torbrowser*",
    "epiphany*",
    "org.gnome.Epiphany",
    "falkon*",
    "midori*",
    "safari*",
    # IDEs & code editors
    "code",
    "code-*",
    "code_*",
    "*vscode*",
    "codeblocks*",
    "codium*",
    "cursor*",
    "windsurf*",
    "antigravity*",
    "positron*",
    "trae*",
    "jetbrains-*",
    "*pycharm*",
    "*intellij*",
    "*webstorm*",
    "*clion*",
    "*goland*",
    "*phpstorm*",
    "*rubymine*",
    "*rider*",
    "*datagrip*",
    "*rustrover*",
    "*dataspell*",
    "*fleet*",
    "*android-studio*",
    "sublime_text",
    "sublime*",
    "dev.zed.Zed",
    "zed*",
    "org.gnome.Builder",
    "gnome-builder*",
    "eclipse*",
    "netbeans*",
    "qtcreator*",
    "kdevelop*",
    "geany*",
    "neovide*",
    "emacs*",
    "godot*",
    "spyder*",
    "rstudio*",
    "thonny*",
    # Desktop dock / HUD helpers
    "Plank",
    "Conky",
)


def _build_tahoe_blur_pipelines_variant() -> GLib.Variant:
    """Build Blur my Shell v15 pipeline dictionary with high-transparency Light & Dark glass."""
    def _blur_fx(fx_id: str, radius: int, brightness: float) -> GLib.Variant:
        return GLib.Variant(
            "a{sv}",
            {
                "type": GLib.Variant("s", "dual_kawase_blur"),
                "id": GLib.Variant("s", fx_id),
                "params": GLib.Variant(
                    "a{sv}",
                    {
                        "unscaled_radius": GLib.Variant("i", int(radius)),
                        "brightness": GLib.Variant("d", float(brightness)),
                    },
                ),
            },
        )

    def _color_fx(fx_id: str, rgba: tuple[float, float, float, float], blend_mode: int | None = None) -> GLib.Variant:
        params: dict[str, GLib.Variant] = {
            "color": GLib.Variant("(dddd)", rgba),
        }
        if blend_mode is not None:
            params["blend_mode"] = GLib.Variant("i", int(blend_mode))
        return GLib.Variant(
            "a{sv}",
            {
                "type": GLib.Variant("s", "color"),
                "id": GLib.Variant("s", fx_id),
                "params": GLib.Variant("a{sv}", params),
            },
        )

    def _pipe(name: str, fx_list: list[GLib.Variant]) -> dict[str, GLib.Variant]:
        return {
            "name": GLib.Variant("s", name),
            "effects": GLib.Variant("av", fx_list),
        }

    pipelines = {
        "pipeline_default": _pipe(
            "Default",
            [_blur_fx("effect_000000000000", 28, 0.62)],
        ),
        "pipeline_default_light": _pipe(
            "Default (Light mode)",
            [_blur_fx("effect_default_light_blur", 26, 0.96)],
        ),
        "pipeline_panel": _pipe(
            "Panel clear",
            [_blur_fx("effect_panel_clear_blur", 26, 1.0)],
        ),
        "pipeline_panel_light": _pipe(
            "Panel Light",
            [
                _blur_fx("effect_panel_light_blur", 26, 1.0),
                _color_fx("effect_panel_light_color", (1.0, 1.0, 1.0, 0.30), blend_mode=0),
            ],
        ),
        "pipeline_dock": _pipe(
            "Dock Dark Glass",
            [
                _blur_fx("effect_dock_blur", 24, 0.88),
            ],
        ),
        "pipeline_dock_light": _pipe(
            "Dock Light Liquid Glass",
            [
                _blur_fx("effect_dock_light_blur", 24, 1.0),
            ],
        ),
        "pipeline_apps": _pipe(
            "Applications Dark",
            [
                _blur_fx("effect_apps_blur", 24, 0.78),
            ],
        ),
        "pipeline_apps_light": _pipe(
            "Applications Light",
            [
                _blur_fx("effect_apps_light_blur", 24, 0.98),
            ],
        ),
    }
    return GLib.Variant("a{sa{sv}}", pipelines)


class DesktopSkinManager:
    """Applies unified Light/Dark macOS 26 Tahoe shell, dock, blur, tiling, and GTK parameters."""

    def __init__(self, gsettings_ctl: GSettingsController) -> None:
        self._gs = gsettings_ctl

    def _safe_set_bool(self, schema: str, key: str, val: bool) -> None:
        if self._gs.has_schema(schema, key):
            self._gs.set_boolean(schema, key, val)

    def _safe_set_int(self, schema: str, key: str, val: int) -> None:
        if self._gs.has_schema(schema, key):
            self._gs.set_int(schema, key, val)

    def _safe_set_double(self, schema: str, key: str, val: float) -> None:
        if self._gs.has_schema(schema, key):
            self._gs.set_double(schema, key, val)

    def _safe_set_str(self, schema: str, key: str, val: str) -> None:
        if self._gs.has_schema(schema, key):
            self._gs.set_string(schema, key, val)

    def _safe_set_strv(self, schema: str, key: str, val: list[str]) -> None:
        if self._gs.has_schema(schema, key):
            self._gs.set_strv(schema, key, val)

    def sync_user_gtk_config(self, color_scheme: str) -> list[str]:
        """Synchronize `~/.config/gtk-4.0` and `~/.config/gtk-3.0` to match Ubac Light/Dark mode."""
        actions: list[str] = []
        theme_dir = resolve_assets_root() / "themes" / "Ubac"
        gtk4_src = theme_dir / "gtk-4.0"
        gtk3_src = theme_dir / "gtk-3.0"
        if not gtk4_src.is_dir():
            return actions

        is_dark = color_scheme == "prefer-dark"
        cfg_root = get_xdg_config_home()
        gtk4_cfg = cfg_root / "gtk-4.0"
        gtk3_cfg = cfg_root / "gtk-3.0"
        gtk4_cfg.mkdir(parents=True, exist_ok=True)
        gtk3_cfg.mkdir(parents=True, exist_ok=True)

        import re as _re
        _kiwi_re = _re.compile(
            r"/\* Kiwi \(is not Apple\) - managed imports: begin \*/[\s\S]*?/\* Kiwi \(is not Apple\) - managed imports: end \*/\n?",
        )

        light_css = gtk4_src / "gtk.css"
        dark_css = gtk4_src / "gtk-dark.css"
        chosen_css = dark_css if is_dark else light_css
        if chosen_css.is_file():
            content = _kiwi_re.sub("", chosen_css.read_text(encoding="utf-8", errors="ignore")).lstrip("\n")
            if _UBAC_MARKER_COMMENT not in content:
                content = f"{_UBAC_MARKER_COMMENT}\n{content}"
            (gtk4_cfg / "gtk.css").write_text(content, encoding="utf-8")
            actions.append(f"Synced gtk-4.0/gtk.css ({'Dark' if is_dark else 'Light'})")
        if dark_css.is_file():
            d_content = dark_css.read_text(encoding="utf-8", errors="ignore")
            if _UBAC_MARKER_COMMENT not in d_content:
                d_content = f"{_UBAC_MARKER_COMMENT}\n{d_content}"
            (gtk4_cfg / "gtk-dark.css").write_text(d_content, encoding="utf-8")

        for sub_dir in ("assets", "windows-assets"):
            src_sub = gtk4_src / sub_dir
            dst_sub = gtk4_cfg / sub_dir
            if src_sub.is_dir() and not dst_sub.exists():
                try:
                    dst_sub.symlink_to(src_sub)
                except OSError:
                    shutil.copytree(src_sub, dst_sub, symlinks=True)

        if gtk3_src.is_dir():
            src3 = (gtk3_src / "gtk-dark.css") if is_dark else (gtk3_src / "gtk.css")
            if src3.is_file():
                c3 = src3.read_text(encoding="utf-8", errors="ignore")
                if _UBAC_MARKER_COMMENT not in c3:
                    c3 = f"{_UBAC_MARKER_COMMENT}\n{c3}"
                (gtk3_cfg / "gtk.css").write_text(c3, encoding="utf-8")

        prefer_val = "1" if is_dark else "0"
        ini_txt = f"[Settings]\ngtk-application-prefer-dark-theme={prefer_val}\n"
        (gtk4_cfg / "settings.ini").write_text(ini_txt, encoding="utf-8")
        (gtk3_cfg / "settings.ini").write_text(ini_txt, encoding="utf-8")
        return actions

    def reset_user_gtk_config(self) -> list[str]:
        """Remove Ubac-managed overrides from `~/.config/gtk-3.0` and `~/.config/gtk-4.0`."""
        removed: list[str] = []
        cfg_root = get_xdg_config_home()
        for rel in (
            "gtk-4.0/gtk.css",
            "gtk-4.0/gtk-dark.css",
            "gtk-4.0/settings.ini",
            "gtk-3.0/gtk.css",
            "gtk-3.0/settings.ini",
        ):
            p = cfg_root / rel
            if p.is_file():
                try:
                    txt = p.read_text(encoding="utf-8", errors="ignore")
                    if _UBAC_MARKER_COMMENT in txt or p.name == "settings.ini":
                        p.unlink(missing_ok=True)
                        removed.append(str(p))
                except OSError:
                    pass
        for rel_dir in ("gtk-4.0/assets", "gtk-4.0/windows-assets"):
            d = cfg_root / rel_dir
            if d.is_symlink():
                d.unlink(missing_ok=True)
                removed.append(str(d))
        return removed

    def sync_ptyxis_and_editor_style(self, color_scheme: str) -> list[str]:
        """Synchronize native Ptyxis Terminal & GNOME Text Editor Light/Dark settings to match Ubac."""
        actions: list[str] = []
        if self._gs.has_schema(SCHEMA_PTYXIS, "interface-style"):
            val = "dark" if color_scheme == "prefer-dark" else ("light" if color_scheme == "prefer-light" else "system")
            self._gs.set_string(SCHEMA_PTYXIS, "interface-style", val, strict=False)
            actions.append(f"Set Ptyxis interface-style to {val}")
        if self._gs.has_schema(SCHEMA_TEXT_EDITOR, "style-variant"):
            val = "dark" if color_scheme == "prefer-dark" else ("light" if color_scheme == "prefer-light" else "follow")
            self._gs.set_string(SCHEMA_TEXT_EDITOR, "style-variant", val, strict=False)
            actions.append(f"Set Text Editor style-variant to {val}")
        return actions

    def configure_dock(self, is_dark: bool, enable_blur: bool = True) -> None:
        """Configure Official Ubuntu Dock (dash-to-dock) as a fast macOS 26 floating Liquid Glass dock."""
        self._safe_set_str(SCHEMA_DTD, "dock-position", "BOTTOM")
        self._safe_set_bool(SCHEMA_DTD, "extend-height", False)
        self._safe_set_bool(SCHEMA_DTD, "dock-fixed", False)
        self._safe_set_bool(SCHEMA_DTD, "intellihide", True)
        self._safe_set_str(SCHEMA_DTD, "intellihide-mode", "ALL_WINDOWS")
        self._safe_set_bool(SCHEMA_DTD, "autohide", True)
        self._safe_set_bool(SCHEMA_DTD, "autohide-in-fullscreen", True)
        self._safe_set_bool(SCHEMA_DTD, "require-pressure-to-show", False)
        self._safe_set_double(SCHEMA_DTD, "show-delay", 0.0)
        self._safe_set_double(SCHEMA_DTD, "hide-delay", 0.12)
        self._safe_set_bool(SCHEMA_DTD, "always-center-icons", True)
        self._safe_set_bool(SCHEMA_DTD, "icon-size-fixed", True)
        self._safe_set_int(SCHEMA_DTD, "dash-max-icon-size", 50)
        self._safe_set_bool(SCHEMA_DTD, "apply-custom-theme", False)
        self._safe_set_bool(SCHEMA_DTD, "custom-theme-shrink", False)
        self._safe_set_str(SCHEMA_DTD, "running-indicator-style", "DEFAULT")
        self._safe_set_bool(SCHEMA_DTD, "running-indicator-dominant-color", False)
        self._safe_set_str(SCHEMA_DTD, "click-action", "focus-or-appspread")
        self._safe_set_str(SCHEMA_DTD, "scroll-action", "switch-workspace")
        self._safe_set_bool(SCHEMA_DTD, "show-favorites", True)
        self._safe_set_bool(SCHEMA_DTD, "show-running", True)
        self._safe_set_bool(SCHEMA_DTD, "show-mounts", True)
        self._safe_set_bool(SCHEMA_DTD, "show-mounts-only-mounted", True)
        self._safe_set_bool(SCHEMA_DTD, "show-trash", True)
        self._safe_set_bool(SCHEMA_DTD, "show-show-apps-button", False)
        self._safe_set_bool(SCHEMA_DTD, "show-apps-at-top", False)
        self._safe_set_bool(SCHEMA_DTD, "show-windows-preview", False)
        self._safe_set_double(SCHEMA_DTD, "animation-time", 0.14)
        self._safe_set_str(SCHEMA_DTD, "transparency-mode", "DEFAULT" if enable_blur else "FIXED")
        self._safe_set_double(SCHEMA_DTD, "background-opacity", 0.24 if is_dark else 0.20)
        self._safe_set_bool(SCHEMA_DTD, "custom-background-color", not enable_blur)
        self._safe_set_str(
            SCHEMA_DTD,
            "background-color",
            "rgb(26,28,36)" if is_dark else "rgb(255,255,255)",
        )

    def configure_blur_my_shell(self, enable_blur: bool = True, is_dark: bool | None = None) -> None:
        """Configure Blur my Shell automatic Light/Dark Liquid Glass pipelines."""
        if self._gs.has_schema(SCHEMA_BMS, "pipelines"):
            settings = self._gs.get_settings(SCHEMA_BMS)
            settings.set_value("pipelines", _build_tahoe_blur_pipelines_variant())
        self._safe_set_int(SCHEMA_BMS, "sigma", 5)
        self._safe_set_bool(SCHEMA_BMS, "power-saver", True)

        # Disable Blur my Shell's overall dash-to-dock component so Ubuntu Dock's own
        # rounded-pill Liquid Glass blur (`dockBlur.js`) renders with exact corner cutouts.
        self._safe_set_bool(SCHEMA_BMS_DOCK, "blur", False)
        self._safe_set_bool(SCHEMA_BMS_DOCK, "override-background", False)
        self._safe_set_int(
            SCHEMA_BMS_DOCK,
            "style-dash-to-dock",
            3 if is_dark is None else (2 if is_dark else 1),
        )
        self._safe_set_bool(SCHEMA_BMS_DOCK, "pipeline-auto-mode", True)
        if is_dark is not None:
            self._safe_set_str(
                SCHEMA_BMS_DOCK,
                "pipeline",
                "pipeline_dock" if is_dark else "pipeline_dock_light",
            )
        self._safe_set_str(SCHEMA_BMS_DOCK, "pipeline-light", "pipeline_dock_light")
        self._safe_set_str(SCHEMA_BMS_DOCK, "pipeline-dark", "pipeline_dock")
        self._safe_set_int(SCHEMA_BMS_DOCK, "sigma", 6)
        self._safe_set_bool(SCHEMA_BMS_DOCK, "static-blur", False)
        self._safe_set_bool(SCHEMA_BMS_DOCK, "unblur-in-overview", False)

        # Panel / Status Bar: Transparent on empty Home desktop, always blurred when any window opens
        self._safe_set_bool(SCHEMA_BMS_PANEL, "blur", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "override-background", True)
        self._safe_set_int(SCHEMA_BMS_PANEL, "style-panel", 2)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "override-background-dynamically", True)
        self._safe_set_int(SCHEMA_BMS_PANEL, "override-background-dynamically-mode", 0)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "force-light-text", True)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "gradient-panel", False)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "unblur-in-overview", True)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_PANEL, "pipeline-light", "pipeline_panel_light")
        self._safe_set_str(SCHEMA_BMS_PANEL, "pipeline-dark", "pipeline_panel")
        self._safe_set_double(SCHEMA_BMS_PANEL, "brightness", 1.0)
        self._safe_set_int(SCHEMA_BMS_PANEL, "corner-radius", 0)
        self._safe_set_int(SCHEMA_BMS_PANEL, "sigma", 4)

        # App Folder Dialog blur + Light/Dark readable text
        self._safe_set_bool(SCHEMA_BMS_APPFOLDER, "blur", enable_blur)
        self._safe_set_int(SCHEMA_BMS_APPFOLDER, "style-dialogs", 4)  # Automatic Light/Dark
        self._safe_set_bool(SCHEMA_BMS_APPFOLDER, "blur-behind-folders", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_APPFOLDER, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_APPFOLDER, "pipeline-light", "pipeline_default_light")
        self._safe_set_str(SCHEMA_BMS_APPFOLDER, "pipeline-dark", "pipeline_default")
        self._safe_set_int(SCHEMA_BMS_APPFOLDER, "sigma", 5)

        # Native GNOME Quick Settings, Notification Center, Menus, OSD & Dialog popups: blur all popups cleanly
        self._safe_set_bool(SCHEMA_BMS_POPUP, "blur", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_POPUP, "override-background", True)
        self._safe_set_bool(SCHEMA_BMS_POPUP, "preserve-shell-theme", False)
        self._safe_set_int(SCHEMA_BMS_POPUP, "style-popup", 3)  # Automatic Light/Dark
        self._safe_set_bool(SCHEMA_BMS_POPUP, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_POPUP, "pipeline-light", "pipeline_default_light")
        self._safe_set_str(SCHEMA_BMS_POPUP, "pipeline-dark", "pipeline_default")
        for pkey, bval in (
            ("blur-quick-settings", enable_blur),
            ("blur-menus", enable_blur),
            ("blur-calendar", enable_blur),
            ("blur-notifications", enable_blur),
            ("blur-osds", enable_blur),
            ("blur-dialogs", enable_blur),
            ("blur-submenus", enable_blur),
            ("blur-behind-dialogs", enable_blur),
        ):
            self._safe_set_bool(SCHEMA_BMS_POPUP, pkey, bval)
        self._safe_set_int(SCHEMA_BMS_POPUP, "quick-settings-corner-radius", 24)
        self._safe_set_int(SCHEMA_BMS_POPUP, "menu-corner-radius", 16)
        self._safe_set_int(SCHEMA_BMS_POPUP, "calendar-corner-radius", 22)
        self._safe_set_int(SCHEMA_BMS_POPUP, "dialog-corner-radius", 20)
        self._safe_set_int(SCHEMA_BMS_POPUP, "notification-corner-radius", 18)

        # Overview
        self._safe_set_bool(SCHEMA_BMS_OVERVIEW, "blur", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_OVERVIEW, "override-overview-component-style", True)
        self._safe_set_int(SCHEMA_BMS_OVERVIEW, "style-components", 4)
        self._safe_set_bool(SCHEMA_BMS_OVERVIEW, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_OVERVIEW, "pipeline-light", "pipeline_default_light")
        self._safe_set_str(SCHEMA_BMS_OVERVIEW, "pipeline-dark", "pipeline_default")
        self._safe_set_int(SCHEMA_BMS_OVERVIEW, "workspace-corner-radius", 26)

        # Application window blur: allow all apps except IDEs and web browsers (single-pass SDF corners)
        self._safe_set_bool(SCHEMA_BMS_APPS, "blur", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_APPS, "enable-all", True)
        self._safe_set_strv(SCHEMA_BMS_APPS, "blacklist", list(UBAC_APPS_BLUR_BLACKLIST))
        self._safe_set_bool(SCHEMA_BMS_APPS, "static-blur", False)
        self._safe_set_bool(SCHEMA_BMS_APPS, "pipeline-auto-mode", True)
        if is_dark is not None:
            self._safe_set_str(
                SCHEMA_BMS_APPS,
                "pipeline",
                "pipeline_apps" if is_dark else "pipeline_apps_light",
            )
        self._safe_set_str(SCHEMA_BMS_APPS, "pipeline-light", "pipeline_apps_light")
        self._safe_set_str(SCHEMA_BMS_APPS, "pipeline-dark", "pipeline_apps")
        self._safe_set_int(SCHEMA_BMS_APPS, "corner-radius", 22)
        self._safe_set_int(SCHEMA_BMS_APPS, "rounded-corners", 0)
        self._safe_set_bool(SCHEMA_BMS_APPS, "corner-when-maximized", False)
        self._safe_set_bool(SCHEMA_BMS_APPS, "dynamic-opacity", False)
        self._safe_set_int(SCHEMA_BMS_APPS, "opacity", 228)
        self._safe_set_bool(SCHEMA_BMS_APPS, "unblur-when-fullscreen", True)
        self._safe_set_bool(SCHEMA_BMS_APPS, "blur-on-overview", False)
        self._safe_set_bool(SCHEMA_BMS_APPS, "blur-menus", False)

    def configure_status_bar_and_tiling(self, enable_blur: bool = True) -> None:
        """Align Logo Menu, Kiwi, Clipboard Indicator, System Monitor, and default GNOME tiling without conflicts."""
        # 1. Logo Menu (Ubuntu symbolic icon at top-left, macOS-style system menu)
        # Index 5 in Logo Menu Constants.SymbolicDistroIcons is /Resources/ubuntu-logo-symbolic.svg
        self._safe_set_int(SCHEMA_LOGO_MENU, "menu-button-icon-image", 5)
        self._safe_set_bool(SCHEMA_LOGO_MENU, "symbolic-icon", True)
        self._safe_set_bool(SCHEMA_LOGO_MENU, "use-custom-icon", False)
        self._safe_set_int(SCHEMA_LOGO_MENU, "menu-button-icon-size", 16)
        self._safe_set_bool(SCHEMA_LOGO_MENU, "show-activities-button", False)
        self._safe_set_bool(SCHEMA_LOGO_MENU, "hide-icon-shadow", False)
        self._safe_set_bool(SCHEMA_LOGO_MENU, "show-power-options", True)
        self._safe_set_bool(SCHEMA_LOGO_MENU, "show-lockscreen", True)
        self._safe_set_bool(SCHEMA_LOGO_MENU, "hide-forcequit", False)
        self._safe_set_bool(SCHEMA_LOGO_MENU, "hide-softwarecentre", False)
        terminal_cmd = "ptyxis" if shutil.which("ptyxis") else "gnome-terminal"
        software_cmd = "snap-store" if (shutil.which("snap-store") or Path("/snap/bin/snap-store").exists()) else "gnome-software"
        self._safe_set_str(SCHEMA_LOGO_MENU, "menu-button-terminal", terminal_cmd)
        self._safe_set_str(SCHEMA_LOGO_MENU, "menu-button-extensions-app", "ubac.desktop")
        self._safe_set_str(SCHEMA_LOGO_MENU, "menu-button-software-center", software_cmd)
        self._safe_set_str(SCHEMA_LOGO_MENU, "menu-button-system-monitor", "gnome-system-monitor")

        # 2. Kiwi (is not Apple) - harmonious macOS polish without DND/Dock/left-button conflicts
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "hide-activities-button", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "show-window-title", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "show-window-subtitle", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "show-window-title-icon", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "move-calendar-right", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "keep-notification-panel", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "custom-dnd-button", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "overview-wallpaper-background", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "overview-seamless-zoom", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "transparent-move", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "panel-transparency", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "panel-styling", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "dock-styling", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "dock-blur", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "enable-app-window-buttons", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "show-window-controls", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "popup-menu-styling", False)

        # 2b. Ubac Control Center (modifies native GNOME Quick Settings cleanly + Separate Notification Layer)
        self._safe_set_bool(SCHEMA_UBAC_CC, "focus-tint", True)
        self._safe_set_bool(SCHEMA_UBAC_CC, "smooth-animations", enable_blur)
        self._safe_set_bool(SCHEMA_UBAC_CC, "sync-ubac-icons-on-dark-mode", True)
        self._safe_set_bool(SCHEMA_UBAC_CC, "backdrop-dim", enable_blur)
        self._safe_set_bool(SCHEMA_UBAC_CC, "use-symbolic-settings-icon", True)
        self._safe_set_bool(SCHEMA_UBAC_CC, "notification-layer-enabled", True)

        # 3. Clipboard Indicator & System Monitor
        self._safe_set_int(SCHEMA_CLIPBOARD, "history-size", 40)
        self._safe_set_bool(SCHEMA_CLIPBOARD, "disable-down-arrow", True)
        self._safe_set_bool(SCHEMA_CLIPBOARD, "paste-button", True)
        self._safe_set_int(SCHEMA_CLIPBOARD, "display-mode", 0)

        self._safe_set_bool(SCHEMA_SYSMON, "show-cpu", True)
        self._safe_set_bool(SCHEMA_SYSMON, "show-memory", True)
        self._safe_set_bool(SCHEMA_SYSMON, "show-swap", False)
        self._safe_set_bool(SCHEMA_SYSMON, "show-upload", False)
        self._safe_set_bool(SCHEMA_SYSMON, "show-download", True)

        # 3. Default GNOME / Ubuntu Tiling (edge-tiling without conflicting SnapTile)
        self._safe_set_bool(SCHEMA_MUTTER, "edge-tiling", True)
        self._safe_set_bool(SCHEMA_MUTTER, "center-new-windows", True)

    def apply_full_skin(
        self,
        color_scheme: str,
        enable_blur: bool = True,
        touch_extensions: bool = True,
    ) -> list[str]:
        """Apply GTK, Ptyxis/TextEditor, Dock, Kiwi, Blur my Shell, Utilities, and default GNOME tiling."""
        is_dark = color_scheme == "prefer-dark"
        actions = self.sync_user_gtk_config(color_scheme)
        actions.extend(self.sync_ptyxis_and_editor_style(color_scheme))
        if touch_extensions:
            self.configure_dock(is_dark=is_dark, enable_blur=enable_blur)
            self.configure_blur_my_shell(enable_blur=enable_blur, is_dark=is_dark)
            self.configure_status_bar_and_tiling(enable_blur=enable_blur)
            actions.append("Configured Ubuntu Dock, Kiwi, Blur my Shell (App Windows & Popups), Utilities, and Default Tiling")
        Gio.Settings.sync()
        return actions
