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
SCHEMA_KIWI_MAIN = "org.gnome.shell.extensions.kiwi"
SCHEMA_CLIPBOARD = "org.gnome.shell.extensions.clipboard-indicator"
SCHEMA_SYSMON = "org.gnome.shell.extensions.system-monitor"
SCHEMA_SNAPTILE = "org.gnome.shell.extensions.snaptile"
SCHEMA_TILING = "org.gnome.shell.extensions.tiling-assistant"
SCHEMA_MUTTER = "org.gnome.mutter"

_GHOSTTY_BEGIN = "# BEGIN UBAC GHOSTTY TAHOE"
_GHOSTTY_END = "# END UBAC GHOSTTY TAHOE"

_UBAC_MARKER_COMMENT = "/* UBAC-MANAGED-GTK-SKIN */"


def _build_tahoe_blur_pipelines_variant() -> GLib.Variant:
    """Build Blur my Shell v15 pipeline dictionary with high-transparency Light & Dark glass."""
    def _blur_fx(fx_id: str, radius: int, brightness: float) -> GLib.Variant:
        return GLib.Variant(
            "{sv}",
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
            "{sv}",
            {
                "type": GLib.Variant("s", "color"),
                "id": GLib.Variant("s", fx_id),
                "params": GLib.Variant("a{sv}", params),
            },
        )

    def _pipe(name: str, fx_list: list[GLib.Variant]) -> GLib.Variant:
        return GLib.Variant(
            "a{sv}",
            {
                "name": GLib.Variant("s", name),
                "effects": GLib.Variant("av", [GLib.Variant("v", fx) for fx in fx_list]),
            },
        )

    pipelines = {
        "pipeline_default": _pipe(
            "Default",
            [_blur_fx("effect_000000000000", 28, 0.62)],
        ),
        "pipeline_default_light": _pipe(
            "Default (Light mode)",
            [
                _blur_fx("effect_default_light_blur", 28, 0.98),
                _color_fx("effect_default_light_color", (1.0, 1.0, 1.0, 0.24), blend_mode=0),
            ],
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
                _blur_fx("effect_dock_blur", 30, 0.62),
                _color_fx("effect_dock_color", (0.09, 0.10, 0.13, 0.42)),
            ],
        ),
        "pipeline_dock_light": _pipe(
            "Dock Light Liquid Glass",
            [
                _blur_fx("effect_dock_light_blur", 30, 1.0),
                _color_fx("effect_dock_light_color", (1.0, 1.0, 1.0, 0.18)),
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

        light_css = gtk4_src / "gtk.css"
        dark_css = gtk4_src / "gtk-dark.css"
        chosen_css = dark_css if is_dark else light_css
        if chosen_css.is_file():
            content = chosen_css.read_text(encoding="utf-8", errors="ignore")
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
        ghostty_cfg = cfg_root / "ghostty" / "config"
        if ghostty_cfg.is_file():
            try:
                gtxt = ghostty_cfg.read_text(encoding="utf-8", errors="ignore")
                if _GHOSTTY_BEGIN in gtxt and _GHOSTTY_END in gtxt:
                    pre = gtxt.split(_GHOSTTY_BEGIN, 1)[0].rstrip()
                    post = gtxt.split(_GHOSTTY_END, 1)[1].lstrip()
                    merged = "\n".join(part for part in (pre, post) if part)
                    if merged:
                        ghostty_cfg.write_text(merged + "\n", encoding="utf-8")
                    else:
                        ghostty_cfg.unlink(missing_ok=True)
                    removed.append(str(ghostty_cfg))
            except OSError:
                pass
        return removed

    def sync_ghostty_config(self, color_scheme: str) -> str | None:
        """Apply macOS 26 Tahoe translucent terminal styling to Ghostty cleanly."""
        cfg_file = get_xdg_config_home() / "ghostty" / "config"
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        is_dark = color_scheme != "prefer-light"
        if is_dark:
            block = (
                f"{_GHOSTTY_BEGIN}\n"
                "font-family = SF Mono\n"
                "font-size = 13\n"
                "theme = macOS Dark\n"
                "background = #16181f\n"
                "foreground = #f2f4f8\n"
                "background-opacity = 0.88\n"
                "background-blur = 28\n"
                "window-padding-x = 14\n"
                "window-padding-y = 12\n"
                "window-decoration = auto\n"
                "macos-titlebar-style = tabs\n"
                "cursor-style = bar\n"
                f"{_GHOSTTY_END}\n"
            )
        else:
            block = (
                f"{_GHOSTTY_BEGIN}\n"
                "font-family = SF Mono\n"
                "font-size = 13\n"
                "theme = macOS Light\n"
                "background = #f5f7fb\n"
                "foreground = #16181e\n"
                "background-opacity = 0.88\n"
                "background-blur = 28\n"
                "window-padding-x = 14\n"
                "window-padding-y = 12\n"
                "window-decoration = auto\n"
                "macos-titlebar-style = tabs\n"
                "cursor-style = bar\n"
                f"{_GHOSTTY_END}\n"
            )
        existing = cfg_file.read_text(encoding="utf-8", errors="ignore") if cfg_file.is_file() else ""
        if _GHOSTTY_BEGIN in existing and _GHOSTTY_END in existing:
            pre = existing.split(_GHOSTTY_BEGIN, 1)[0].rstrip()
            post = existing.split(_GHOSTTY_END, 1)[1].lstrip()
            parts = [p for p in (pre, block.rstrip(), post) if p]
            cfg_file.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
        else:
            prefix = (existing.rstrip() + "\n\n") if existing.strip() else ""
            cfg_file.write_text(prefix + block, encoding="utf-8")
        return str(cfg_file)

    def configure_dock(self, is_dark: bool, enable_blur: bool = True) -> None:
        """Configure Niro Dock (and dash-to-dock fallback) with macOS 26 Tahoe proportions and Liquid Glass."""
        icon_pack = "Ubac-Icons-Dark" if is_dark else "Ubac-Icons-Light"
        if self._gs.has_schema(SCHEMA_NIRO_DOCK):
            self._safe_set_int(SCHEMA_NIRO_DOCK, "dock-style", 0)
            self._safe_set_int(SCHEMA_NIRO_DOCK, "dock-position", 0)
            self._safe_set_int(SCHEMA_NIRO_DOCK, "icon-size", 48)
            self._safe_set_int(SCHEMA_NIRO_DOCK, "icon-spacing", 3)
            self._safe_set_int(SCHEMA_NIRO_DOCK, "dock-padding", 10)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "magnification-enabled", True)
            self._safe_set_double(SCHEMA_NIRO_DOCK, "magnification-scale", 1.36)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "running-indicators", True)
            self._safe_set_int(SCHEMA_NIRO_DOCK, "running-indicator-style", 0)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "bounce-on-launch", True)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "minimized-in-dock", True)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "hide-system-dock", True)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "auto-hide", False)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "hide-when-maximized", True)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "stack-trash", True)
            self._safe_set_str(SCHEMA_NIRO_DOCK, "icon-theme", icon_pack)
            self._safe_set_int(SCHEMA_NIRO_DOCK, "dock-border-radius", 22)
            self._safe_set_bool(SCHEMA_NIRO_DOCK, "dock-blur-enabled", enable_blur)
            self._safe_set_str(SCHEMA_NIRO_DOCK, "dock-background-color", "#1b1d24" if is_dark else "#f4f7fb")
            self._safe_set_int(SCHEMA_NIRO_DOCK, "dock-opacity", 62 if is_dark else 42)
            dock_custom_css = (
                ".dock-bg { border: 1px solid rgba(255, 255, 255, 0.24); "
                "box-shadow: 0 12px 32px rgba(0, 0, 0, 0.34), inset 0 1px 0 rgba(255, 255, 255, 0.35); }\n"
                ".dock-indicator-dot { background-color: rgba(255, 255, 255, 0.85); }"
                if is_dark
                else ".dock-bg { border: 1px solid rgba(255, 255, 255, 0.72); "
                "box-shadow: 0 10px 28px rgba(15, 24, 38, 0.16), inset 0 1px 0 rgba(255, 255, 255, 0.90); }\n"
                ".dock-indicator-dot { background-color: rgba(16, 18, 24, 0.72); }"
            )
            self._safe_set_str(SCHEMA_NIRO_DOCK, "custom-css", dock_custom_css)

        self._safe_set_str(SCHEMA_DTD, "dock-position", "BOTTOM")
        self._safe_set_bool(SCHEMA_DTD, "extend-height", False)
        self._safe_set_bool(SCHEMA_DTD, "dock-fixed", False)
        self._safe_set_bool(SCHEMA_DTD, "intellihide", True)
        self._safe_set_str(SCHEMA_DTD, "intellihide-mode", "ALL_WINDOWS")
        self._safe_set_bool(SCHEMA_DTD, "always-center-icons", True)
        self._safe_set_bool(SCHEMA_DTD, "icon-size-fixed", True)
        self._safe_set_int(SCHEMA_DTD, "dash-max-icon-size", 48)
        self._safe_set_bool(SCHEMA_DTD, "apply-custom-theme", False)
        self._safe_set_bool(SCHEMA_DTD, "custom-theme-shrink", True)
        self._safe_set_str(SCHEMA_DTD, "running-indicator-style", "DOTS")
        self._safe_set_str(SCHEMA_DTD, "click-action", "focus-or-appspread")
        self._safe_set_str(SCHEMA_DTD, "scroll-action", "switch-workspace")
        self._safe_set_bool(SCHEMA_DTD, "show-favorites", True)
        self._safe_set_bool(SCHEMA_DTD, "show-running", True)
        self._safe_set_bool(SCHEMA_DTD, "show-mounts", True)
        self._safe_set_bool(SCHEMA_DTD, "show-mounts-only-mounted", True)
        self._safe_set_bool(SCHEMA_DTD, "show-trash", True)
        self._safe_set_bool(SCHEMA_DTD, "show-show-apps-button", True)
        self._safe_set_bool(SCHEMA_DTD, "show-apps-at-top", False)
        self._safe_set_double(SCHEMA_DTD, "animation-time", 0.22)
        self._safe_set_str(SCHEMA_DTD, "transparency-mode", "DEFAULT" if enable_blur else "FIXED")
        self._safe_set_double(SCHEMA_DTD, "background-opacity", 0.44 if is_dark else 0.22)
        self._safe_set_bool(SCHEMA_DTD, "custom-background-color", not enable_blur)
        self._safe_set_str(
            SCHEMA_DTD,
            "background-color",
            "rgb(24,26,34)" if is_dark else "rgb(248,250,255)",
        )

    def configure_blur_my_shell(self, enable_blur: bool = True) -> None:
        """Configure Blur my Shell automatic Light/Dark Liquid Glass pipelines."""
        if self._gs.has_schema(SCHEMA_BMS, "pipelines"):
            try:
                settings = self._gs.get_settings(SCHEMA_BMS)
                settings.set_value("pipelines", _build_tahoe_blur_pipelines_variant())
                self._safe_set_int(SCHEMA_BMS, "sigma", 5)
                self._safe_set_bool(SCHEMA_BMS, "power-saver", True)
            except Exception:
                pass

        # Dock blur (Automatic Light/Dark glass)
        self._safe_set_bool(SCHEMA_BMS_DOCK, "blur", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_DOCK, "override-background", True)
        self._safe_set_int(SCHEMA_BMS_DOCK, "style-dash-to-dock", 3)  # Automatic
        self._safe_set_bool(SCHEMA_BMS_DOCK, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_DOCK, "pipeline-light", "pipeline_dock_light")
        self._safe_set_str(SCHEMA_BMS_DOCK, "pipeline-dark", "pipeline_dock")
        self._safe_set_int(SCHEMA_BMS_DOCK, "sigma", 5)
        self._safe_set_bool(SCHEMA_BMS_DOCK, "static-blur", False)
        self._safe_set_bool(SCHEMA_BMS_DOCK, "unblur-in-overview", False)

        # Panel / Status Bar (Transparent on Home, blurred frosted behind nearby windows)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "blur", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "override-background", True)
        self._safe_set_int(SCHEMA_BMS_PANEL, "style-panel", 0)  # transparent-panel on Home
        self._safe_set_bool(SCHEMA_BMS_PANEL, "override-background-dynamically", True)
        self._safe_set_int(SCHEMA_BMS_PANEL, "override-background-dynamically-mode", 1)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "force-light-text", True)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "gradient-panel", False)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "unblur-in-overview", False)
        self._safe_set_bool(SCHEMA_BMS_PANEL, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_PANEL, "pipeline-light", "pipeline_panel_light")
        self._safe_set_str(SCHEMA_BMS_PANEL, "pipeline-dark", "pipeline_panel")
        self._safe_set_double(SCHEMA_BMS_PANEL, "brightness", 1.0)
        self._safe_set_int(SCHEMA_BMS_PANEL, "corner-radius", 14)
        self._safe_set_int(SCHEMA_BMS_PANEL, "sigma", 5)

        # App Folder Dialog blur + Light/Dark readable text
        self._safe_set_bool(SCHEMA_BMS_APPFOLDER, "blur", enable_blur)
        self._safe_set_int(SCHEMA_BMS_APPFOLDER, "style-dialogs", 4)  # Automatic Light/Dark
        self._safe_set_bool(SCHEMA_BMS_APPFOLDER, "blur-behind-folders", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_APPFOLDER, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_APPFOLDER, "pipeline-light", "pipeline_default_light")
        self._safe_set_str(SCHEMA_BMS_APPFOLDER, "pipeline-dark", "pipeline_default")
        self._safe_set_int(SCHEMA_BMS_APPFOLDER, "sigma", 5)

        # Quick Settings / Control Center, Menus, Calendar, OSD popups
        self._safe_set_bool(SCHEMA_BMS_POPUP, "blur", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_POPUP, "override-background", True)
        self._safe_set_bool(SCHEMA_BMS_POPUP, "preserve-shell-theme", False)
        self._safe_set_int(SCHEMA_BMS_POPUP, "style-popup", 3)  # Automatic Light/Dark
        self._safe_set_bool(SCHEMA_BMS_POPUP, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_POPUP, "pipeline-light", "pipeline_default_light")
        self._safe_set_str(SCHEMA_BMS_POPUP, "pipeline-dark", "pipeline_default")
        for pkey in (
            "blur-quick-settings",
            "blur-menus",
            "blur-calendar",
            "blur-notifications",
            "blur-osds",
            "blur-dialogs",
            "blur-submenus",
            "blur-behind-dialogs",
        ):
            self._safe_set_bool(SCHEMA_BMS_POPUP, pkey, enable_blur)
        self._safe_set_int(SCHEMA_BMS_POPUP, "quick-settings-corner-radius", 28)
        self._safe_set_int(SCHEMA_BMS_POPUP, "menu-corner-radius", 16)
        self._safe_set_int(SCHEMA_BMS_POPUP, "calendar-corner-radius", 24)
        self._safe_set_int(SCHEMA_BMS_POPUP, "dialog-corner-radius", 20)
        self._safe_set_int(SCHEMA_BMS_POPUP, "notification-corner-radius", 18)

        # Overview
        self._safe_set_bool(SCHEMA_BMS_OVERVIEW, "blur", enable_blur)
        self._safe_set_int(SCHEMA_BMS_OVERVIEW, "style-components", 4)
        self._safe_set_bool(SCHEMA_BMS_OVERVIEW, "pipeline-auto-mode", True)
        self._safe_set_str(SCHEMA_BMS_OVERVIEW, "pipeline-light", "pipeline_default_light")
        self._safe_set_str(SCHEMA_BMS_OVERVIEW, "pipeline-dark", "pipeline_default")
        self._safe_set_int(SCHEMA_BMS_OVERVIEW, "workspace-corner-radius", 26)

        # Translucent GTK Applications window blur
        self._safe_set_bool(SCHEMA_BMS_APPS, "blur", enable_blur)
        self._safe_set_bool(SCHEMA_BMS_APPS, "enable-all", enable_blur)
        self._safe_set_int(SCHEMA_BMS_APPS, "corner-radius", 18)
        self._safe_set_int(SCHEMA_BMS_APPS, "opacity", 242)
        self._safe_set_bool(SCHEMA_BMS_APPS, "corner-when-maximized", False)
        self._safe_set_bool(SCHEMA_BMS_APPS, "unblur-when-fullscreen", True)

    def configure_status_bar_and_tiling(self, enable_blur: bool = True) -> None:
        """Align MacOs-CC, Kiwi, Clipboard Indicator, System Monitor, and SnapTile without conflicts."""
        # 1. MacOs-Control-Center (Control Center, Notification Center, compact panel)
        self._safe_set_bool(SCHEMA_MACOS_CC, "compact-macos-panel", True)
        self._safe_set_int(SCHEMA_MACOS_CC, "panel-icon-spacing", 6)
        self._safe_set_str(SCHEMA_MACOS_CC, "clock-time-format", "12h")
        self._safe_set_bool(SCHEMA_MACOS_CC, "notifications-enabled", True)
        self._safe_set_bool(SCHEMA_MACOS_CC, "notifications-glass", enable_blur)
        # Keep Ubac GTK4/3 traffic lights authoritative so MacOs-CC does not overwrite ~/.config/gtk-4.0/gtk.css
        self._safe_set_bool(SCHEMA_MACOS_CC, "window-buttons-enabled", False)
        self._safe_set_str(SCHEMA_MACOS_CC, "light-gtk-theme", "Ubac")
        self._safe_set_str(SCHEMA_MACOS_CC, "dark-gtk-theme", "Ubac")
        self._safe_set_str(SCHEMA_MACOS_CC, "light-shell-theme", "Ubac")
        self._safe_set_str(SCHEMA_MACOS_CC, "dark-shell-theme", "Ubac")
        self._safe_set_str(SCHEMA_MACOS_CC, "light-icon-theme", "Ubac-Icons-Light")
        self._safe_set_str(SCHEMA_MACOS_CC, "dark-icon-theme", "Ubac-Icons-Dark")
        self._safe_set_bool(SCHEMA_MACOS_CC_GLASS, "follow-bms", enable_blur)

        # 2. Kiwi (is not Apple) - harmonious macOS polish without overriding Niro Dock or Ubac GTK
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "hide-activities-button", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "show-window-title", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "show-window-title-icon", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "move-calendar-right", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "overview-wallpaper-background", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "overview-seamless-zoom", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "transparent-move", True)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "panel-transparency", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "panel-styling", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "dock-styling", False)
        self._safe_set_bool(SCHEMA_KIWI_MAIN, "enable-app-window-buttons", False)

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

        # 4. SnapTile & Parallel Tiled Window Spacing (12px gaps)
        self._safe_set_bool(SCHEMA_SNAPTILE, "enabled", True)
        self._safe_set_bool(SCHEMA_SNAPTILE, "thirds-shortcuts", True)
        self._safe_set_int(SCHEMA_TILING, "window-gap", 12)
        self._safe_set_int(SCHEMA_TILING, "screen-top-gap", 10)
        self._safe_set_int(SCHEMA_TILING, "screen-bottom-gap", 10)
        self._safe_set_int(SCHEMA_TILING, "screen-left-gap", 12)
        self._safe_set_int(SCHEMA_TILING, "screen-right-gap", 12)
        self._safe_set_int(SCHEMA_TILING, "single-screen-gap", 12)
        self._safe_set_bool(SCHEMA_TILING, "maximize-with-gap", False)
        self._safe_set_bool(SCHEMA_TILING, "enable-tile-animations", True)
        self._safe_set_bool(SCHEMA_TILING, "enable-untile-animations", True)
        self._safe_set_bool(SCHEMA_TILING, "enable-tiling-popup", True)

        self._safe_set_bool(SCHEMA_MUTTER, "edge-tiling", True)
        self._safe_set_bool(SCHEMA_MUTTER, "center-new-windows", True)

    def apply_full_skin(
        self,
        color_scheme: str,
        enable_blur: bool = True,
        touch_extensions: bool = True,
    ) -> list[str]:
        """Apply GTK, Ghostty, Dock, Control Center, Kiwi, Blur, and Window Tiling spacing consistently."""
        is_dark = color_scheme == "prefer-dark"
        actions = self.sync_user_gtk_config(color_scheme)
        ghostty_path = self.sync_ghostty_config(color_scheme)
        if ghostty_path:
            actions.append(f"Synced Ghostty Tahoe theme at {ghostty_path}")
        if touch_extensions:
            self.configure_dock(is_dark=is_dark, enable_blur=enable_blur)
            self.configure_blur_my_shell(enable_blur=enable_blur)
            self.configure_status_bar_and_tiling(enable_blur=enable_blur)
            actions.append("Configured Niro Dock, MacOs-CC, Kiwi, Blur my Shell, Utilities, and SnapTile")
        Gio.Settings.sync()
        return actions
