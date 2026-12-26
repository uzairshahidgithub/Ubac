#!/usr/bin/env python3
"""Fetch and bundle authentic Apple iOS/macOS SF Symbols, Control Center / Status Bar
symbolic icons, and macOS app/hardware icons.

Sources (queried at build/staging time; bundled offline inside the .deb):
1. Iconify Framework7 (f7) MIT Apple SF-Symbols set ->
   - GTK4 app UI symbolic SVGs: assets/icons/hicolor/scalable/actions/ubac-sf-<name>-symbolic.svg
   - GNOME Shell Control Center & Top Status Bar symbolic SVGs:
     * assets/themes/Ubac/gnome-shell/icons/scalable/status/
     * assets/icons/Ubac-Icons-Dark/status/symbolic/
     * assets/icons/Ubac-Icons-Light/status/symbolic/
2. macOSicons API (https://api.macosicons.com/api/v1/search) ->
   assets/icons/macos-api/<slug>.png + MANIFEST.json
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent.parent
SF_DEST_DIR = ROOT_DIR / "assets" / "icons" / "hicolor" / "scalable" / "actions"
MACOS_DEST_DIR = ROOT_DIR / "assets" / "icons" / "macos-api"

SHELL_STATUS_DEST = ROOT_DIR / "assets" / "themes" / "Ubac" / "gnome-shell" / "icons" / "scalable" / "status"
DARK_STATUS_DEST = ROOT_DIR / "assets" / "icons" / "Ubac-Icons-Dark" / "status" / "symbolic"
LIGHT_STATUS_DEST = ROOT_DIR / "assets" / "icons" / "Ubac-Icons-Light" / "status" / "symbolic"

ICONIFY_BASE = "https://api.iconify.design/f7"
MACOSICONS_SEARCH = "https://api.macosicons.com/api/v1/search"

# Canonical Apple SF Symbol names fetched from Framework7 iOS/macOS icon set
SF_SYMBOLS: tuple[str, ...] = (
    "circle-lefthalf-fill",
    "textformat-abc",
    "textformat-size",
    "square-grid-2x2-fill",
    "speedometer",
    "clock-fill",
    "arrow-counterclockwise",
    "info-circle-fill",
    "gear",
    "gear-alt-fill",
    "cloud-sun-fill",
    "sidebar-left",
    "chevron-up",
    "chevron-down",
    "chevron-right",
    "chevron-left",
    "checkmark",
    "plus",
    "folder-fill",
    "photo-on-rectangle",
    "arrow-clockwise",
    "arrow-uturn-left",
    "trash",
    "doc-on-doc",
    "desktopcomputer",
    "macwindow",
    "search",
    "ellipsis",
    "sparkles",
    "pin-fill",
    "slider-horizontal-3",
    # Control Center & Status Bar SF symbols
    "wifi",
    "wifi-slash",
    "wifi-exclamationmark",
    "antenna-radiowaves-left-right",
    "battery-100",
    "battery-25",
    "battery-0",
    "bolt-fill",
    "speaker-3-fill",
    "speaker-2-fill",
    "speaker-1-fill",
    "speaker-slash-fill",
    "mic-fill",
    "mic-slash-fill",
    "sun-max-fill",
    "moon-fill",
    "moon-stars-fill",
    "airplane",
    "lock-fill",
    "power",
    "bell-fill",
    "bell-slash-fill",
    "camera-fill",
    "lock-rotation",
    "lock-rotation-open",
    "personalhotspot",
    "keyboard",
    "globe",
    "gauge",
    "gauge-badge-minus",
    "gauge-badge-plus",
)

# Authentic macOS app & hardware icons via api.macosicons.com (transparent lowResPngUrl)
MACOS_APP_QUERIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("macbook-pro", "MacBook Pro Silver", ("silver", "macbook pro (silver)")),
    ("macos-os", "macOS Sequoia", ("sequoia",)),
    ("macintosh-hd", "Macintosh HD", ("macintosh hd",)),
    ("system-settings", "System Settings", ("system settings",)),
    ("font-book", "Font Book", ("font book",)),
    ("time-machine", "Time Machine", ("time machine",)),
    ("sidebar-appearance", "Dark Mode", ("dark mode",)),
    ("sidebar-extensions", "Gnome Extensions", ("gnome extensions",)),
    ("sidebar-performance", "Activity Monitor", ("activity monitor",)),
    ("sidebar-about", "System Information", ("system information",)),
)

# Clean Apple Bluetooth symbolic SVG (16x16 standard GTK symbolic path)
_APPLE_BLUETOOTH_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
    '  <path fill="#2e3436" d="M8.5 1.3a.6.6 0 0 0-.96.48v4.86L4.9 4.18a.6.6 0 1 0-.82.88l3.18 2.94-3.18 2.94a.6.6 0 1 0 .82.88l2.64-2.46v4.86a.6.6 0 0 0 .96.48l3.6-2.8a.6.6 0 0 0 .04-.92L9.48 8l2.66-2.18a.6.6 0 0 0-.04-.92l-3.6-3.6zm.24 1.72 2.02 1.66-2.02 1.66V3.02zm0 6.64 2.02 1.66-2.02 1.66V9.66z"/>\n'
    '</svg>\n'
)
_APPLE_BLUETOOTH_OFF_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
    '  <path fill="#2e3436" fill-opacity="0.45" d="M8.5 1.3a.6.6 0 0 0-.96.48v4.86L4.9 4.18a.6.6 0 1 0-.82.88l3.18 2.94-3.18 2.94a.6.6 0 1 0 .82.88l2.64-2.46v4.86a.6.6 0 0 0 .96.48l3.6-2.8a.6.6 0 0 0 .04-.92L9.48 8l2.66-2.18a.6.6 0 0 0-.04-.92l-3.6-3.6z"/>\n'
    '  <path fill="#2e3436" d="M2.2 2.2a.6.6 0 0 1 .85 0l10.75 10.75a.6.6 0 0 1-.85.85L2.2 3.05a.6.6 0 0 1 0-.85z"/>\n'
    '</svg>\n'
)
# Crisp Apple macOS Control Center double-pill icon for Quick Settings button
_APPLE_CONTROL_CENTER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
    '  <path fill="#2e3436" fill-rule="evenodd" d="M4.25 2A2.25 2.25 0 0 0 2 4.25v.5A2.25 2.25 0 0 0 4.25 7h7.5A2.25 2.25 0 0 0 14 4.75v-.5A2.25 2.25 0 0 0 11.75 2h-7.5zm0 1.2h7.5c.58 0 1.05.47 1.05 1.05v.5c0 .58-.47 1.05-1.05 1.05h-7.5A1.05 1.05 0 0 1 3.2 4.75v-.5c0-.58.47-1.05 1.05-1.05zM10.9 5.5a1 1 0 1 0 0-2 1 1 0 0 0 0 2z"/>\n'
    '  <path fill="#2e3436" d="M4.25 9A2.25 2.25 0 0 0 2 11.25v.5A2.25 2.25 0 0 0 4.25 14h7.5A2.25 2.25 0 0 0 14 11.75v-.5A2.25 2.25 0 0 0 11.75 9h-7.5zm.85 1.5a1 1 0 1 1 0 2 1 1 0 0 1 0-2z"/>\n'
    '</svg>\n'
)

# Tiered macOS SF-weight Wi-Fi signal strength SVGs (`opacity="0.3"` for inactive outer arcs)
def _wifi_svg(bars: int) -> str:
    def op(level: int) -> str:
        return '' if bars >= level else ' opacity="0.3"'

    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        '  <circle fill="#2e3436" cx="8.00" cy="13.00" r="1.55"/>\n'
        f'  <g{op(1)}><path fill="#2e3436" d="M4.12 9.85A5.4 5.4 0 0 1 11.88 9.85L10.59 11.10A3.6 3.6 0 0 0 5.41 11.10Z"/><circle fill="#2e3436" cx="4.76" cy="10.47" r="0.90"/><circle fill="#2e3436" cx="11.24" cy="10.47" r="0.90"/></g>\n'
        f'  <g{op(2)}><path fill="#2e3436" d="M1.96 7.76A8.4 8.4 0 0 1 14.04 7.76L12.75 9.02A6.6 6.6 0 0 0 3.25 9.02Z"/><circle fill="#2e3436" cx="2.60" cy="8.39" r="0.90"/><circle fill="#2e3436" cx="13.40" cy="8.39" r="0.90"/></g>\n'
        f'  <g{op(3)}><path fill="#2e3436" d="M-0.20 5.68A11.4 11.4 0 0 1 16.20 5.68L14.91 6.93A9.6 9.6 0 0 0 1.09 6.93Z"/><circle fill="#2e3436" cx="0.45" cy="6.31" r="0.90"/><circle fill="#2e3436" cx="15.55" cy="6.31" r="0.90"/></g>\n'
        '</svg>\n'
    )


_WIFI_DISABLED_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
    '  <g opacity="0.35">\n'
    '    <circle fill="#2e3436" cx="8.00" cy="13.00" r="1.55"/>\n'
    '    <path fill="#2e3436" d="M4.12 9.85A5.4 5.4 0 0 1 11.88 9.85L10.59 11.10A3.6 3.6 0 0 0 5.41 11.10Z"/>\n'
    '    <path fill="#2e3436" d="M1.96 7.76A8.4 8.4 0 0 1 14.04 7.76L12.75 9.02A6.6 6.6 0 0 0 3.25 9.02Z"/>\n'
    '    <path fill="#2e3436" d="M-0.20 5.68A11.4 11.4 0 0 1 16.20 5.68L14.91 6.93A9.6 9.6 0 0 0 1.09 6.93Z"/>\n'
    '  </g>\n'
    '  <path fill="#2e3436" d="M2.22 2.22a0.75 0.75 0 0 1 1.06 0l10.5 10.5a0.75 0.75 0 1 1-1.06 1.06L2.22 3.28a0.75 0.75 0 0 1 0-1.06Z"/>\n'
    '</svg>\n'
)
_WIFI_NO_ROUTE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
    '  <g opacity="0.35">\n'
    '    <circle fill="#2e3436" cx="8.00" cy="13.00" r="1.55"/>\n'
    '    <path fill="#2e3436" d="M4.12 9.85A5.4 5.4 0 0 1 11.88 9.85L10.59 11.10A3.6 3.6 0 0 0 5.41 11.10Z"/>\n'
    '    <path fill="#2e3436" d="M1.96 7.76A8.4 8.4 0 0 1 14.04 7.76L12.75 9.02A6.6 6.6 0 0 0 3.25 9.02Z"/>\n'
    '    <path fill="#2e3436" d="M-0.20 5.68A11.4 11.4 0 0 1 16.20 5.68L14.91 6.93A9.6 9.6 0 0 0 1.09 6.93Z"/>\n'
    '  </g>\n'
    '  <rect fill="#2e3436" x="7.1" y="2.0" width="1.8" height="7.4" rx="0.9"/>\n'
    '  <circle fill="#2e3436" cx="8.0" cy="11.2" r="1.0"/>\n'
    '</svg>\n'
)

# GNOME Shell Control Center & Status Bar icon name -> SF symbol filename
GNOME_STATUS_SF_MAP: dict[str, str] = {
    # Wi-Fi / Network hotspot & wired
    "network-wireless-hotspot-symbolic": "personalhotspot",
    "network-wired-symbolic": "globe",
    "network-wired-disconnected-symbolic": "globe",
    "network-offline-symbolic": "wifi-slash",
    # Audio & Microphone
    "audio-volume-high-symbolic": "speaker-3-fill",
    "audio-volume-overamplified-symbolic": "speaker-3-fill",
    "audio-volume-medium-symbolic": "speaker-2-fill",
    "audio-volume-low-symbolic": "speaker-1-fill",
    "audio-volume-muted-symbolic": "speaker-slash-fill",
    "audio-volume-muted-blocking-symbolic": "speaker-slash-fill",
    "audio-input-microphone-high-symbolic": "mic-fill",
    "audio-input-microphone-medium-symbolic": "mic-fill",
    "audio-input-microphone-low-symbolic": "mic-fill",
    "audio-input-microphone-muted-symbolic": "mic-slash-fill",
    "microphone-sensitivity-high-symbolic": "mic-fill",
    "microphone-sensitivity-medium-symbolic": "mic-fill",
    "microphone-sensitivity-low-symbolic": "mic-fill",
    "microphone-sensitivity-muted-symbolic": "mic-slash-fill",
    "microphone-disabled-symbolic": "mic-slash-fill",
    # Display / Dark Mode / Night Light / Airplane / Lock / Settings / Power
    "display-brightness-symbolic": "sun-max-fill",
    "keyboard-brightness-symbolic": "sun-max-fill",
    "night-light-symbolic": "moon-stars-fill",
    "dark-mode-symbolic": "circle-lefthalf-fill",
    "weather-clear-night-symbolic": "moon-fill",
    "airplane-mode-symbolic": "airplane",
    "airplane-mode-disabled-symbolic": "airplane",
    "system-lock-screen-symbolic": "lock-fill",
    "lock-small-symbolic": "lock-fill",
    "system-shutdown-symbolic": "power",
    "preferences-system-symbolic": "gear",
    "emblem-system-symbolic": "gear",
    "org.gnome.Settings-symbolic": "gear",
    "system-search-symbolic": "search",
    "edit-find-symbolic": "search",
    "notifications-symbolic": "bell-fill",
    "notifications-disabled-symbolic": "moon-fill",
    "notification-disabled-symbolic": "moon-fill",
    "notifications-disabled-alert-symbolic": "moon-fill",
    "notification-disabled-alert-symbolic": "moon-fill",
    "dnd-symbolic": "moon-fill",
    "screenshooter-symbolic": "camera-fill",
    "applets-screenshooter-symbolic": "camera-fill",
    "gnome-screenshot-symbolic": "camera-fill",
    "camera-photo-symbolic": "camera-fill",
    "rotation-allowed-symbolic": "lock-rotation-open",
    "rotation-locked-symbolic": "lock-rotation",
    "input-keyboard-symbolic": "keyboard",
    # Power profiles
    "power-profile-performance-symbolic": "gauge-badge-plus",
    "power-profile-balanced-symbolic": "gauge",
    "power-profile-power-saver-symbolic": "gauge-badge-minus",
    # Battery levels (0-100 & charging variants)
    "battery-full-symbolic": "battery-100",
    "battery-full-charged-symbolic": "battery-100",
    "battery-good-symbolic": "battery-100",
    "battery-low-symbolic": "battery-25",
    "battery-caution-symbolic": "battery-0",
    "battery-empty-symbolic": "battery-0",
    "battery-full-charging-symbolic": "bolt-fill",
    "battery-good-charging-symbolic": "bolt-fill",
    "battery-low-charging-symbolic": "bolt-fill",
    "battery-caution-charging-symbolic": "bolt-fill",
    "battery-empty-charging-symbolic": "bolt-fill",
    "battery-level-100-symbolic": "battery-100",
    "battery-level-100-charged-symbolic": "battery-100",
    "battery-level-90-symbolic": "battery-100",
    "battery-level-80-symbolic": "battery-100",
    "battery-level-70-symbolic": "battery-100",
    "battery-level-60-symbolic": "battery-25",
    "battery-level-50-symbolic": "battery-25",
    "battery-level-40-symbolic": "battery-25",
    "battery-level-30-symbolic": "battery-25",
    "battery-level-20-symbolic": "battery-25",
    "battery-level-10-symbolic": "battery-0",
    "battery-level-0-symbolic": "battery-0",
    "battery-level-100-charging-symbolic": "bolt-fill",
    "battery-level-90-charging-symbolic": "bolt-fill",
    "battery-level-80-charging-symbolic": "bolt-fill",
    "battery-level-70-charging-symbolic": "bolt-fill",
    "battery-level-60-charging-symbolic": "bolt-fill",
    "battery-level-50-charging-symbolic": "bolt-fill",
    "battery-level-40-charging-symbolic": "bolt-fill",
    "battery-level-30-charging-symbolic": "bolt-fill",
    "battery-level-20-charging-symbolic": "bolt-fill",
    "battery-level-10-charging-symbolic": "bolt-fill",
    "battery-level-0-charging-symbolic": "bolt-fill",
    "battery-action-symbolic": "bolt-fill",
}


def _fetch_bytes(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Ubac-AssetBuilder/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _normalize_symbolic_svg(raw_svg: str) -> str:
    """Ensure GTK4 / GNOME Shell treats the icon cleanly as a recolorable symbolic vector."""
    svg = raw_svg.strip()
    svg = re.sub(r'\bfill="currentColor"', 'fill="#2e3436"', svg)
    svg = re.sub(r'\bstroke="currentColor"', 'stroke="#2e3436"', svg)
    svg = re.sub(r'\bwidth="[^"]+"', 'width="16"', svg, count=1)
    svg = re.sub(r'\bheight="[^"]+"', 'height="16"', svg, count=1)
    return svg + ("\n" if not svg.endswith("\n") else "")


def fetch_sf_symbols(force: bool = False) -> int:
    SF_DEST_DIR.mkdir(parents=True, exist_ok=True)
    needed = [
        sym for sym in SF_SYMBOLS
        if force or not (SF_DEST_DIR / f"ubac-sf-{sym}-symbolic.svg").is_file()
    ]
    if not needed:
        return 0
    batch_url = f"{ICONIFY_BASE}.json?icons={','.join(needed)}"
    payload = json.loads(_fetch_bytes(batch_url, timeout=25).decode("utf-8", errors="strict"))
    default_w = int(payload.get("width") or 56)
    default_h = int(payload.get("height") or 56)
    icons_map = payload.get("icons") or {}
    fetched = 0
    for sym in needed:
        entry = icons_map.get(sym)
        if not isinstance(entry, dict) or not entry.get("body"):
            raise RuntimeError(f"Missing SF symbol '{sym}' from Iconify batch API")
        w = int(entry.get("width") or default_w)
        h = int(entry.get("height") or default_h)
        raw_svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}">{entry["body"]}</svg>'
        )
        out = SF_DEST_DIR / f"ubac-sf-{sym}-symbolic.svg"
        out.write_text(_normalize_symbolic_svg(raw_svg), encoding="utf-8")
        fetched += 1
    return fetched


def sync_gnome_status_icons() -> int:
    """Install Control Center & Status Bar SF symbolic SVGs across Shell theme and Dark/Light icon packs."""
    written = 0
    SHELL_STATUS_DEST.mkdir(parents=True, exist_ok=True)
    dark_pack = DARK_STATUS_DEST.parent.parent
    light_pack = LIGHT_STATUS_DEST.parent.parent
    base_pack = dark_pack.parent / "Ubac-Icons-Base"
    dest_dirs = [SHELL_STATUS_DEST, DARK_STATUS_DEST, LIGHT_STATUS_DEST]
    for d in dest_dirs:
        d.mkdir(parents=True, exist_ok=True)

    # Remove stale fixed-size shadows in Dark/Base so SF symbolic SVGs win at every size
    all_overridden = set(GNOME_STATUS_SF_MAP.keys()) | {
        "bluetooth-active-symbolic",
        "bluetooth-paired-symbolic",
        "bluetooth-acquiring-symbolic",
        "bluetooth-disconnected-symbolic",
        "bluetooth-disabled-symbolic",
        "bluetooth-hardware-disabled-symbolic",
        "view-more-symbolic",
        "open-menu-symbolic",
        "notifications-disabled",
        "notification-disabled",
    }
    for pack in (dark_pack, light_pack, base_pack):
        for cat in ("status", "actions"):
            for sz in ("16", "22", "24", "32", "symbolic"):
                sdir = pack / cat / sz
                if not sdir.is_dir():
                    continue
                if sz == "symbolic" and pack in (dark_pack, light_pack) and cat == "status":
                    continue
                for gname in all_overridden:
                    cand = sdir / f"{gname}.svg"
                    if cand.is_file() or cand.is_symlink():
                        cand.unlink(missing_ok=True)
                    cand_sym = sdir / f"{gname}-symbolic.svg"
                    if cand_sym.is_file() or cand_sym.is_symlink():
                        cand_sym.unlink(missing_ok=True)

    # 1. SF-mapped status & quick settings icons
    for gnome_name, sf_sym in GNOME_STATUS_SF_MAP.items():
        src = SF_DEST_DIR / f"ubac-sf-{sf_sym}-symbolic.svg"
        if not src.is_file():
            continue
        svg_txt = src.read_text(encoding="utf-8")
        for d in dest_dirs:
            target = d / f"{gnome_name}.svg"
            target.write_text(svg_txt, encoding="utf-8")
            written += 1

    # 2. Special Apple Bluetooth, Tiered Wi-Fi Strength, & Control Center glyphs
    custom_glyphs = {
        "network-wireless-signal-none-symbolic.svg": _wifi_svg(0),
        "network-wireless-signal-weak-symbolic.svg": _wifi_svg(1),
        "network-wireless-signal-ok-symbolic.svg": _wifi_svg(2),
        "network-wireless-signal-good-symbolic.svg": _wifi_svg(3),
        "network-wireless-signal-excellent-symbolic.svg": _wifi_svg(3),
        "network-wireless-symbolic.svg": _wifi_svg(3),
        "network-wireless-acquiring-symbolic.svg": _wifi_svg(1),
        "network-wireless-disabled-symbolic.svg": _WIFI_DISABLED_SVG,
        "network-wireless-offline-symbolic.svg": _WIFI_DISABLED_SVG,
        "network-wireless-no-route-symbolic.svg": _WIFI_NO_ROUTE_SVG,
        "bluetooth-active-symbolic.svg": _APPLE_BLUETOOTH_SVG,
        "bluetooth-paired-symbolic.svg": _APPLE_BLUETOOTH_SVG,
        "bluetooth-acquiring-symbolic.svg": _APPLE_BLUETOOTH_SVG,
        "bluetooth-disconnected-symbolic.svg": _APPLE_BLUETOOTH_OFF_SVG,
        "bluetooth-disabled-symbolic.svg": _APPLE_BLUETOOTH_OFF_SVG,
        "bluetooth-hardware-disabled-symbolic.svg": _APPLE_BLUETOOTH_OFF_SVG,
        "view-more-symbolic.svg": _APPLE_CONTROL_CENTER_SVG,
        "open-menu-symbolic.svg": _APPLE_CONTROL_CENTER_SVG,
    }
    for fname, content in custom_glyphs.items():
        for d in dest_dirs:
            (d / fname).write_text(content, encoding="utf-8")
            written += 1

    # Also copy Control Center action/app symbols into Ubac shell theme & Light/Dark packs
    shell_actions = SHELL_STATUS_DEST.parent / "actions"
    shell_apps = SHELL_STATUS_DEST.parent / "apps"
    shell_actions.mkdir(parents=True, exist_ok=True)
    shell_apps.mkdir(parents=True, exist_ok=True)

    for action_name, sf_sym in (
        ("dark-mode-symbolic.svg", "circle-lefthalf-fill"),
        ("screenshooter-symbolic.svg", "camera-fill"),
        ("system-lock-screen-symbolic.svg", "lock-fill"),
        ("system-shutdown-symbolic.svg", "power"),
        ("view-more-symbolic.svg", None),
        ("open-menu-symbolic.svg", None),
    ):
        if sf_sym is not None:
            src = SF_DEST_DIR / f"ubac-sf-{sf_sym}-symbolic.svg"
            content = src.read_text(encoding="utf-8") if src.is_file() else ""
        else:
            content = _APPLE_CONTROL_CENTER_SVG
        if content:
            (shell_actions / action_name).write_text(content, encoding="utf-8")
            written += 1

    gear_src = SF_DEST_DIR / "ubac-sf-gear-symbolic.svg"
    if gear_src.is_file():
        gear_txt = gear_src.read_text(encoding="utf-8")
        for app_sym in ("org.gnome.Settings-symbolic.svg", "preferences-system-symbolic.svg"):
            (shell_apps / app_sym).write_text(gear_txt, encoding="utf-8")
            written += 1

    import shutil as _shutil
    import subprocess as _sp
    gtk_cache_bin = _shutil.which("gtk-update-icon-cache")
    if gtk_cache_bin:
        for pack_dir in (DARK_STATUS_DEST.parent.parent, LIGHT_STATUS_DEST.parent.parent):
            if (pack_dir / "index.theme").is_file():
                _sp.run([gtk_cache_bin, "-q", "-f", "-t", str(pack_dir)], check=False)
    return written


def _query_macosicons(query: str) -> dict:
    import sys

    sys.path.insert(0, str(ROOT_DIR / "ubac-gui"))
    from modules.macos_icon_matcher import resolve_skills_free_api_key

    key = (os.environ.get("MACOSICONS_API_KEY") or resolve_skills_free_api_key()).strip()
    if not key:
        raise RuntimeError("Set MACOSICONS_API_KEY or configure macosicons Skills API key to fetch icons.")
    payload = json.dumps({"query": query}).encode("utf-8")
    req = urllib.request.Request(
        MACOSICONS_SEARCH,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": key,
            "User-Agent": "Ubac-AssetBuilder/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_macos_app_icons(force: bool = False) -> int:
    MACOS_DEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MACOS_DEST_DIR / "MANIFEST.json"
    manifest: dict[str, dict] = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    fetched = 0
    for slug, query, prefer_tokens in MACOS_APP_QUERIES:
        out = MACOS_DEST_DIR / f"{slug}.png"
        if out.is_file() and out.stat().st_size > 1024 and not force and slug in manifest:
            continue
        data = _query_macosicons(query)
        hits = data.get("hits", [])
        if not hits:
            continue
        ranked = sorted(
            hits,
            key=lambda h: (
                any(tok in str(h.get("appName", "")).lower() for tok in prefer_tokens),
                not bool(h.get("isDarkMode", False)),
                bool(h.get("lowResPngUrl")),
                int(h.get("downloads", 0) or 0),
            ),
            reverse=True,
        )
        chosen = ranked[0]
        img_url = str(chosen.get("lowResPngUrl") or chosen.get("iOSUrl") or "")
        if not img_url:
            continue
        raw = _fetch_bytes(img_url)
        out.write_bytes(raw)
        manifest[slug] = {
            "slug": slug,
            "query": query,
            "appName": chosen.get("appName", query),
            "objectID": chosen.get("objectID", ""),
            "url": img_url,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        fetched += 1

    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return fetched


def verify_offline() -> bool:
    for sym in SF_SYMBOLS:
        if not (SF_DEST_DIR / f"ubac-sf-{sym}-symbolic.svg").is_file():
            return False
    for slug, _q, _t in MACOS_APP_QUERIES:
        if not (MACOS_DEST_DIR / f"{slug}.png").is_file():
            return False
    if not (SHELL_STATUS_DEST / "network-wireless-signal-excellent-symbolic.svg").is_file():
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    force = "--force" in (argv or sys.argv[1:])
    if not force and verify_offline():
        status_cnt = sync_gnome_status_icons()
        print(f"Verified offline Apple SF Symbols ({len(SF_SYMBOLS)}) & macOS icons ({len(MACOS_APP_QUERIES)}); synced {status_cnt} status SVGs")
        return 0
    sf_cnt = fetch_sf_symbols(force=force)
    status_cnt = sync_gnome_status_icons()
    mc_cnt = fetch_macos_app_icons(force=force)
    print(f"Fetched {sf_cnt} SF Symbols, synced {status_cnt} Control Center status SVGs, and {mc_cnt} macOS API icons")
    return 0 if verify_offline() else 1


if __name__ == "__main__":
    raise SystemExit(main())
