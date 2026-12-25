#!/usr/bin/env python3
"""Apply idempotent macOS 26 Tahoe ("Liquid Glass") CSS refinements to:
- `assets/themes/Ubac/gtk-4.0/{gtk.css,gtk-dark.css}`
- `assets/themes/Ubac/gtk-3.0/{gtk.css,gtk-dark.css}`
- `assets/themes/Ubac/gnome-shell/gnome-shell.css`
- `assets/extensions/blur-my-shell@aunetx/stylesheet.css`
- `assets/extensions/ubuntu-dock@ubuntu.com/stylesheet.css`
"""

from __future__ import annotations

from pathlib import Path
import re
import shutil

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKUP_GTK4 = REPO_ROOT / "Ubac-backup" / "gtk-4.0"
THEME_ROOT = REPO_ROOT / "assets" / "themes" / "Ubac"
EXT_ROOT = REPO_ROOT / "assets" / "extensions"

GTK_BEGIN = "/* UBAC-TAHOE-LIQUID-GLASS-BEGIN */"
GTK_END = "/* UBAC-TAHOE-LIQUID-GLASS-END */"
SHELL_BEGIN = "/* UBAC-TAHOE-SHELL-BEGIN */"
SHELL_END = "/* UBAC-TAHOE-SHELL-END */"
DOCK_BEGIN = "/* UBAC-TAHOE-DOCK-BEGIN */"
DOCK_END = "/* UBAC-TAHOE-DOCK-END */"


def _replace_or_append_block(path: Path, begin: str, end: str, body: str) -> None:
    txt = path.read_text(encoding="utf-8", errors="ignore")
    pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.DOTALL)
    block = f"{begin}\n{body.strip()}\n{end}\n"
    if pattern.search(txt):
        txt = pattern.sub(lambda _m: block, txt)
    else:
        if txt and not txt.endswith("\n"):
            txt += "\n"
        txt += "\n" + block
    path.write_text(txt, encoding="utf-8")


_GTK4_TAHOE_LIGHT = r"""
:root {
  --window-bg-color: #f4f7fc;
  --window-fg-color: #161b24;
  --view-bg-color: #ffffff;
  --view-fg-color: #161b24;
  --headerbar-bg-color: rgba(249, 251, 255, 0.84);
  --headerbar-fg-color: #161b24;
  --sidebar-bg-color: rgba(255, 255, 255, 0.72);
  --sidebar-fg-color: #161b24;
  --sidebar-backdrop-color: rgba(246, 248, 252, 0.78);
  --secondary-sidebar-bg-color: #ffffff;
  --card-bg-color: rgba(255, 255, 255, 0.84);
  --popover-bg-color: rgba(252, 253, 255, 0.92);
  --window-radius: 18px;
}

window.csd,
window.background.csd {
  border-radius: var(--window-radius, 18px);
  box-shadow: 0 18px 46px rgba(15, 23, 42, 0.18),
              0 0 0 1px rgba(15, 23, 42, 0.10),
              inset 0 1px 0 rgba(255, 255, 255, 0.92);
}

window.csd.maximized,
window.csd.fullscreen,
window.solid-csd {
  --window-radius: 0px;
  border-radius: 0px;
}

window.csd.tiled,
window.csd.tiled-top,
window.csd.tiled-bottom,
window.csd.tiled-left,
window.csd.tiled-right {
  --window-radius: 16px;
  border-radius: 16px;
}

/* Floating frosted Tahoe sidebar container inside windows */
window.background.csd list.navigation-sidebar,
window.background.csd .sidebar-pane scrolledwindow > viewport > list,
window.background.csd overlay-split-view > widget > toolbarview,
window.background.csd leaflet > box > scrolledwindow > viewport > list.navigation-sidebar {
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.84) 0%, rgba(242, 246, 252, 0.74) 100%);
  border-radius: 14px;
  margin: 6px 6px 8px 8px;
  padding: 4px 0;
  border: 1px solid rgba(15, 23, 42, 0.08);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.92), 0 4px 16px rgba(15, 23, 42, 0.06);
}

list.navigation-sidebar > row {
  border-radius: 10px;
  margin: 1px 6px;
}

list.navigation-sidebar > row:selected {
  background-image: linear-gradient(180deg, color-mix(in srgb, #ffffff 14%, @accent_bg_color), @accent_bg_color);
  color: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.30), 0 2px 6px alpha(@accent_bg_color, 0.25);
}

/* Frosted Liquid Glass headerbar, linked clusters, and buttons */
headerbar {
  background-image: linear-gradient(180deg, rgba(253, 254, 255, 0.88) 0%, rgba(240, 244, 250, 0.78) 100%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.92);
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize),
button.pill:not(.suggested-action):not(.destructive-action),
.toolbar button:not(.suggested-action):not(.destructive-action) {
  border-radius: 999px;
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.88) 0%, rgba(238, 242, 248, 0.76) 100%);
  border: 1px solid rgba(15, 23, 42, 0.11);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.95), 0 1px 3px rgba(15, 23, 42, 0.06);
  color: #161b24;
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize):hover,
button.pill:not(.suggested-action):not(.destructive-action):hover {
  background-image: linear-gradient(180deg, #ffffff 0%, rgba(232, 238, 248, 0.92) 100%);
  border-color: rgba(15, 23, 42, 0.18);
}

headerbar .linked {
  border-radius: 999px;
  padding: 2px;
  background-color: rgba(255, 255, 255, 0.56);
  border: 1px solid rgba(15, 23, 42, 0.10);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.88), 0 1px 4px rgba(15, 23, 42, 0.05);
}

headerbar .linked > button {
  border-radius: 999px;
  border: none;
  background-image: none;
  background-color: transparent;
  box-shadow: none;
}

headerbar .linked > button:checked,
headerbar .linked > button:hover {
  background-color: rgba(255, 255, 255, 0.86);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.95), 0 1px 2px rgba(15, 23, 42, 0.07);
}

button.suggested-action {
  background-image: linear-gradient(180deg, color-mix(in srgb, #ffffff 16%, @accent_bg_color), @accent_bg_color);
  border: 1px solid rgba(255, 255, 255, 0.28);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.36), 0 3px 10px alpha(@accent_bg_color, 0.28);
}

popover > contents {
  border-radius: 14px;
  background-color: rgba(252, 253, 255, 0.94);
  border: 1px solid rgba(15, 23, 42, 0.10);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.94), 0 12px 32px rgba(15, 23, 42, 0.16);
}
"""

_GTK4_TAHOE_DARK = r"""
:root {
  --window-bg-color: #1f222a;
  --window-fg-color: #edf1f8;
  --view-bg-color: #191c23;
  --view-fg-color: #edf1f8;
  --headerbar-bg-color: rgba(34, 37, 45, 0.84);
  --headerbar-fg-color: #f3f6fc;
  --sidebar-bg-color: rgba(36, 39, 48, 0.82);
  --sidebar-fg-color: #edf1f8;
  --sidebar-backdrop-color: rgba(30, 33, 40, 0.82);
  --secondary-sidebar-bg-color: #191c23;
  --card-bg-color: rgba(42, 46, 56, 0.72);
  --popover-bg-color: rgba(34, 37, 46, 0.92);
  --window-radius: 18px;
}

window.csd,
window.background.csd {
  border-radius: var(--window-radius, 18px);
  box-shadow: 0 20px 52px rgba(0, 0, 0, 0.45),
              0 0 0 1px rgba(255, 255, 255, 0.10),
              inset 0 1px 0 rgba(255, 255, 255, 0.14);
}

window.csd.maximized,
window.csd.fullscreen,
window.solid-csd {
  --window-radius: 0px;
  border-radius: 0px;
}

window.csd.tiled,
window.csd.tiled-top,
window.csd.tiled-bottom,
window.csd.tiled-left,
window.csd.tiled-right {
  --window-radius: 16px;
  border-radius: 16px;
}

/* Floating frosted Tahoe sidebar container inside dark windows */
window.background.csd list.navigation-sidebar,
window.background.csd .sidebar-pane scrolledwindow > viewport > list,
window.background.csd overlay-split-view > widget > toolbarview,
window.background.csd leaflet > box > scrolledwindow > viewport > list.navigation-sidebar {
  background-image: linear-gradient(180deg, rgba(44, 48, 58, 0.84) 0%, rgba(30, 33, 41, 0.78) 100%);
  border-radius: 14px;
  margin: 6px 6px 8px 8px;
  padding: 4px 0;
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12), 0 6px 18px rgba(0, 0, 0, 0.28);
}

list.navigation-sidebar > row {
  border-radius: 10px;
  margin: 1px 6px;
}

list.navigation-sidebar > row:selected {
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.20) 0%, rgba(255, 255, 255, 0.12) 100%);
  color: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18), 0 2px 8px rgba(0, 0, 0, 0.24);
}

headerbar {
  background-image: linear-gradient(180deg, rgba(42, 46, 56, 0.88) 0%, rgba(30, 33, 41, 0.80) 100%);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12);
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize),
button.pill:not(.suggested-action):not(.destructive-action),
.toolbar button:not(.suggested-action):not(.destructive-action) {
  border-radius: 999px;
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.14) 0%, rgba(255, 255, 255, 0.07) 100%);
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16), 0 2px 6px rgba(0, 0, 0, 0.22);
  color: #f3f6fc;
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize):hover,
button.pill:not(.suggested-action):not(.destructive-action):hover {
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.22) 0%, rgba(255, 255, 255, 0.12) 100%);
  border-color: rgba(255, 255, 255, 0.24);
}

headerbar .linked {
  border-radius: 999px;
  padding: 2px;
  background-color: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12);
}

headerbar .linked > button {
  border-radius: 999px;
  border: none;
  background-image: none;
  background-color: transparent;
  box-shadow: none;
}

headerbar .linked > button:checked,
headerbar .linked > button:hover {
  background-color: rgba(255, 255, 255, 0.16);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18);
}

button.suggested-action {
  background-image: linear-gradient(180deg, color-mix(in srgb, #ffffff 14%, @accent_bg_color), @accent_bg_color);
  border: 1px solid rgba(255, 255, 255, 0.24);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.30), 0 3px 12px alpha(@accent_bg_color, 0.36);
}

popover > contents {
  border-radius: 14px;
  background-color: rgba(34, 37, 46, 0.92);
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 14px 36px rgba(0, 0, 0, 0.42);
}
"""

_GTK3_TAHOE_EXTRA_DARK = r"""
window.background.csd,
decoration {
  border-radius: 18px;
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton),
button.suggested-action {
  border-radius: 999px;
}

popover.background,
menu,
.context-menu {
  border-radius: 14px;
}
"""

_SHELL_TAHOE_BLOCK = r"""
/* 1. Top Status Bar: 100% transparent on Home with macOS 26 tight icon sizing & spacing */
#panel,
#panel.transparent-panel,
#panel:overview {
  background-color: transparent !important;
  box-shadow: none !important;
  border: none !important;
  height: 28px !important;
  font-size: 13px !important;
  font-weight: 500 !important;
}

#panel .panel-button {
  -natural-hpadding: 6px !important;
  -minimum-hpadding: 4px !important;
  border-radius: 6px !important;
  margin: 2px 1px !important;
  color: rgba(255, 255, 255, 0.96) !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.28) !important;
}

#panel .panel-button .system-status-icon,
#panel .panel-button .app-menu-icon > StIcon {
  icon-size: 14px !important;
  padding: 2px 3px !important;
  margin: 0 !important;
  icon-shadow: 0 1px 2px rgba(0, 0, 0, 0.28) !important;
}

#panel .panel-status-indicators-box {
  spacing: 2px !important;
}

#panel .panel-button.clock-display .clock {
  padding: 0 7px !important;
  margin: 0 !important;
  border-radius: 6px !important;
  font-weight: 500 !important;
  font-size: 13px !important;
}

/* 2. Floating Liquid Glass Dock geometry, margins, icon spacing, separator & tiny running dots */
#dashtodockContainer.bottom #dash,
#dashtodockContainer.bottom.shrink #dash {
  margin-bottom: 8px !important;
  padding: 0 6px !important;
}

#dashtodockContainer.bottom #dash .dash-background,
#dashtodockContainer.bottom.shrink #dash .dash-background,
#dash .dash-background {
  border-radius: 22px !important;
  padding: 4px 10px !important;
  margin-bottom: 0 !important;
}

#dashtodockContainer.bottom #dash #dashtodockDashContainer,
#dashtodockContainer.bottom.shrink #dash #dashtodockDashContainer {
  padding: 4px 6px !important;
}

#dashtodockContainer.bottom #dash .dash-item-container,
#dashtodockContainer.bottom.shrink #dash .dash-item-container {
  margin: 0 2.5px !important;
}

#dashtodockContainer.bottom #dash .dash-item-container .overview-tile,
#dashtodockContainer.bottom #dash .dash-item-container .app-well-app,
#dashtodockContainer.bottom #dash .dash-item-container .show-apps,
#dashtodockContainer.bottom.shrink #dash .dash-item-container .overview-tile,
#dashtodockContainer.bottom.shrink #dash .dash-item-container .app-well-app,
#dashtodockContainer.bottom.shrink #dash .dash-item-container .show-apps {
  padding: 5px 2px 9px 2px !important;
}

#dashtodockContainer.bottom #dash .dash-item-container .overview-icon,
#dashtodockContainer.bottom #dash .dash-item-container .show-apps .overview-icon {
  border-radius: 16px !important;
  padding: 3px !important;
}

#dashtodockContainer.bottom #dash .dash-separator,
#dashtodockContainer.bottom.shrink #dash .dash-separator,
#dash .dash-separator {
  width: 1px !important;
  margin: 8px 6px 10px 6px !important;
}

#dashtodockContainer #dash .app-well-app-running-dot,
#dashtodockContainer #dash .app-grid-running-dot,
#dash .app-well-app-running-dot,
#dash .app-grid-running-dot {
  width: 4px !important;
  height: 4px !important;
  border-radius: 99px !important;
  margin-bottom: 2px !important;
}

/* 3. App Folders: allow Blur My Shell blur + crisp frosted folder tiles */
.app-folder {
  background-color: rgba(255, 255, 255, 0.16) !important;
  border: 1px solid rgba(255, 255, 255, 0.24) !important;
  border-radius: 22px !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.22) !important;
}

.app-folder:hover,
.app-folder:focus {
  background-color: rgba(255, 255, 255, 0.24) !important;
}

.app-folder-dialog {
  background-color: rgba(34, 37, 46, 0.36);
  border-radius: 28px !important;
  border: 1px solid rgba(255, 255, 255, 0.18);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18), 0 20px 52px rgba(0, 0, 0, 0.32);
}

/* 4. Control Center (Quick Settings), Popups & Liquid Glass Buttons */
.quick-settings {
  border-radius: 28px !important;
  padding: 14px !important;
}

.quick-settings .quick-toggle,
.quick-settings .quick-toggle-has-menu .quick-toggle,
.quick-settings .quick-toggle-has-menu .quick-toggle-menu-button,
.quick-settings .icon-button,
.popup-menu-content .button {
  border: 1px solid rgba(255, 255, 255, 0.16);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14);
}

.popup-menu-content {
  border-radius: 20px !important;
}

.popup-menu-item {
  border-radius: 10px !important;
  margin: 1px 4px !important;
}

/* 5. Parallel Tiled Previews & Window Spread / Minimized Captions */
.tile-preview {
  border-radius: 20px !important;
  background-color: st-transparentize(-st-accent-color, 0.80) !important;
  border: 1.5px solid st-transparentize(-st-accent-color, 0.20) !important;
}

.window-caption {
  border-radius: 999px !important;
  padding: 5px 14px !important;
  font-weight: 600 !important;
}
"""

_BMS_TAHOE_ADDITION = r"""
/* UBAC TAHOE LIQUID GLASS BLUR TUNING */
.light-dash .dash-background,
.light-dash.dash-background,
#dash.light-dash > .dash-background.light-dash,
#dash.light-dash .dash-background,
.light-dash .multimonitor-dock .dash-background,
.multimonitor-dock.light-dash .dash-background {
    background: rgba(255, 255, 255, 0.20) !important;
    background-color: rgba(255, 255, 255, 0.20) !important;
    border: 1px solid rgba(255, 255, 255, 0.56) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.72), 0 10px 30px rgba(0, 0, 0, 0.14) !important;
    border-radius: 22px !important;
}

.light-dash .dash-separator,
#dash.light-dash .dash-separator,
.multimonitor-dock.light-dash .dash-separator {
    background-color: rgba(15, 23, 42, 0.20) !important;
}

.light-dash .app-grid-running-dot,
.light-dash .app-well-app-running-dot,
.light-dash .running-dot,
#dash.light-dash .app-grid-running-dot,
#dash.light-dash .app-well-app-running-dot,
#dash.light-dash .running-dot {
    background-color: rgba(18, 22, 32, 0.84) !important;
}

.dark-dash .dash-background,
.dark-dash.dash-background,
#dash.dark-dash > .dash-background.dark-dash,
#dash.dark-dash .dash-background,
.dark-dash .multimonitor-dock .dash-background,
.multimonitor-dock.dark-dash .dash-background {
    background: rgba(22, 24, 32, 0.40) !important;
    background-color: rgba(22, 24, 32, 0.40) !important;
    border: 1px solid rgba(255, 255, 255, 0.18) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16), 0 12px 32px rgba(0, 0, 0, 0.38) !important;
    border-radius: 22px !important;
}

.dark-dash .dash-separator,
#dash.dark-dash .dash-separator,
.multimonitor-dock.dark-dash .dash-separator {
    background-color: rgba(255, 255, 255, 0.22) !important;
}

/* App Folder Light & Dark Blur + Text Color Clarity */
.app-folder-dialog.appfolder-dialogs-light {
    color: rgba(15, 20, 30, 0.94) !important;
    background-color: rgba(255, 255, 255, 0.34) !important;
    border: 1px solid rgba(255, 255, 255, 0.64) !important;
    border-radius: 28px !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.78), 0 18px 48px rgba(0, 0, 0, 0.16) !important;
}

.app-folder-dialog.appfolder-dialogs-dark {
    color: rgba(255, 255, 255, 0.94) !important;
    background-color: rgba(26, 28, 36, 0.42) !important;
    border: 1px solid rgba(255, 255, 255, 0.18) !important;
    border-radius: 28px !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16), 0 20px 52px rgba(0, 0, 0, 0.42) !important;
}

/* Light/Dark Popup & Quick Settings Frosted Control Pills */
.bms-popup-background-light .popup-menu-content,
.bms-popup-background-light .quick-settings,
.bms-popup-background-light .quick-toggle-menu,
.bms-popup-background-light .message,
.bms-popup-surface-light .popup-menu-content,
.bms-popup-surface-light .quick-settings {
    background: rgba(255, 255, 255, 0.34) !important;
    border: 1px solid rgba(255, 255, 255, 0.60) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.78), 0 16px 40px rgba(0, 0, 0, 0.14) !important;
    color: rgba(15, 20, 30, 0.92) !important;
}

.bms-popup-background-light .quick-toggle,
.bms-popup-background-light .quick-toggle-has-menu .quick-toggle-menu-button,
.bms-popup-background-light .icon-button,
.bms-popup-background-light .button {
    background-color: rgba(255, 255, 255, 0.46) !important;
    border: 1px solid rgba(255, 255, 255, 0.64) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85), 0 2px 6px rgba(15, 23, 42, 0.06) !important;
    color: rgba(15, 20, 30, 0.92) !important;
}

.bms-popup-background-light .quick-toggle:hover,
.bms-popup-background-light .icon-button:hover,
.bms-popup-background-light .button:hover {
    background-color: rgba(255, 255, 255, 0.68) !important;
}

.bms-popup-background-dark .popup-menu-content,
.bms-popup-background-dark .quick-settings,
.bms-popup-background-dark .quick-toggle-menu,
.bms-popup-background-dark .message,
.bms-popup-surface-dark .popup-menu-content,
.bms-popup-surface-dark .quick-settings {
    background: rgba(26, 28, 36, 0.44) !important;
    border: 1px solid rgba(255, 255, 255, 0.16) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 18px 44px rgba(0, 0, 0, 0.42) !important;
    color: rgba(248, 250, 255, 0.94) !important;
}

.bms-popup-background-dark .quick-toggle,
.bms-popup-background-dark .quick-toggle-has-menu .quick-toggle-menu-button,
.bms-popup-background-dark .icon-button,
.bms-popup-background-dark .button {
    background-color: rgba(255, 255, 255, 0.11) !important;
    border: 1px solid rgba(255, 255, 255, 0.16) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16) !important;
}
"""

_UBUNTU_DOCK_TAHOE = r"""
#dashtodockContainer.bottom #dash .dash-background,
#dashtodockContainer.bottom.shrink #dash .dash-background {
  border-radius: 22px;
  margin-bottom: 8px;
}

#dashtodockContainer.bottom #dash #dashtodockDashContainer,
#dashtodockContainer.bottom.shrink #dash #dashtodockDashContainer {
  padding: 5px 8px;
}

#dashtodockContainer.bottom #dash .dash-item-container,
#dashtodockContainer.bottom.shrink #dash .dash-item-container {
  margin: 0 2.5px;
}

#dashtodockContainer.bottom #dash .dash-item-container .app-well-app,
#dashtodockContainer.bottom #dash .dash-item-container .show-apps,
#dashtodockContainer.bottom #dash .dash-item-container .overview-tile,
#dashtodockContainer.bottom.shrink #dash .dash-item-container .app-well-app,
#dashtodockContainer.bottom.shrink #dash .dash-item-container .show-apps,
#dashtodockContainer.bottom.shrink #dash .dash-item-container .overview-tile {
  padding: 5px 2px 9px 2px;
}

#dashtodockContainer.bottom #dash .dash-item-container .app-well-app .app-well-app-running-dot,
#dashtodockContainer.bottom #dash .dash-item-container .overview-tile .app-grid-running-dot,
#dashtodockContainer.bottom.shrink #dash .dash-item-container .app-well-app .app-well-app-running-dot,
#dashtodockContainer.bottom.shrink #dash .dash-item-container .overview-tile .app-grid-running-dot {
  margin-bottom: 2px;
}
"""


DOCK_BEGIN = "/* >>> UBAC-TAHOE-DOCK-BEGIN */"
DOCK_END = "/* <<< UBAC-TAHOE-DOCK-END */"
APPS_BEGIN = "/* >>> UBAC-TAHOE-CORE-APPS-BEGIN */"
APPS_END = "/* <<< UBAC-TAHOE-CORE-APPS-END */"

_NIRO_DOCK_TAHOE = r"""
#niroDock {
  margin-bottom: 8px;
}

.dock-bg {
  border-radius: 22px;
  border: 1px solid rgba(255, 255, 255, 0.24);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.34), 0 12px 32px rgba(0, 0, 0, 0.30);
}

.dock-separator {
  background-color: rgba(255, 255, 255, 0.26);
  margin: 0 5px;
}

.dock-indicator-dot {
  width: 4px;
  height: 4px;
  border-radius: 99px;
}
"""

_CORE_APPS_TAHOE_LIGHT = r"""
/* Mako File Manager (org.gnome.Nautilus.Devel) Finder-grade Split & Miller Columns */
window.nautilus-window.csd,
window.nautilus-window .sidebar-pane,
window.nautilus-window splitview > .sidebar-pane {
  border-radius: 18px;
}

window.nautilus-window .navigation-sidebar,
window.nautilus-window columnview,
window.nautilus-window .miller-columns {
  background-color: rgba(255, 255, 255, 0.78);
  border-radius: 14px;
}

window.nautilus-window .floating-bar {
  background-color: rgba(255, 255, 255, 0.88);
  border: 1px solid rgba(15, 23, 42, 0.10);
  border-radius: 999px;
  padding: 4px 12px;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.10);
}

/* Ghostty Terminal (com.mitchellh.ghostty) Liquid Glass Tab Bar & Window */
window.ghostty-window.csd,
window.ghostty-window headerbar {
  background-color: rgba(246, 248, 252, 0.84);
  border-radius: 18px;
}

window.ghostty-window tabbar .tab {
  border-radius: 999px;
  margin: 3px 2px;
}
"""

_CORE_APPS_TAHOE_DARK = r"""
/* Mako File Manager (org.gnome.Nautilus.Devel) Finder-grade Split & Miller Columns */
window.nautilus-window.csd,
window.nautilus-window .sidebar-pane,
window.nautilus-window splitview > .sidebar-pane {
  border-radius: 18px;
}

window.nautilus-window .navigation-sidebar,
window.nautilus-window columnview,
window.nautilus-window .miller-columns {
  background-color: rgba(28, 30, 38, 0.72);
  border-radius: 14px;
}

window.nautilus-window .floating-bar {
  background-color: rgba(34, 37, 46, 0.86);
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 999px;
  padding: 4px 12px;
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.36);
}

/* Ghostty Terminal (com.mitchellh.ghostty) Liquid Glass Tab Bar & Window */
window.ghostty-window.csd,
window.ghostty-window headerbar {
  background-color: rgba(24, 26, 34, 0.84);
  border-radius: 18px;
}

window.ghostty-window tabbar .tab {
  border-radius: 999px;
  margin: 3px 2px;
}
"""


def _build_light_gtk3_css(dark_gtk3_path: Path, light_gtk3_path: Path) -> None:
    raw = dark_gtk3_path.read_text(encoding="utf-8", errors="ignore")
    # Convert base dark surface tokens cleanly into macOS Light Mode surface tokens
    replacements = [
        ("#333333", "#f4f7fc"),
        ("#242424", "#ffffff"),
        ("#2c2c2c", "#eef2f8"),
        ("#2a2a2a", "#eef2f8"),
        ("#313131", "#ffffff"),
        ("#363636", "#f0f4fa"),
        ("#3c3c3c", "#e7ecf4"),
        ("#dedede", "#161b24"),
        ("#dadada", "#161b24"),
        ("rgba(51, 51, 51, 0.96)", "rgba(255, 255, 255, 0.86)"),
        ("rgba(222, 222, 222, 0.35)", "rgba(22, 27, 36, 0.42)"),
    ]
    light_txt = raw
    for old, new in replacements:
        light_txt = light_txt.replace(old, new)
    light_gtk3_path.write_text(light_txt, encoding="utf-8")
    _replace_or_append_block(
        light_gtk3_path,
        GTK_BEGIN,
        GTK_END,
        """
window.background.csd,
decoration {
  border-radius: 18px;
  box-shadow: 0 16px 42px rgba(15, 23, 42, 0.16), 0 0 0 1px rgba(15, 23, 42, 0.08);
}

list.navigation-sidebar,
window.background.csd > leaflet > box > scrolledwindow > viewport > list.navigation-sidebar {
  background-color: rgba(255, 255, 255, 0.82);
  border-radius: 14px;
  margin: 6px;
  border: 1px solid rgba(15, 23, 42, 0.08);
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton),
button.suggested-action {
  border-radius: 999px;
}

popover.background,
menu,
.context-menu {
  border-radius: 14px;
  background-color: rgba(252, 253, 255, 0.95);
  color: #161b24;
  border: 1px solid rgba(15, 23, 42, 0.10);
}
""",
    )


def apply_all() -> None:
    # 1. GTK 4.0 Light + Dark
    gtk4_light = THEME_ROOT / "gtk-4.0" / "gtk.css"
    gtk4_dark = THEME_ROOT / "gtk-4.0" / "gtk-dark.css"
    backup_light = BACKUP_GTK4 / "gtk-Light.css"
    if backup_light.is_file():
        shutil.copy2(backup_light, gtk4_light)
    if gtk4_light.is_file():
        import re

        txt4 = gtk4_light.read_text(encoding="utf-8", errors="ignore")
        txt4_fixed = re.sub(
            r"color-mix\(([^)]*?%\s+)(#[0-9A-Fa-f]{3,8})\)",
            r"color-mix(\1, \2)",
            txt4,
        )
        if txt4_fixed != txt4:
            gtk4_light.write_text(txt4_fixed, encoding="utf-8")
    _replace_or_append_block(gtk4_light, GTK_BEGIN, GTK_END, _GTK4_TAHOE_LIGHT)
    _replace_or_append_block(gtk4_light, APPS_BEGIN, APPS_END, _CORE_APPS_TAHOE_LIGHT)
    _replace_or_append_block(gtk4_dark, GTK_BEGIN, GTK_END, _GTK4_TAHOE_DARK)
    _replace_or_append_block(gtk4_dark, APPS_BEGIN, APPS_END, _CORE_APPS_TAHOE_DARK)

    # 2. GTK 3.0 Light + Dark
    gtk3_light = THEME_ROOT / "gtk-3.0" / "gtk.css"
    gtk3_dark = THEME_ROOT / "gtk-3.0" / "gtk-dark.css"
    if gtk3_dark.is_file():
        _replace_or_append_block(gtk3_dark, GTK_BEGIN, GTK_END, _GTK3_TAHOE_EXTRA_DARK)
        _build_light_gtk3_css(gtk3_dark, gtk3_light)

    # 3. GNOME Shell Theme
    shell_css = THEME_ROOT / "gnome-shell" / "gnome-shell.css"
    if shell_css.is_file():
        _replace_or_append_block(shell_css, SHELL_BEGIN, SHELL_END, _SHELL_TAHOE_BLOCK)

    # 4. Blur my Shell Stylesheet (fix typo line 3882 + Tahoe Light/Dark glass)
    bms_css = EXT_ROOT / "blur-my-shell@aunetx" / "stylesheet.css"
    if bms_css.is_file():
        txt = bms_css.read_text(encoding="utf-8", errors="ignore")
        # Fix upstream selector typo inside appfolder-dialogs-light block
        txt = txt.replace(
            ".appfolder-dialogs-dark .edit-folder-button:focus,\n"
            ".appfolder-dialogs-dark .icon-button:focus,\n"
            ".appfolder-dialogs-dark .page-navigation-arrow:focus {\n"
            "    box-shadow: inset 0 0 0 2px rgba(28, 113, 216, 0.5) !important;",
            ".appfolder-dialogs-light .edit-folder-button:focus,\n"
            ".appfolder-dialogs-light .icon-button:focus,\n"
            ".appfolder-dialogs-light .page-navigation-arrow:focus {\n"
            "    box-shadow: inset 0 0 0 2px rgba(28, 113, 216, 0.5) !important;",
        )
        bms_css.write_text(txt, encoding="utf-8")
        _replace_or_append_block(bms_css, SHELL_BEGIN, SHELL_END, _BMS_TAHOE_ADDITION)

    # 5. Niro Dock & Fallback Ubuntu Dock Stylesheet
    niro_dock_css = EXT_ROOT / "dock@niro.local" / "stylesheet.css"
    if niro_dock_css.is_file():
        _replace_or_append_block(niro_dock_css, DOCK_BEGIN, DOCK_END, _NIRO_DOCK_TAHOE)
    dock_css = EXT_ROOT / "ubuntu-dock@ubuntu.com" / "stylesheet.css"
    if dock_css.is_file():
        _replace_or_append_block(dock_css, DOCK_BEGIN, DOCK_END, _UBUNTU_DOCK_TAHOE)


if __name__ == "__main__":
    apply_all()
    print("Applied macOS 26 Tahoe Liquid Glass CSS patches cleanly.")
