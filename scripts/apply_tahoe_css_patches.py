#!/usr/bin/env python3
"""Apply idempotent macOS 26 Tahoe ("Liquid Glass") CSS refinements to:
- `assets/themes/Ubac/gtk-4.0/{gtk.css,gtk-dark.css}`
- `assets/themes/Ubac/gtk-3.0/{gtk.css,gtk-dark.css}`
- `assets/themes/Ubac/gnome-shell/gnome-shell.css`
- `assets/extensions/blur-my-shell@aunetx/stylesheet.css`
- `assets/extensions/dock@niro.local/stylesheet.css`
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
DOCK_BEGIN = "/* >>> UBAC-TAHOE-DOCK-BEGIN */"
DOCK_END = "/* <<< UBAC-TAHOE-DOCK-END */"
APPS_BEGIN = "/* >>> UBAC-TAHOE-CORE-APPS-BEGIN */"
APPS_END = "/* <<< UBAC-TAHOE-CORE-APPS-END */"


def _replace_or_append_block(path: Path, begin: str, end: str, body: str) -> None:
    txt = path.read_text(encoding="utf-8", errors="ignore")
    # Clean older un-arrowed dock markers if present
    txt = re.sub(
        r"/\* UBAC-TAHOE-DOCK-BEGIN \*/.*?/\* UBAC-TAHOE-DOCK-END \*/\s*",
        "",
        txt,
        flags=re.DOTALL,
    )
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
  --view-bg-color: #f4f7fc;
  --view-fg-color: #161b24;
  --headerbar-bg-color: transparent;
  --headerbar-fg-color: #161b24;
  --headerbar-backdrop-color: transparent;
  --headerbar-shade-color: transparent;
  --sidebar-bg-color: rgba(255, 255, 255, 0.80);
  --sidebar-fg-color: #161b24;
  --sidebar-backdrop-color: rgba(246, 248, 252, 0.82);
  --secondary-sidebar-bg-color: #ffffff;
  --card-bg-color: #ffffff;
  --popover-bg-color: rgba(252, 253, 255, 0.94);
  --window-radius: 22px;
}

@define-color window_bg_color #f4f7fc;
@define-color view_bg_color #f4f7fc;
@define-color card_bg_color #ffffff;
@define-color headerbar_bg_color transparent;
@define-color headerbar_border_color transparent;

window.csd,
window.background.csd {
  border-radius: var(--window-radius, 24px);
  background-color: #f4f7fc;
  box-shadow: 0 20px 52px rgba(15, 23, 42, 0.16),
              0 0 0 1px rgba(15, 23, 42, 0.09),
              inset 0 1px 0 rgba(255, 255, 255, 0.94);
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
  --window-radius: 18px;
  border-radius: 18px;
}

/* macOS top-left Traffic Lights (Red-Yellow-Green) */
windowcontrols > button {
  min-width: 12px;
  min-height: 12px;
  padding: 0;
  margin: 0 4px;
  color: transparent;
  background: none;
  border: none;
  box-shadow: none;
}

windowcontrols > button > image {
  min-width: 12px;
  min-height: 12px;
  border-radius: 999px;
  padding: 0.4px;
}

windowcontrols > button.close > image {
  background-color: #ff5f57;
  box-shadow: inset 0 0 0 0.5px rgba(0, 0, 0, 0.16), inset 0 1px 0 rgba(255, 255, 255, 0.25);
}

windowcontrols > button.minimize > image {
  background-color: #febc2e;
  box-shadow: inset 0 0 0 0.5px rgba(0, 0, 0, 0.14), inset 0 1px 0 rgba(255, 255, 255, 0.25);
}

windowcontrols > button.maximize > image {
  background-color: #28c840;
  box-shadow: inset 0 0 0 0.5px rgba(0, 0, 0, 0.14), inset 0 1px 0 rgba(255, 255, 255, 0.25);
}

windowcontrols > button:backdrop > image {
  background-color: rgba(0, 0, 0, 0.16);
  box-shadow: none;
}

windowcontrols > button.close:hover > image {
  background-color: #e64940;
}

windowcontrols > button.minimize:hover > image {
  background-color: #e5a81d;
}

windowcontrols > button.maximize:hover > image {
  background-color: #1fb035;
}

switch:checked {
  background-color: #34c759;
}

switch:checked > slider {
  background-color: #ffffff;
}

/* Seamless headerbar without hard bar split over right pane */
headerbar,
window.background.csd headerbar,
window.background.csd > contents > headerbar,
overlay-split-view > widget > toolbarview > .top-bar,
toolbarview > .top-bar,
toolbarview > .top-bar > headerbar,
adw-toolbar-view > .top-bar,
.top-bar.raised {
  background-image: none;
  background-color: transparent;
  border-bottom: none;
  box-shadow: none;
}

window.background > contents > toastoverlay > leaflet > box + separator,
.titlebar:not(headerbar) > separator,
overlay-split-view > separator {
  background-color: transparent;
  background-image: none;
}

/* Full-height flush translucent Tahoe sidebar without double-framed rectangular outer corners */
overlay-split-view > widget.sidebar-pane,
.sidebar-pane,
.sidebar-pane > toolbarview,
window.background.csd leaflet > box > scrolledwindow > viewport > list.navigation-sidebar {
  background-image: linear-gradient(180deg, rgba(235, 244, 250, 0.94) 0%, rgba(226, 238, 247, 0.90) 100%);
  border-radius: 0;
  margin: 0;
  border-right: 1px solid rgba(15, 23, 42, 0.08);
  box-shadow: inset 1px 0 0 rgba(255, 255, 255, 0.72);
}

.sidebar-pane > toolbarview,
.sidebar-pane > toolbarview > .top-bar,
.sidebar-pane list.navigation-sidebar,
.sidebar-pane scrolledwindow {
  margin: 0;
  background-image: none;
  background-color: transparent;
  border: none;
  box-shadow: none;
}

list.navigation-sidebar {
  background-color: transparent;
  background-image: none;
  padding: 4px 0;
}

list.navigation-sidebar > row {
  border-radius: 8px;
  margin: 1px 8px;
  min-height: 30px;
}

list.navigation-sidebar > row:selected {
  background-image: linear-gradient(180deg, color-mix(in srgb, #ffffff 12%, @accent_bg_color), @accent_bg_color);
  color: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28), 0 2px 6px alpha(@accent_bg_color, 0.24);
}

/* Grouped boxed lists */
list.boxed-list {
  border-radius: 12px;
  background-color: #ffffff;
  border: 1px solid rgba(15, 23, 42, 0.07);
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
}

list.boxed-list > row {
  background-color: transparent;
}

/* Liquid Glass headerbar capsules and pill buttons */
headerbar button:not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize),
button.pill:not(.suggested-action):not(.destructive-action),
.toolbar button:not(.suggested-action):not(.destructive-action) {
  border-radius: 999px;
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.92) 0%, rgba(242, 245, 251, 0.80) 100%);
  border: 1px solid rgba(15, 23, 42, 0.10);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.96), 0 1px 4px rgba(15, 23, 42, 0.06);
  color: #161b24;
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize):hover,
button.pill:not(.suggested-action):not(.destructive-action):hover {
  background-image: linear-gradient(180deg, #ffffff 0%, rgba(235, 240, 249, 0.94) 100%);
  border-color: rgba(15, 23, 42, 0.16);
}

headerbar .linked {
  border-radius: 999px;
  padding: 2px;
  background-color: rgba(255, 255, 255, 0.68);
  border: 1px solid rgba(15, 23, 42, 0.10);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.92), 0 2px 6px rgba(15, 23, 42, 0.05);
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
  background-color: rgba(255, 255, 255, 0.92);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.98), 0 1px 3px rgba(15, 23, 42, 0.07);
}

button.suggested-action {
  border-radius: 999px;
  background-image: linear-gradient(180deg, color-mix(in srgb, #ffffff 14%, @accent_bg_color), @accent_bg_color);
  border: 1px solid rgba(255, 255, 255, 0.28);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.36), 0 3px 10px alpha(@accent_bg_color, 0.26);
}

popover > contents {
  border-radius: 16px;
  background-color: rgba(252, 253, 255, 0.95);
  border: 1px solid rgba(15, 23, 42, 0.09);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.96), 0 14px 36px rgba(15, 23, 42, 0.16);
}
"""

_GTK4_TAHOE_DARK = r"""
:root {
  --window-bg-color: #1c1d21;
  --window-fg-color: #f2f4f8;
  --view-bg-color: #1c1d21;
  --view-fg-color: #f2f4f8;
  --headerbar-bg-color: transparent;
  --headerbar-fg-color: #f5f7fb;
  --headerbar-backdrop-color: transparent;
  --headerbar-shade-color: transparent;
  --sidebar-bg-color: rgba(42, 44, 52, 0.86);
  --sidebar-fg-color: #f2f4f8;
  --sidebar-backdrop-color: rgba(34, 36, 42, 0.86);
  --secondary-sidebar-bg-color: #191a1e;
  --card-bg-color: #26282e;
  --popover-bg-color: rgba(34, 36, 44, 0.94);
  --window-radius: 22px;
}

@define-color window_bg_color #1c1d21;
@define-color view_bg_color #1c1d21;
@define-color card_bg_color #26282e;
@define-color headerbar_bg_color transparent;
@define-color headerbar_border_color transparent;
@define-color dialog_bg_color #22242a;
@define-color popover_bg_color rgba(34, 36, 44, 0.94);

window.csd,
window.background.csd,
.background,
.background.view {
  background-color: #1c1d21;
}

window.csd,
window.background.csd {
  border-radius: var(--window-radius, 24px);
  box-shadow: 0 22px 58px rgba(0, 0, 0, 0.56),
              0 0 0 1px rgba(255, 255, 255, 0.11),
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
  --window-radius: 18px;
  border-radius: 18px;
}

/* macOS top-left Traffic Lights (Red-Yellow-Green) */
windowcontrols > button {
  min-width: 12px;
  min-height: 12px;
  padding: 0;
  margin: 0 4px;
  color: transparent;
  background: none;
  border: none;
  box-shadow: none;
}

windowcontrols > button > image {
  min-width: 12px;
  min-height: 12px;
  border-radius: 999px;
  padding: 0.4px;
}

windowcontrols > button.close > image {
  background-color: #fd5f51;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28), 0 1px 2px rgba(0, 0, 0, 0.25);
}

windowcontrols > button.minimize > image {
  background-color: #fdbe04;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28), 0 1px 2px rgba(0, 0, 0, 0.25);
}

windowcontrols > button.maximize > image {
  background-color: #38c76a;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28), 0 1px 2px rgba(0, 0, 0, 0.25);
}

windowcontrols > button:backdrop > image {
  background-color: rgba(255, 255, 255, 0.16);
  box-shadow: none;
}

windowcontrols > button.close:hover > image {
  background-color: #ff453a;
}

windowcontrols > button.minimize:hover > image {
  background-color: #ffd60a;
}

windowcontrols > button.maximize:hover > image {
  background-color: #30d158;
}

switch:checked {
  background-color: #30d158;
}

switch:checked > slider {
  background-color: #ffffff;
}

/* Seamless headerbar without horizontal divider cutting across detail pane */
headerbar,
window.background.csd headerbar,
window.background.csd > contents > headerbar,
window.background.csd > dialog-host > widget > widget > box > leaflet > headerbar.titlebar.tweak-titlebar-right,
window.background.csd > contents > leaflet.unfolded > box > stack > widget > box > widget > headerbar,
overlay-split-view > widget > toolbarview > .top-bar,
toolbarview > .top-bar,
toolbarview > .top-bar > headerbar,
adw-toolbar-view > .top-bar,
.top-bar.raised {
  background-image: none;
  background-color: transparent;
  border-bottom: none;
  box-shadow: none;
}

window.background > contents > toastoverlay > leaflet > box + separator,
.titlebar:not(headerbar) > separator,
overlay-split-view > separator {
  background-color: transparent;
  background-image: none;
}

/* Full-height seamless translucent Tahoe 26 sidebar (zero double outer borders) */
overlay-split-view > widget.sidebar-pane,
.sidebar-pane,
.sidebar-pane > toolbarview,
window.background.csd > dialog-host > widget > widget > box > leaflet list.navigation-sidebar,
window.background.csd leaflet > box > scrolledwindow > viewport > list.navigation-sidebar {
  background-image: linear-gradient(180deg, rgba(40, 42, 48, 0.96) 0%, rgba(32, 34, 40, 0.94) 100%);
  border-radius: 0;
  margin: 0;
  border-right: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow: inset 1px 0 0 rgba(255, 255, 255, 0.04);
}

.sidebar-pane > toolbarview,
.sidebar-pane > toolbarview > .top-bar,
.sidebar-pane list.navigation-sidebar,
.sidebar-pane scrolledwindow {
  margin: 0;
  background-image: none;
  background-color: transparent;
  border: none;
  box-shadow: none;
}

list.navigation-sidebar {
  background-color: transparent;
  background-image: none;
  padding: 4px 0;
}

list.navigation-sidebar > row {
  border-radius: 8px;
  margin: 1px 8px;
  min-height: 30px;
}

list.navigation-sidebar > row:selected {
  background-image: linear-gradient(180deg, #1b88ff 0%, #0a78f0 100%);
  color: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.24), 0 2px 8px rgba(10, 120, 240, 0.30);
}

/* Grouped boxed lists matching macOS Tahoe 26 Settings rows */
list.boxed-list {
  border-radius: 12px;
  background-color: #26282e;
  border: 1px solid rgba(255, 255, 255, 0.075);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

list.boxed-list > row {
  background-color: transparent;
  border-bottom-color: rgba(255, 255, 255, 0.06);
}

/* Liquid Glass headerbar capsules and pill action buttons */
headerbar button:not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize),
button.pill:not(.suggested-action):not(.destructive-action),
.toolbar button:not(.suggested-action):not(.destructive-action) {
  border-radius: 999px;
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.12) 0%, rgba(255, 255, 255, 0.06) 100%);
  border: 1px solid rgba(255, 255, 255, 0.13);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16), 0 2px 6px rgba(0, 0, 0, 0.22);
  color: #f4f6fb;
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize):hover,
button.pill:not(.suggested-action):not(.destructive-action):hover {
  background-image: linear-gradient(180deg, rgba(255, 255, 255, 0.19) 0%, rgba(255, 255, 255, 0.10) 100%);
  border-color: rgba(255, 255, 255, 0.22);
}

headerbar .linked {
  border-radius: 999px;
  padding: 2px;
  background-color: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12), 0 2px 8px rgba(0, 0, 0, 0.20);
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

/* Native macOS Tahoe dark row/dialog action buttons ("Update Tonight" / "Update Now") */
button.text-button:not(.flat):not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize):not(.ubac-mode-card):not(.ubac-wallpaper-quick-tile):not(.ubac-swatch-btn):not(.ubac-glass-btn):not(.ubac-star-border-btn) {
  border-radius: 9px;
  background-image: none;
  background-color: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.10);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.10);
  color: #f4f6fb;
}

button.text-button:not(.flat):not(.suggested-action):not(.destructive-action):not(.close):not(.maximize):not(.minimize):not(.ubac-mode-card):not(.ubac-wallpaper-quick-tile):not(.ubac-swatch-btn):not(.ubac-glass-btn):not(.ubac-star-border-btn):hover {
  background-color: rgba(255, 255, 255, 0.18);
}

button.suggested-action {
  border-radius: 999px;
  background-image: linear-gradient(180deg, color-mix(in srgb, #ffffff 14%, @accent_bg_color), @accent_bg_color);
  border: 1px solid rgba(255, 255, 255, 0.24);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.28), 0 3px 12px alpha(@accent_bg_color, 0.34);
}

popover > contents {
  border-radius: 16px;
  background-color: rgba(34, 36, 44, 0.94);
  border: 1px solid rgba(255, 255, 255, 0.13);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.13), 0 16px 40px rgba(0, 0, 0, 0.46);
}
"""

_GTK3_TAHOE_EXTRA_DARK = r"""
window.background.csd,
decoration {
  border-radius: 24px;
  background-color: #1c1d21;
}

headerbar button.titlebutton.close {
  background-color: #fd5f51;
}

headerbar button.titlebutton.minimize {
  background-color: #fdbe04;
}

headerbar button.titlebutton.maximize {
  background-color: #38c76a;
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton),
button.suggested-action {
  border-radius: 999px;
}

popover.background,
menu,
.context-menu {
  border-radius: 16px;
  background-color: rgba(34, 36, 44, 0.94);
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
  height: 26px !important;
  font-size: 13px !important;
  font-weight: 500 !important;
}

#panel .panel-button,
#panel .panel-status-indicators-box,
#panel .panel-status-menu-box,
#panel .panel-button > *,
#panel StWidget.panel-button {
  -natural-hpadding: 6px !important;
  -minimum-hpadding: 4px !important;
  border-radius: 6px !important;
  margin: 2px 1px !important;
  background-color: transparent !important;
  background-image: none !important;
  border: none !important;
  box-shadow: none !important;
  color: rgba(255, 255, 255, 0.96) !important;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.28) !important;
}

#panel .panel-button:hover,
#panel .panel-button:active,
#panel .panel-button:overview,
#panel .panel-button:checked {
  background-color: rgba(255, 255, 255, 0.14) !important;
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
  background-color: rgba(30, 32, 40, 0.38);
  border-radius: 28px !important;
  border: 1px solid rgba(255, 255, 255, 0.18);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18), 0 20px 52px rgba(0, 0, 0, 0.34);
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
  border-radius: 22px !important;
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
    background: rgba(255, 255, 255, 0.22) !important;
    background-color: rgba(255, 255, 255, 0.22) !important;
    border: 1px solid rgba(255, 255, 255, 0.62) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.78), 0 10px 30px rgba(0, 0, 0, 0.14) !important;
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
    background: rgba(24, 26, 34, 0.44) !important;
    background-color: rgba(24, 26, 34, 0.44) !important;
    border: 1px solid rgba(255, 255, 255, 0.20) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18), 0 12px 34px rgba(0, 0, 0, 0.40) !important;
    border-radius: 22px !important;
}

.dark-dash .dash-separator,
#dash.dark-dash .dash-separator,
.multimonitor-dock.dark-dash .dash-separator {
    background-color: rgba(255, 255, 255, 0.24) !important;
}

/* App Folder Light & Dark Blur + Text Color Clarity */
.app-folder-dialog.appfolder-dialogs-light {
    color: rgba(15, 20, 30, 0.94) !important;
    background-color: rgba(255, 255, 255, 0.36) !important;
    border: 1px solid rgba(255, 255, 255, 0.66) !important;
    border-radius: 28px !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.80), 0 18px 48px rgba(0, 0, 0, 0.16) !important;
}

.app-folder-dialog.appfolder-dialogs-dark {
    color: rgba(255, 255, 255, 0.94) !important;
    background-color: rgba(24, 26, 34, 0.44) !important;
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
    background: rgba(255, 255, 255, 0.36) !important;
    border: 1px solid rgba(255, 255, 255, 0.62) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.80), 0 16px 40px rgba(0, 0, 0, 0.14) !important;
    color: rgba(15, 20, 30, 0.92) !important;
}

.bms-popup-background-light .quick-toggle,
.bms-popup-background-light .quick-toggle-has-menu .quick-toggle-menu-button,
.bms-popup-background-light .icon-button,
.bms-popup-background-light .button {
    background-color: rgba(255, 255, 255, 0.48) !important;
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
    background: rgba(24, 26, 34, 0.46) !important;
    border: 1px solid rgba(255, 255, 255, 0.16) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 18px 44px rgba(0, 0, 0, 0.44) !important;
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

_NIRO_DOCK_TAHOE = r"""
#niroDock {
  margin-bottom: 8px;
}

.dock-bg {
  border-radius: 22px;
  border: 1px solid rgba(255, 255, 255, 0.24);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.34), 0 12px 32px rgba(0, 0, 0, 0.32);
}

.dock-separator {
  width: 1px;
  height: 30px;
  background-color: rgba(255, 255, 255, 0.26);
  margin: 0 5px;
}

.dock-indicator-dot,
.dock-icon:checked .dock-indicator-dot {
  width: 4.5px !important;
  height: 4.5px !important;
  border-radius: 99px !important;
  background-color: rgba(255, 255, 255, 0.92) !important;
}

.dock-notification-badge {
  background-color: #ff3b30 !important;
}

.dock-preview-focused {
  border: 2px solid #0a84ff !important;
}
"""

_CORE_APPS_TAHOE_LIGHT = r"""
/* Native GNOME Files (Finder Tahoe Light) */
window.nautilus-window.csd {
  border-radius: 22px;
  background-color: #f4f7fc;
}

window.nautilus-window .navigation-sidebar,
window.nautilus-window placessidebar,
window.nautilus-window placessidebar > viewport > list {
  background-color: transparent;
  background-image: none;
}

window.nautilus-window .nautilus-path-bar,
window.nautilus-window .path-bar-box {
  border-radius: 999px;
  background-color: rgba(255, 255, 255, 0.78);
  border: 1px solid rgba(15, 23, 42, 0.09);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.92);
}

window.nautilus-window .floating-bar {
  background-color: rgba(255, 255, 255, 0.90);
  border: 1px solid rgba(15, 23, 42, 0.09);
  border-radius: 999px;
  padding: 4px 12px;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.10);
}

/* Native GNOME Ptyxis Terminal (Tahoe Light) */
window.ptyxis-window.csd {
  border-radius: 22px;
}

window.ptyxis-window tabbar .tab {
  border-radius: 999px;
  margin: 3px 2px;
}

/* Native GNOME Text Editor / Notes (Tahoe Light) */
window.org-gnome-TextEditor.csd,
window.text-editor.csd {
  border-radius: 22px;
  background-color: #ffffff;
}
"""

_CORE_APPS_TAHOE_DARK = r"""
/* Native GNOME Files (Finder Tahoe Dark matching screenshot) */
window.nautilus-window.csd {
  border-radius: 22px;
  background-color: #1c1d21;
}

window.nautilus-window .navigation-sidebar,
window.nautilus-window placessidebar,
window.nautilus-window placessidebar > viewport > list {
  background-color: transparent;
  background-image: none;
}

window.nautilus-window .nautilus-path-bar,
window.nautilus-window .path-bar-box {
  border-radius: 999px;
  background-color: rgba(255, 255, 255, 0.08);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.10);
}

window.nautilus-window .floating-bar {
  background-color: rgba(34, 36, 44, 0.88);
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  padding: 4px 12px;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.36);
}

/* Native GNOME Ptyxis Terminal (Tahoe Dark) */
window.ptyxis-window.csd {
  border-radius: 22px;
  background-color: #16181e;
}

window.ptyxis-window tabbar .tab {
  border-radius: 999px;
  margin: 3px 2px;
}

/* Native GNOME Text Editor / Notes (Tahoe Dark) */
window.org-gnome-TextEditor.csd,
window.text-editor.csd {
  border-radius: 22px;
  background-color: #1c1d21;
}
"""


def _build_light_gtk3_css(dark_gtk3_path: Path, light_gtk3_path: Path) -> None:
    raw = dark_gtk3_path.read_text(encoding="utf-8", errors="ignore")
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
        ("rgba(51, 51, 51, 0.96)", "rgba(255, 255, 255, 0.88)"),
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
  border-radius: 22px;
  box-shadow: 0 18px 46px rgba(15, 23, 42, 0.16), 0 0 0 1px rgba(15, 23, 42, 0.08);
}

list.navigation-sidebar,
window.background.csd > leaflet > box > scrolledwindow > viewport > list.navigation-sidebar {
  background-color: rgba(235, 244, 250, 0.94);
  border-radius: 0;
  margin: 0;
  border-right: 1px solid rgba(15, 23, 42, 0.08);
}

headerbar button:not(.suggested-action):not(.destructive-action):not(.titlebutton),
button.suggested-action {
  border-radius: 999px;
}

popover.background,
menu,
.context-menu {
  border-radius: 16px;
  background-color: rgba(252, 253, 255, 0.95);
  color: #161b24;
  border: 1px solid rgba(15, 23, 42, 0.09);
}
""",
    )


def apply_all() -> None:
    gtk4_light = THEME_ROOT / "gtk-4.0" / "gtk.css"
    gtk4_dark = THEME_ROOT / "gtk-4.0" / "gtk-dark.css"
    backup_light = BACKUP_GTK4 / "gtk-Light.css"
    if backup_light.is_file():
        shutil.copy2(backup_light, gtk4_light)
    if gtk4_light.is_file():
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

    gtk3_light = THEME_ROOT / "gtk-3.0" / "gtk.css"
    gtk3_dark = THEME_ROOT / "gtk-3.0" / "gtk-dark.css"
    if gtk3_dark.is_file():
        _replace_or_append_block(gtk3_dark, GTK_BEGIN, GTK_END, _GTK3_TAHOE_EXTRA_DARK)
        _build_light_gtk3_css(gtk3_dark, gtk3_light)

    shell_css = THEME_ROOT / "gnome-shell" / "gnome-shell.css"
    if shell_css.is_file():
        _replace_or_append_block(shell_css, SHELL_BEGIN, SHELL_END, _SHELL_TAHOE_BLOCK)

    bms_css = EXT_ROOT / "blur-my-shell@aunetx" / "stylesheet.css"
    if bms_css.is_file():
        txt = bms_css.read_text(encoding="utf-8", errors="ignore")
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

    niro_dock_css = EXT_ROOT / "dock@niro.local" / "stylesheet.css"
    if niro_dock_css.is_file():
        _replace_or_append_block(niro_dock_css, DOCK_BEGIN, DOCK_END, _NIRO_DOCK_TAHOE)
    dock_css = EXT_ROOT / "ubuntu-dock@ubuntu.com" / "stylesheet.css"
    if dock_css.is_file():
        _replace_or_append_block(dock_css, DOCK_BEGIN, DOCK_END, _UBUNTU_DOCK_TAHOE)


if __name__ == "__main__":
    apply_all()
    print("Applied macOS 26 Tahoe Liquid Glass CSS patches cleanly.")
