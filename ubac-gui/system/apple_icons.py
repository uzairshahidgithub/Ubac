"""Apple iOS/macOS SF Symbols & macOSicons API integration for Ubac.

Uses two authoritative icon ecosystems:
1. Iconify Framework7 (`f7`) MIT Apple SF Symbols vector SVGs staged offline at
   `assets/icons/hicolor/scalable/actions/ubac-sf-<symbol>-symbolic.svg` and
   fetchable on demand via `https://api.iconify.design/f7/<symbol>.svg`.
2. macOSicons API (`https://api.macosicons.com/api/v1/search`) staged offline at
   `assets/icons/macos-api/<slug>.png` and fetchable asynchronously into XDG cache.
3. Bundled Ubac macOS SVG hardware/app theme icons (`Ubac-Icons-Dark/devices`).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import threading
from typing import Callable
import urllib.request

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from prefs import asset_path, get_ubac_cache_dir, resolve_assets_root  # noqa: E402

ICONIFY_F7_API = "https://api.iconify.design/f7"
MACOSICONS_API = "https://api.macosicons.com/api/v1/search"

# Semantic UI role -> official Framework7 / SF Symbol slug
SF_SYMBOL_MAP: dict[str, str] = {
    "appearance": "circle-lefthalf-fill",
    "fonts": "textformat-size",
    "extensions": "square-grid-2x2-fill",
    "performance": "speedometer",
    "restore": "arrow-counterclockwise",
    "about": "gear",
    "settings": "gear",
    "sidebar": "sidebar-left",
    "chevron-up": "chevron-up",
    "chevron-down": "chevron-down",
    "chevron-right": "chevron-right",
    "chevron-left": "chevron-left",
    "check": "checkmark",
    "add": "plus",
    "folder": "folder-fill",
    "wallpaper": "photo-on-rectangle",
    "refresh": "arrow-clockwise",
    "undo": "arrow-uturn-left",
    "trash": "trash",
    "copy": "doc-on-doc",
    "display": "desktopcomputer",
    "window": "macwindow",
    "search": "search",
    "more": "ellipsis",
    "sparkles": "sparkles",
    "pin": "pin-fill",
    "sliders": "slider-horizontal-3",
}


def _source_icons_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent / "assets" / "icons"


def register_apple_icon_search_paths(display: Gdk.Display | None) -> None:
    """Register bundled, in-tree, and cached Apple SF Symbol directories with GTK4."""
    if display is None:
        return
    icon_theme = Gtk.IconTheme.get_for_display(display)
    existing = list(icon_theme.get_search_path() or [])
    assets_icons = resolve_assets_root() / "icons"
    src_icons = _source_icons_root()
    cache_icons = get_ubac_cache_dir() / "apple-icons"

    roots = [src_icons, assets_icons, cache_icons] if str(src_icons) != str(assets_icons) else [assets_icons, cache_icons]
    candidates: list[Path] = []
    for root in roots:
        candidates.append(root / "hicolor" / "scalable" / "actions")
        candidates.append(root)
    candidates.append(Path.home() / ".local" / "share" / "icons")

    for path in candidates:
        if path.is_dir() and str(path) not in existing:
            icon_theme.add_search_path(str(path))
            existing.append(str(path))


def _symbolic_name_for(symbol_or_role: str) -> tuple[str, str]:
    slug = SF_SYMBOL_MAP.get(symbol_or_role, symbol_or_role)
    if slug.startswith("ubac-sf-"):
        icon_name = slug if slug.endswith("-symbolic") else f"{slug}-symbolic"
        raw_slug = icon_name.removeprefix("ubac-sf-").removesuffix("-symbolic")
    else:
        raw_slug = slug.removesuffix("-symbolic")
        icon_name = f"ubac-sf-{raw_slug}-symbolic"
    return raw_slug, icon_name


def _ensure_cached_sf_svg_async(raw_slug: str, on_ready: Callable[[], None] | None = None) -> None:
    dest_dir = get_ubac_cache_dir() / "apple-icons" / "hicolor" / "scalable" / "actions"
    out_file = dest_dir / f"ubac-sf-{raw_slug}-symbolic.svg"
    if out_file.is_file():
        return

    def _worker() -> None:
        try:
            url = f"{ICONIFY_F7_API}/{raw_slug}.svg"
            req = urllib.request.Request(url, headers={"User-Agent": "Ubac/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                svg = resp.read().decode("utf-8", errors="ignore")
            if "<svg" not in svg:
                return
            svg = re.sub(r'\bfill="currentColor"', 'fill="#2e3436"', svg)
            svg = re.sub(r'\bstroke="currentColor"', 'stroke="#2e3436"', svg)
            svg = re.sub(r'\bwidth="[^"]+"', 'width="16"', svg, count=1)
            svg = re.sub(r'\bheight="[^"]+"', 'height="16"', svg, count=1)
            dest_dir.mkdir(parents=True, exist_ok=True)
            out_file.write_text(svg, encoding="utf-8")
            if on_ready is not None:
                GLib.idle_add(lambda: (on_ready(), GLib.SOURCE_REMOVE)[1])
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def sf_icon_name(symbol_or_role: str) -> str:
    """Resolve canonical GTK symbolic icon name backed by Apple SF Symbols."""
    raw_slug, icon_name = _symbolic_name_for(symbol_or_role)
    rel_svg = f"hicolor/scalable/actions/{icon_name}.svg"
    bundled = asset_path(f"icons/{rel_svg}")
    src_local = _source_icons_root() / rel_svg
    cached = get_ubac_cache_dir() / "apple-icons" / rel_svg
    if bundled.is_file() or src_local.is_file() or cached.is_file():
        return icon_name
    _ensure_cached_sf_svg_async(raw_slug)
    return icon_name


def make_sf_image(symbol_or_role: str, size: int = 16) -> Gtk.Image:
    """Construct a GTK4 crisp vector Gtk.Image using Apple SF Symbols."""
    icon_name = sf_icon_name(symbol_or_role)
    img = Gtk.Image.new_from_icon_name(icon_name)
    img.set_pixel_size(size)
    return img


def resolve_macos_icon_path(slug: str) -> Path | None:
    """Resolve bundled, source-tree, or API-cached transparent macOS icon PNG path."""
    for cand in (
        _source_icons_root() / "macos-api" / f"{slug}.png",
        asset_path(f"icons/macos-api/{slug}.png"),
        get_ubac_cache_dir() / "apple-icons" / f"{slug}.png",
    ):
        if cand.is_file():
            return cand
    return None


SIDEBAR_MACOS_ICONS: dict[str, str] = {
    "appearance": "sidebar-appearance",
    "fonts": "font-book",
    "extensions": "sidebar-extensions",
    "performance": "sidebar-performance",
    "restore": "time-machine",
    "about": "sidebar-about",
}


def resolve_sidebar_macos_icon(slug: str) -> Path | None:
    """Resolve official macOS application/preference PNG icon for sidebar navigation."""
    icon_slug = SIDEBAR_MACOS_ICONS.get(slug)
    if not icon_slug:
        return None
    return resolve_macos_icon_path(icon_slug)


def resolve_emoji_preview_path(pack_id: str) -> Path | None:
    """Resolve offline-bundled authentic specimen preview strip for an emoji pack."""
    src_root = _source_icons_root().parent
    for cand in (
        src_root / "emoji-previews" / f"{pack_id}.png",
        asset_path(f"emoji-previews/{pack_id}.png"),
    ):
        if cand.is_file():
            return cand
    return None


def resolve_ubac_device_svg(name: str) -> Path | None:
    """Resolve authentic macOS hardware SVG from bundled Ubac icon pack."""
    for rel in (
        f"icons/Ubac-Icons-Dark/devices/scalable/{name}.svg",
        f"icons/Ubac-Icons-Light/devices/scalable/{name}.svg",
    ):
        cand = asset_path(rel)
        if cand.is_file():
            return cand
    return None


def fetch_macos_icon_via_api_async(
    query: str,
    slug: str,
    on_loaded: Callable[[Path | None], None],
) -> None:
    """Fetch a clean shaped PNG icon from api.macosicons.com into XDG cache."""
    existing = resolve_macos_icon_path(slug)
    if existing is not None:
        GLib.idle_add(lambda: (on_loaded(existing), GLib.SOURCE_REMOVE)[1])
        return

    def _worker() -> None:
        dest: Path | None = None
        try:
            from modules.macos_icon_matcher import resolve_skills_free_api_key

            key = (os.environ.get("MACOSICONS_API_KEY") or resolve_skills_free_api_key()).strip()
            if not key:
                GLib.idle_add(lambda: (on_loaded(None), GLib.SOURCE_REMOVE)[1])
                return
            payload = json.dumps({"query": query}).encode("utf-8")
            req = urllib.request.Request(
                MACOSICONS_API,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": key,
                    "User-Agent": "Ubac/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                hits = json.loads(resp.read().decode("utf-8")).get("hits", [])
            if hits:
                ranked = sorted(
                    hits,
                    key=lambda h: (bool(h.get("lowResPngUrl")), int(h.get("downloads", 0) or 0)),
                    reverse=True,
                )
                url = str(ranked[0].get("lowResPngUrl") or ranked[0].get("iOSUrl") or "")
                if url:
                    raw = urllib.request.urlopen(
                        urllib.request.Request(url, headers={"User-Agent": "Ubac/1.0"}),
                        timeout=12,
                    ).read()
                    target = get_ubac_cache_dir() / "apple-icons" / f"{slug}.png"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(raw)
                    dest = target
        except Exception:
            dest = None
        GLib.idle_add(lambda p=dest: (on_loaded(p), GLib.SOURCE_REMOVE)[1])

    threading.Thread(target=_worker, daemon=True).start()
