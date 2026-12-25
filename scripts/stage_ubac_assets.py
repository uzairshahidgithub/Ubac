#!/usr/bin/env python3
"""Stage genuine Ubac theme, Ubac Dark/Light icon packs, cursors, and the
10 Ubac-required GNOME Shell extensions from `Ubac-backup/` into `assets/`.

Ensures:
- Zero external/third-party theme or icon pack names leak into Ubac `index.theme`
  metadata (`MacOS-Like-Dark` / `MacTahoe` names are scrubbed and rewritten to
  `Ubac-Icons-Dark`, `Ubac-Icons-Base` [Hidden=true], and `Ubac-Icons-Light`).
- `assets/themes/Ubac` ships the authentic Ubac GTK3/GTK4/Shell theme.
- `assets/extensions/` ships the 10 Ubac-required extensions + compiled schemas.
- `assets/icons/Ubac-Icons-Light` is scaffolded cleanly so Light mode icon assets
  can be dropped in later without code changes.
"""

from __future__ import annotations

import configparser
import json
from pathlib import Path
import shutil
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKUP_ROOT = REPO_ROOT / "Ubac-backup"
ASSETS_ROOT = REPO_ROOT / "assets"

UBAC_EXTENSION_UUIDS: tuple[str, ...] = (
    "macos-control-center@keyunge.dev",
    "dock@niro.local",
    "kiwi@kemma",
    "clipboard-indicator@tudmotu.com",
    "system-monitor@gnome-shell-extensions.gcampax.github.com",
    "snaptile@muse83",
    "user-theme@gnome-shell-extensions.gcampax.github.com",
    "blur-my-shell@aunetx",
    "ubuntu-appindicators@ubuntu.com",
    "emoji-copy@felipeftn",
)

OBSOLETE_EXTENSIONS: tuple[str, ...] = (
    "ubuntu-dock@ubuntu.com",
    "gnome-clipboard@b00f.github.io",
    "notification-banner-re-reloaded@chrhuang",
    "grid-desktop@pelach.github.com",
    "just-perfection-desktop@just-perfection",
    "global-menu@unmade.space",
    "globalmenu@ShiroOSL.github.io",
    "ripple@nick-redwill",
    "kiwimenu@kemma",
    "liquidglass-widgets@local",
    "spotlight@nin",
    "search-light@icedman.github.com",
    "dash2dock-lite@icedman.github.com",
    "silver-dock@simonlinuxcraft.github.io",
    "rounded-windows@marcosgt.github.io",
    "Rounded_Corners@lennart-k",
    "copyous@boerdereinar.dev",
    "BinaryClock@zdyb.tk",
    "updateindicator@aegirxx.googlemail.com",
    "gnomeglass-lockscreen@gnomeglass",
    "burn-my-windows@schneegans.github.com",
    "compiz-windows-effect@hermes83.github.com",
    "compiz-alike-magic-lamp-effect@hermes83.github.com",
    "disable-unredirect@exeos",
    "appindicatorsupport@rgcjonas.gmail.com",
    "display-color-correct@antoniopicone.it",
    "active-app-indicator@morhenac",
    "ding@rastersoft.com",
    "tiling-assistant@ubuntu.com",
)


def _rewrite_index_theme(index_path: Path, section: str, updates: dict[str, str]) -> None:
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    cp.optionxform = str  # type: ignore[assignment]
    if index_path.is_file():
        cp.read(index_path, encoding="utf-8")
    if not cp.has_section(section):
        cp.add_section(section)
    for k, v in updates.items():
        cp.set(section, k, v)
    with index_path.open("w", encoding="utf-8") as fh:
        cp.write(fh, space_around_delimiters=False)


def _sync_tree_if_missing(src: Path, dst: Path) -> None:
    if dst.exists() and any(dst.iterdir()):
        return
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True)


def stage_ubac_theme() -> None:
    src = BACKUP_ROOT / "themes" / "Ubac"
    dst = ASSETS_ROOT / "themes" / "Ubac"
    if not src.is_dir():
        raise FileNotFoundError(f"Missing Ubac source theme: {src}")
    _sync_tree_if_missing(src, dst)

    idx = dst / "index.theme"
    _rewrite_index_theme(
        idx,
        "Desktop Entry",
        {
            "Type": "X-GNOME-Metatheme",
            "Name": "Ubac",
            "Comment": "Ubac High-Fidelity macOS Desktop Theme for Ubuntu GNOME",
            "Encoding": "UTF-8",
        },
    )
    _rewrite_index_theme(
        idx,
        "X-GNOME-Metatheme",
        {
            "GtkTheme": "Ubac",
            "MetacityTheme": "Ubac",
            "IconTheme": "Ubac-Icons-Dark",
            "CursorTheme": "Ubac-Cursors",
            "ButtonLayout": "close,minimize,maximize:",
        },
    )


def stage_ubac_icons() -> None:
    # 1. Base icon set (Hidden=true so only Ubac Dark & Light packs appear to users)
    base_src = BACKUP_ROOT / "icons" / "MacTahoe"
    base_dst = ASSETS_ROOT / "icons" / "Ubac-Icons-Base"
    if base_src.is_dir():
        _sync_tree_if_missing(base_src, base_dst)
        _rewrite_index_theme(
            base_dst / "index.theme",
            "Icon Theme",
            {
                "Name": "Ubac-Icons-Base",
                "Comment": "Ubac macOS Base Icon Assets",
                "Inherits": "Adwaita,hicolor",
                "Hidden": "true",
            },
        )

    # 2. Primary Ubac Dark Icon Pack (sourced from MacOS-Like-Dark, rebranded cleanly to Ubac)
    dark_src = BACKUP_ROOT / "icons" / "MacOS-Like-Dark"
    dark_dst = ASSETS_ROOT / "icons" / "Ubac-Icons-Dark"
    if dark_src.is_dir():
        _sync_tree_if_missing(dark_src, dark_dst)
        _rewrite_index_theme(
            dark_dst / "index.theme",
            "Icon Theme",
            {
                "Name": "Ubac-Icons-Dark",
                "Comment": "Ubac macOS Icon Pack (Dark Mode)",
                "Inherits": "Ubac-Icons-Base,Adwaita,hicolor",
            },
        )

    # 3. Ubac Light Icon Pack scaffold (ready for light-mode icon files to be added later)
    light_dst = ASSETS_ROOT / "icons" / "Ubac-Icons-Light"
    (light_dst / "places" / "scalable").mkdir(parents=True, exist_ok=True)
    (light_dst / "apps" / "scalable").mkdir(parents=True, exist_ok=True)
    # Write clean freedesktop index.theme for Ubac-Icons-Light
    (light_dst / "index.theme").write_text(
        "[Icon Theme]\n"
        "Name=Ubac-Icons-Light\n"
        "Comment=Ubac macOS Icon Pack (Light Mode)\n"
        "Inherits=Ubac-Icons-Dark,Ubac-Icons-Base,Adwaita,hicolor\n"
        "Example=folder\n"
        "Directories=places/scalable,apps/scalable\n\n"
        "[places/scalable]\n"
        "Size=64\n"
        "Context=Places\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=512\n\n"
        "[apps/scalable]\n"
        "Size=64\n"
        "Context=Applications\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=512\n",
        encoding="utf-8",
    )
    # Seed preview icons from Dark pack if not yet overridden by dedicated Light SVGs
    for rel in (
        "places/scalable/folder.svg",
        "places/scalable/user-home.svg",
        "mimes/scalable/application-x-executable.svg",
        "apps/scalable/preferences-system.svg",
    ):
        cand = dark_dst / rel
        if cand.is_file():
            target_sub = "places/scalable" if "places" in rel else "apps/scalable"
            dest_svg = light_dst / target_sub / cand.name
            if not dest_svg.exists():
                shutil.copy2(cand, dest_svg)

    (light_dst / "README.md").write_text(
        "# Ubac Light Mode Icon Pack\n\n"
        "Place Light-mode icon overrides inside `places/`, `apps/`, `mimes/`, etc.\n"
        "Until dedicated Light-mode overrides are added, this pack cleanly inherits `Ubac-Icons-Dark`.\n",
        encoding="utf-8",
    )

    # 4. Cursors
    cur_src = BACKUP_ROOT / "icons" / "MacTahoe-dark"
    cur_dst = ASSETS_ROOT / "cursors" / "Ubac-Cursors"
    if cur_src.is_dir():
        _sync_tree_if_missing(cur_src, cur_dst)
        _rewrite_index_theme(
            cur_dst / "index.theme",
            "Icon Theme",
            {
                "Name": "Ubac-Cursors",
                "Comment": "Ubac macOS Cursor Theme",
                "Inherits": "Adwaita",
            },
        )


def stage_ubac_extensions() -> None:
    ext_src_root = BACKUP_ROOT / "extensions"
    ext_dst_root = ASSETS_ROOT / "extensions"
    if not ext_src_root.is_dir():
        return
    ext_dst_root.mkdir(parents=True, exist_ok=True)
    for old_uuid in OBSOLETE_EXTENSIONS:
        old_dst = ext_dst_root / old_uuid
        if old_dst.exists():
            shutil.rmtree(old_dst, ignore_errors=True)
    for uuid in UBAC_EXTENSION_UUIDS:
        src = ext_src_root / uuid
        dst = ext_dst_root / uuid
        if src.is_dir():
            _sync_tree_if_missing(src, dst)


def stage_ubac_fonts() -> None:
    font_src_root = BACKUP_ROOT / "fonts"
    font_dst_root = ASSETS_ROOT / "fonts" / "ubac"
    if not font_src_root.is_dir():
        return
    font_dst_root.mkdir(parents=True, exist_ok=True)
    candidates = [
        font_src_root / "SF-Pro-Display-Regular.otf",
        font_src_root / "liquidglass-widgets" / "SF-Pro-Display-Light.otf",
        font_src_root / "liquidglass-widgets" / "sf_pro_display_thin.otf",
        font_src_root / "liquidglass-widgets" / "sf_pro_rounded.otf",
        font_src_root / "liquidglass-widgets" / "ios_newyork.otf",
    ]
    mono_dir = font_src_root / "JetBrainsMonoNerd"
    if mono_dir.is_dir():
        candidates.extend(sorted(mono_dir.glob("*.ttf")))
    for src in candidates:
        if src.is_file():
            dst = font_dst_root / src.name
            if not dst.exists():
                shutil.copy2(src, dst)

    # Pre-compile the canonical 25-entry unified Ubac Sans / Serif / Mono TTF stack
    # so first-run onboarding completes in milliseconds with full multi-script fonts.
    compiled_dst = ASSETS_ROOT / "fonts" / "ubac-compiled"
    if (compiled_dst / "UbacSans-Regular.ttf").is_file() and (compiled_dst / ".prebuilt_meta").is_file():
        return

    gui_root = REPO_ROOT / "ubac-gui"
    if str(gui_root) not in sys.path:
        sys.path.insert(0, str(gui_root))
    from modules.font_compiler import UnifiedFontCompiler  # noqa: E402
    from modules.font_manager import (  # noqa: E402
        UBAC_DEFAULT_LANGUAGE_FALLBACKS,
        UBAC_INTERFACE_CHAIN,
        UBAC_MONO_CHAIN,
        UBAC_SERIF_CHAIN,
    )

    local_paths: dict[str, Path] = {}
    if (font_dst_root / "SF-Pro-Display-Regular.otf").is_file():
        local_paths["sf pro display"] = font_dst_root / "SF-Pro-Display-Regular.otf"
    if (font_dst_root / "ios_newyork.otf").is_file():
        local_paths["new york extra large"] = font_dst_root / "ios_newyork.otf"
    if (font_dst_root / "JetBrainsMonoNerdFont-Regular.ttf").is_file():
        local_paths["jetbrainsmono nerd font"] = font_dst_root / "JetBrainsMonoNerdFont-Regular.ttf"

    layers = [(c, v) for c, v in UBAC_DEFAULT_LANGUAGE_FALLBACKS.items() if c not in ("en", "mr", "ne", "uk")]
    with tempfile.TemporaryDirectory() as cache_tmp:
        compiler = UnifiedFontCompiler(compiled_dir=compiled_dst, cache_dir=Path(cache_tmp))
        rep = compiler.compile_and_install(
            base_sans_candidates=UBAC_INTERFACE_CHAIN,
            base_serif_candidates=UBAC_SERIF_CHAIN,
            base_mono_candidates=UBAC_MONO_CHAIN,
            language_layers_sans=layers,
            language_layers_serif=[],
            language_layers_mono=[],
            local_paths=local_paths,
            skip_fc_match_check=True,
        )
        (compiled_dst / ".prebuilt_meta").write_text(
            json.dumps({"glyph_count": rep.glyph_count, "scripts": rep.scripts_included}, indent=2),
            encoding="utf-8",
        )


def main() -> int:
    stage_ubac_theme()
    stage_ubac_icons()
    stage_ubac_extensions()
    stage_ubac_fonts()
    print(f"Staged authentic Ubac theme, Dark/Light icon packs, cursors, fonts, and extensions in {ASSETS_ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
