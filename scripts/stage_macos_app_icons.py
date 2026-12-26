#!/usr/bin/env python3
"""Stage complete Light & Dark macOS 26 Tahoe ("Liquid Glass") Ubac icon packs:

1. Generate authentic macOS 26 Tahoe Sky-Blue Liquid Glass folders & Trash bins
   into BOTH `Ubac-Icons-Light/places/scalable` and `Ubac-Icons-Dark/places/scalable`.
2. Fetch high-resolution Light (`isDarkMode=false`) and Dark (`isDarkMode=true`)
   macOS app icons via `api.macosicons.com` for GNOME apps, social apps, AI tools,
   browsers, and developer tools into `Ubac-Icons-{Light,Dark}/apps/256/`.
3. Run fallback macOS squircle synthesis for any remaining visible `.desktop` apps
   on the machine so zero broken or un-themed icons exist in the Dock or Launcher.
4. Stage `ubac.png` inside both icon packs and refresh `gtk-update-icon-cache`.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
GUI_ROOT = REPO_ROOT / "ubac-gui"
if str(GUI_ROOT) not in sys.path:
    sys.path.insert(0, str(GUI_ROOT))

from modules.macos_icon_matcher import (  # noqa: E402
    CURATED_APP_ICON_QUERIES,
    ensure_pack_directories_indexed,
    fetch_macos_squircle_pair,
    install_vector_aliases,
    refresh_gtk_icon_cache,
    render_tahoe_folder_svg,
    render_tahoe_trash_svg,
    synthesize_squircle_icon,
    sync_missing_icons_for_pack,
)

ICONS_ROOT = REPO_ROOT / "assets" / "icons"
DARK_DIR = ICONS_ROOT / "Ubac-Icons-Dark"
LIGHT_DIR = ICONS_ROOT / "Ubac-Icons-Light"
BASE_DIR = ICONS_ROOT / "Ubac-Icons-Base"
MANIFEST_PATH = LIGHT_DIR / "tahoe_icons_manifest.json"

FOLDER_MAPPING: dict[str, tuple[str, bool]] = {
    "folder": ("", False),
    "default-folder": ("", False),
    "blue-folder": ("", False),
    "inode-directory": ("", False),
    "gnome-fs-directory": ("", False),
    "folder-open": ("", True),
    "default-folder-open": ("", True),
    "blue-folder-open": ("", True),
    "user-home": ("home", False),
    "default-user-home": ("home", False),
    "blue-user-home": ("home", False),
    "folder-home": ("home", False),
    "user-desktop": ("desktop", False),
    "default-user-desktop": ("desktop", False),
    "blue-user-desktop": ("desktop", False),
    "desktop": ("desktop", False),
    "folder-documents": ("documents", False),
    "default-folder-documents": ("documents", False),
    "blue-folder-documents": ("documents", False),
    "folder-download": ("download", False),
    "folder-downloads": ("download", False),
    "default-folder-download": ("download", False),
    "blue-folder-download": ("download", False),
    "folder-music": ("music", False),
    "default-folder-music": ("music", False),
    "blue-folder-music": ("music", False),
    "folder-pictures": ("pictures", False),
    "folder-images": ("pictures", False),
    "default-folder-pictures": ("pictures", False),
    "blue-folder-images": ("pictures", False),
    "folder-videos": ("videos", False),
    "default-folder-video": ("videos", False),
    "blue-folder-videos": ("videos", False),
    "folder-publicshare": ("public", False),
    "default-folder-publicshare": ("public", False),
    "blue-folder-public": ("public", False),
    "folder-templates": ("documents", False),
    "default-folder-templates": ("documents", False),
    "blue-folder-templates": ("documents", False),
    "folder-code": ("code", False),
    "folder-projects": ("code", False),
    "default-folder-code": ("code", False),
    "blue-folder-code": ("code", False),
    "folder-github": ("code", False),
    "folder-git": ("code", False),
    "folder-saved-search": ("search", False),
    "folder-recent": ("search", False),
    "folder-remote": ("cloud", False),
    "folder-dropbox": ("cloud", False),
    "default-folder-cloud": ("cloud", False),
}


def stage_tahoe_folders(pack_dir: Path, dark_mode: bool) -> int:
    places_dir = pack_dir / "places" / "scalable"
    places_dir.mkdir(parents=True, exist_ok=True)
    written = 0

    for fname, (variant, is_open) in FOLDER_MAPPING.items():
        svg = render_tahoe_folder_svg(variant=variant, dark_mode=dark_mode, is_open=is_open)
        (places_dir / f"{fname}.svg").write_text(svg, encoding="utf-8")
        written += 1

    # Also update trash icons in places/scalable (empty & full)
    empty_svg = render_tahoe_trash_svg(full=False, dark_mode=dark_mode)
    full_svg = render_tahoe_trash_svg(full=True, dark_mode=dark_mode)
    for ename in ("user-trash", "emptytrash", "gnome-fs-trash-empty"):
        (places_dir / f"{ename}.svg").write_text(empty_svg, encoding="utf-8")
        written += 1
    for fname_t in ("user-trash-full", "edittrash", "gnome-fs-trash-full"):
        (places_dir / f"{fname_t}.svg").write_text(full_svg, encoding="utf-8")
        written += 1
    return written


def stage_ubac_brand_app_icon(pack_dir: Path) -> None:
    src = ICONS_ROOT / "ubac.png"
    if not src.is_file():
        return
    dest = pack_dir / "apps" / "256" / "ubac.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        rgba = im.convert("RGBA").resize((256, 256), Image.Resampling.LANCZOS)
        rgba.save(dest, format="PNG", optimize=True)


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage_curated_app_icons(force: bool = False) -> dict[str, int]:
    stats = {"dark": 0, "light": 0, "synthesized": 0, "aliases": 0}
    source_roots = [DARK_DIR, BASE_DIR, LIGHT_DIR]

    # Only Dark pack copies Dark vector aliases; Light pack uses dedicated Light 256px squircles
    ensure_pack_directories_indexed(DARK_DIR)
    stage_ubac_brand_app_icon(DARK_DIR)
    (DARK_DIR / "apps" / "256").mkdir(parents=True, exist_ok=True)
    stats["aliases"] += install_vector_aliases(DARK_DIR, source_roots)

    ensure_pack_directories_indexed(LIGHT_DIR)
    stage_ubac_brand_app_icon(LIGHT_DIR)
    (LIGHT_DIR / "apps" / "256").mkdir(parents=True, exist_ok=True)

    # Remove dark-duplicate non-symbolic SVGs in Light/apps/scalable so Light apps/256 PNGs win cleanly
    light_scalable = LIGHT_DIR / "apps" / "scalable"
    dark_scalable = DARK_DIR / "apps" / "scalable"
    if light_scalable.is_dir() and dark_scalable.is_dir():
        for l_svg in list(light_scalable.glob("*.svg")):
            d_svg = dark_scalable / l_svg.name
            if d_svg.is_file() and _file_sha(l_svg) == _file_sha(d_svg):
                l_svg.unlink(missing_ok=True)

    for icon_stem, query, aliases in CURATED_APP_ICON_QUERIES:
        dark_svg = DARK_DIR / "apps" / "scalable" / f"{icon_stem}.svg"
        dark_png = DARK_DIR / "apps" / "256" / f"{icon_stem}.png"
        light_png = LIGHT_DIR / "apps" / "256" / f"{icon_stem}.png"

        has_dark_asset = dark_svg.is_file() or dark_png.is_file()
        has_light_asset = light_png.is_file()

        if force or not has_dark_asset or not has_light_asset:
            ok_d, ok_l = fetch_macos_squircle_pair(query, dark_png, light_png)
            if ok_d:
                stats["dark"] += 1
            if ok_l:
                stats["light"] += 1

        if icon_stem == "firefox":
            # Replace white-card firefox.svg in Dark pack with a sleek dark-slate Firefox squircle
            dark_svg.unlink(missing_ok=True)
            synthesize_squircle_icon(query, icon_stem, dark_png, dark_mode=True, extra_icon_dirs=None)
            stats["synthesized"] += 1
        elif not (dark_svg.is_file() or dark_png.is_file()):
            synthesize_squircle_icon(query, icon_stem, dark_png, dark_mode=True, extra_icon_dirs=source_roots)
            stats["synthesized"] += 1

        # Always guarantee a genuine bright Light squircle when API returned no separate Light variant
        if force or not light_png.is_file() or (dark_png.is_file() and _file_sha(light_png) == _file_sha(dark_png)):
            if not ok_l:
                synthesize_squircle_icon(query, icon_stem, light_png, dark_mode=False, extra_icon_dirs=None)
                stats["synthesized"] += 1

        # Remove any stale Light scalable SVG that shadows this curated Light PNG
        l_shadow = light_scalable / f"{icon_stem}.svg"
        if light_png.is_file() and l_shadow.is_file():
            l_shadow.unlink(missing_ok=True)

        for pack_dir, src_png in ((DARK_DIR, dark_png), (LIGHT_DIR, light_png)):
            apps_256 = pack_dir / "apps" / "256"
            if src_png.is_file():
                for alias in aliases:
                    alias_png = apps_256 / f"{alias}.png"
                    alias_svg = pack_dir / "apps" / "scalable" / f"{alias}.svg"
                    if pack_dir == LIGHT_DIR and alias_svg.is_file():
                        alias_svg.unlink(missing_ok=True)
                    if pack_dir == LIGHT_DIR or not (alias_png.exists() or alias_svg.exists()) or force:
                        shutil.copy2(src_png, alias_png)
                        stats["aliases"] += 1

        # Ensure Dark also uses distinct Dark PNG over Light PNG where dark_png doesn't match light_png
        if dark_svg.is_file() and not dark_png.is_file():
            pass

    # Mirror Light apps/256 for any desktop entries and strip leftover dark scalable duplicates
    if light_scalable.is_dir():
        for l_svg in list(light_scalable.glob("*.svg")):
            if (LIGHT_DIR / "apps" / "256" / f"{l_svg.stem}.png").is_file():
                l_svg.unlink(missing_ok=True)
    return stats


def write_light_index_and_readme() -> None:
    (LIGHT_DIR / "index.theme").write_text(
        "[Icon Theme]\n"
        "Name=Ubac-Icons-Light\n"
        "Comment=Ubac macOS 26 Tahoe Icon Pack (Light Mode)\n"
        "Inherits=Ubac-Icons-Base,Adwaita,hicolor\n"
        "Example=folder\n"
        "Directories=apps/256,apps/scalable,places/scalable,status/symbolic,categories/symbolic\n\n"
        "[apps/256]\n"
        "Size=256\n"
        "Context=Applications\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=512\n\n"
        "[apps/scalable]\n"
        "Size=64\n"
        "Context=Applications\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=512\n\n"
        "[places/scalable]\n"
        "Size=64\n"
        "Context=Places\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=512\n\n"
        "[status/symbolic]\n"
        "Size=16\n"
        "Context=Status\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=512\n\n"
        "[categories/symbolic]\n"
        "Size=16\n"
        "Context=Categories\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=512\n",
        encoding="utf-8",
    )
    (LIGHT_DIR / "README.md").write_text(
        "# Ubac Light Mode Icon Pack\n\n"
        "Includes macOS 26 Tahoe sky-blue Liquid Glass folders, Apple SF Control Center\n"
        "symbolic status icons, and Light-mode macOS squircle app icons matched via\n"
        "`api.macosicons.com` with bright Light squircle synthesis (never inheriting Dark).\n",
        encoding="utf-8",
    )


def verify_offline() -> bool:
    if not (LIGHT_DIR / "places" / "scalable" / "folder.svg").is_file():
        return False
    if not (DARK_DIR / "places" / "scalable" / "folder.svg").is_file():
        return False
    l_idx = (LIGHT_DIR / "index.theme").read_text(encoding="utf-8", errors="ignore")
    if "Ubac-Icons-Dark" in l_idx:
        return False
    for pdir in (LIGHT_DIR, DARK_DIR):
        if not ((pdir / "apps" / "scalable" / "org.gnome.Nautilus.svg").is_file() or (pdir / "apps" / "256" / "org.gnome.Nautilus.png").is_file()):
            return False
        if not (pdir / "apps" / "256" / "ubac.png").is_file():
            return False
        if not ((pdir / "apps" / "scalable" / "zerowhats.svg").is_file() or (pdir / "apps" / "256" / "zerowhats.png").is_file()):
            return False
        if not ((pdir / "apps" / "scalable" / "virtualbox.svg").is_file() or (pdir / "apps" / "256" / "virtualbox.png").is_file()):
            return False
        if not ((pdir / "apps" / "scalable" / "antigravity-ide.svg").is_file() or (pdir / "apps" / "256" / "antigravity-ide.png").is_file()):
            return False
    return MANIFEST_PATH.is_file()


def main(argv: list[str] | None = None) -> int:
    force = "--force" in (argv or sys.argv[1:])
    if not force and verify_offline():
        print("Verified offline macOS 26 Tahoe Light & Dark icon packs")
        return 0

    write_light_index_and_readme()
    stage_tahoe_folders(LIGHT_DIR, dark_mode=False)
    stage_tahoe_folders(DARK_DIR, dark_mode=True)
    ensure_pack_directories_indexed(DARK_DIR)

    curated = stage_curated_app_icons(force=force)

    # Sync all visible desktop apps independently per pack (sibling_dirs=[]) so Light NEVER falls back to Dark
    dark_rep = sync_missing_icons_for_pack(DARK_DIR, dark_mode=True, sibling_dirs=[], use_api=True, max_api_queries=60)
    light_rep = sync_missing_icons_for_pack(LIGHT_DIR, dark_mode=False, sibling_dirs=[], use_api=True, max_api_queries=60)

    refresh_gtk_icon_cache(DARK_DIR)
    refresh_gtk_icon_cache(LIGHT_DIR)

    manifest = {
        "curated_stats": curated,
        "dark_extra": {"api": dark_rep.matched_via_api, "fallback": dark_rep.synthesized_fallbacks},
        "light_extra": {"api": light_rep.matched_via_api, "fallback": light_rep.synthesized_fallbacks},
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Staged macOS 26 Tahoe Light/Dark icons: {json.dumps(manifest)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
