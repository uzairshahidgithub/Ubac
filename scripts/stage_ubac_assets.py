#!/usr/bin/env python3
"""Stage genuine Ubac theme, Ubac Dark/Light icon packs, cursors, and the
Ubac-required GNOME Shell extensions from `Ubac-backup/` into `assets/`.

Ensures:
- Zero external/third-party theme or icon pack names leak into Ubac `index.theme`
  metadata (`MacOS-Like-Dark` / `MacTahoe` names are scrubbed and rewritten to
  `Ubac-Icons-Dark`, `Ubac-Icons-Base` [Hidden=true], and `Ubac-Icons-Light`).
- `assets/themes/Ubac` ships the authentic Ubac GTK3/GTK4/Shell theme.
- `assets/extensions/` ships the Ubac-required extensions + compiled schemas.
- `assets/icons/Ubac-Icons-Light` is scaffolded cleanly so Light mode icon assets
  can be dropped in later without code changes.
"""

from __future__ import annotations

import configparser
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKUP_ROOT = REPO_ROOT / "Ubac-backup"
ASSETS_ROOT = REPO_ROOT / "assets"

UBAC_EXTENSION_UUIDS: tuple[str, ...] = (
    "ubuntu-dock@ubuntu.com",
    "logomenu@aryan_k",
    "kiwi@kemma",
    "clipboard-indicator@tudmotu.com",
    "system-monitor@gnome-shell-extensions.gcampax.github.com",
    "user-theme@gnome-shell-extensions.gcampax.github.com",
    "blur-my-shell@aunetx",
    "ubuntu-appindicators@ubuntu.com",
    "emoji-copy@felipeftn",
)

OBSOLETE_EXTENSIONS: tuple[str, ...] = (
    "dock@niro.local",
    "macos-control-center@keyunge.dev",
    "snaptile@muse83",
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
            "ButtonLayout": ":minimize,maximize,close",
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

    # 3. Ubac Light Icon Pack
    light_dst = ASSETS_ROOT / "icons" / "Ubac-Icons-Light"
    (light_dst / "apps" / "256").mkdir(parents=True, exist_ok=True)
    (light_dst / "places" / "scalable").mkdir(parents=True, exist_ok=True)
    (light_dst / "places" / "symbolic").mkdir(parents=True, exist_ok=True)
    (light_dst / "apps" / "scalable").mkdir(parents=True, exist_ok=True)
    (light_dst / "apps" / "symbolic").mkdir(parents=True, exist_ok=True)
    (light_dst / "status" / "symbolic").mkdir(parents=True, exist_ok=True)
    (light_dst / "categories" / "symbolic").mkdir(parents=True, exist_ok=True)
    # Write clean freedesktop index.theme for Ubac-Icons-Light (NEVER inheriting Ubac-Icons-Dark)
    (light_dst / "index.theme").write_text(
        "[Icon Theme]\n"
        "Name=Ubac-Icons-Light\n"
        "Comment=Ubac macOS Icon Pack (Light Mode)\n"
        "Inherits=Ubac-Icons-Base,Adwaita,hicolor\n"
        "Example=folder\n"
        "Directories=apps/256,places/scalable,places/symbolic,apps/scalable,apps/symbolic,status/symbolic,categories/symbolic\n\n"
        "[apps/256]\n"
        "Size=256\n"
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
        "[places/symbolic]\n"
        "Size=16\n"
        "Context=Places\n"
        "Type=Fixed\n\n"
        "[apps/scalable]\n"
        "Size=64\n"
        "Context=Applications\n"
        "Type=Scalable\n"
        "MinSize=16\n"
        "MaxSize=512\n\n"
        "[apps/symbolic]\n"
        "Size=16\n"
        "Context=Applications\n"
        "Type=Fixed\n\n"
        "[status/symbolic]\n"
        "Size=16\n"
        "Context=Status\n"
        "Type=Fixed\n\n"
        "[categories/symbolic]\n"
        "Size=16\n"
        "Context=Categories\n"
        "Type=Fixed\n",
        encoding="utf-8",
    )
    for rel in (
        "places/scalable/folder.svg",
        "places/scalable/user-home.svg",
    ):
        cand = dark_dst / rel
        if cand.is_file():
            dest_svg = light_dst / rel
            if not dest_svg.exists():
                shutil.copy2(cand, dest_svg)

    (light_dst / "README.md").write_text(
        "# Ubac Light Mode Icon Pack\n\n"
        "Dedicated macOS 26 Light Mode icon pack (`apps/256`, `places/scalable`, `status/symbolic`),\n"
        "inheriting only `Ubac-Icons-Base` for shared panel/system glyphs.\n",
        encoding="utf-8",
    )

    # 3b. Top-left Ubuntu panel emblem (replacing Apple logo), crisp thin-line Settings gear,
    #     and accurate macOS SF-weight Control Center Wi-Fi / Sound / Power / Mode symbolic icons.
    ubuntu_emblem_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        ' <g fill="#2e3436">\n'
        '  <path d="m10.176 10.551a1.675 1.675 0 0 1 1.6738 1.6738 1.675 1.675 0 0 1-1.6738 1.6758 1.675 1.675 0 0 1-1.6758-1.6758 1.675 1.675 0 0 1 1.6758-1.6738z"/>\n'
        '  <path d="m4.5898 10.086a4.04 4.04 0 0 0 2.7754 2.125 1.445 1.445 0 0 0 0.41016 0.06445 2.355 2.355 0 0 0 0.5 1.4004 5.5 5.5 0 0 1-1.1855-0.125 5.435 5.435 0 0 1-3.9258-3.291 2.415 2.415 0 0 0 1.4258-0.17383z"/>\n'
        '  <path d="m3.5898 6.2344a1.675 1.675 0 0 1 1.6758 1.6758 1.675 1.675 0 0 1-1.6758 1.6758 1.675 1.675 0 0 1-1.6758-1.6758 1.675 1.675 0 0 1 1.6758-1.6758z"/>\n'
        '  <path d="m12.775 5.1992a5.5 5.5 0 0 1-0.27539 6.416 2.29 2.29 0 0 0-0.80078-1.2402 4.04 4.04 0 0 0 0.52539-1.3008 4.11 4.11 0 0 0-0.38867-2.7734 2.425 2.425 0 0 0 0.93945-1.1016z"/>\n'
        '  <path d="m8.1191 2.7402a5.5 5.5 0 0 1 0.51562 0.015625 2.315 2.315 0 0 0-0.45898 0.97461 3.21 3.21 0 0 0-0.050781 0.375 4.06 4.06 0 0 0-3.2891 1.7598 2.42 2.42 0 0 0-0.76172-0.31445 2.325 2.325 0 0 0-0.5-0.050781h-0.125a5.5 5.5 0 0 1 4.6699-2.7598z"/>\n'
        '  <path d="m10.551 2.5645a1.675 1.675 0 0 1 1.6738 1.6758 1.675 1.675 0 0 1-1.6738 1.6738 1.675 1.675 0 0 1-1.6758-1.6738 1.675 1.675 0 0 1 1.6758-1.6758z"/>\n'
        ' </g>\n'
        '</svg>\n'
    )
    # Crisp 1px uniform outline path gear (matches line icons & recolors cleanly in GNOME St)
    gear_line_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        ' <path fill="#2e3436" fill-rule="evenodd" d="m7.5098 0c-0.52809 0-1.0357 0.20965-1.4082 0.58398-0.37025 0.37201-0.57804 0.87775-0.57812 1.4023-0.00786 0.54777-0.44262 0.97755-0.99023 0.97852-0.16287-0.00203-0.32085-0.047717-0.46094-0.13086l-0.00781-0.00391c-0.94825-0.54336-2.1712-0.2126-2.7168 0.73438l-0.51562 0.84766-0.005859 0.00977c-0.54496 0.94581-0.21898 2.168 0.72461 2.7168l0.00195 0.00195c0.30786 0.17772 0.49609 0.50395 0.49609 0.85938 0 0.35554-0.18818 0.68159-0.49609 0.85938-0.94343 0.54576-1.2713 1.7669-0.72656 2.7109l0.48828 0.8438c0.25709 0.46235 0.68834 0.80462 1.1973 0.94922 0.50986 0.14497 1.0572 0.0795 1.5195-0.17969l0.00586-0.0039c0.22559-0.13165 0.49383-0.16716 0.74609-0.09961 0.25231 0.0675 0.46602 0.23231 0.5957 0.45898l0.00391 0.0078c0.083519 0.14076 0.12916 0.29929 0.13086 0.46289 0.00256 1.0925 0.89902 1.9883 1.9922 1.9883h0.97852c1.0911 0 1.987-0.89332 1.9922-1.9844v-0.0039c-0.0013-0.26322 0.10291-0.51496 0.28906-0.70117 0.18507-0.18507 0.43568-0.2872 0.69727-0.28711 0.16548 0.0054 0.32874 0.05101 0.47266 0.13281 0.9455 0.54308 2.1684 0.21626 2.7168-0.72656l0.50977-0.85156 0.0039-0.0059c0.26597-0.45645 0.3393-0.99921 0.20312-1.5098-0.13616-0.51046-0.46983-0.94747-0.92774-1.2109-0.22759-0.13092-0.39325-0.34587-0.46094-0.59961-0.06766-0.25363-0.03256-0.52315 0.09961-0.75l0.002-0.00391c0.08524-0.1488 0.20851-0.27212 0.35742-0.35742l0.0039-0.00195c0.89916-0.52597 1.2257-1.6612 0.77734-2.5859l-0.05273-0.13086-0.48633-0.84375c-0.54562-0.94691-1.7685-1.2777-2.7168-0.73438l-0.0059 0.00391c-0.22567 0.13295-0.49439 0.17132-0.74805 0.10547-0.25358-0.06584-0.47094-0.23099-0.60352-0.45703-0.08345-0.14063-0.12913-0.29929-0.13086-0.46289 0.01552-0.53821-0.1872-1.0612-0.5625-1.4473-0.37528-0.38603-0.89133-0.60374-1.4297-0.60352h-0.97852zm0 1h0.97852c0.26844 0 0.52569 0.10822 0.71289 0.30078 0.18718 0.19253 0.28703 0.45232 0.2793 0.74023 0.00358 0.33821 0.097494 0.6697 0.26953 0.96094 0.26667 0.45468 0.70265 0.78549 1.2129 0.91797 0.50797 0.13186 1.049 0.057654 1.502-0.20703 0.48013-0.2751 1.0773-0.11421 1.3535 0.36523l0.46875 0.8125 0.01758 0.035156c0.27261 0.47764 0.11336 1.0719-0.36133 1.3496-0.30024 0.17284-0.54975 0.42233-0.72266 0.72461-0.26515 0.45616-0.33913 0.99992-0.20312 1.5098 0.13615 0.51038 0.4697 0.9455 0.92773 1.209 0.22756 0.13093 0.39328 0.3479 0.46094 0.60156 0.0673 0.25234 0.03091 0.51999-0.09961 0.75l-0.51562 0.85746c-0.27779 0.47762-0.87471 0.63719-1.3535 0.36133-0.2916-0.1656-0.62562-0.25872-0.95902-0.26762-0.52982-0.0026-1.0394 0.20741-1.4141 0.58203-0.37447 0.37457-0.58457 0.88233-0.58203 1.4121-0.00472 0.55042-0.44117 0.98438-0.99219 0.98438h-0.97852c-0.55436 0-0.99414-0.43796-0.99414-0.99809-0.00351-0.33749-0.096364-0.66827-0.26758-0.95898-0.26208-0.45657-0.69447-0.79164-1.2031-0.92774-0.50677-0.13569-1.0479-0.06304-1.502 0.19922-0.23061 0.12928-0.5016 0.16018-0.75586 0.08789-0.25426-0.07224-0.46952-0.24144-0.59766-0.47266l-0.4961-0.85746c-0.27481-0.47621-0.11658-1.0704 0.35938-1.3457 0.61589-0.35561 0.99609-1.0154 0.99609-1.7266 0-0.71066-0.38088-1.3689-0.99609-1.7265-0.47648-0.27816-0.63497-0.87326-0.35938-1.3516l0.52148-0.85743c0.27621-0.47941 0.87345-0.64227 1.3535-0.36719 0.29021 0.17048 0.62039 0.26408 0.96289 0.26758 1.0839 0 1.9766-0.88107 1.9922-1.9746-0.00125-0.26248 0.10196-0.51319 0.28711-0.69922 0.18511-0.186 0.43681-0.29102 0.69922-0.29102zm0.49023 4c-1.6509 0-3 1.3491-3 3s1.3491 3 3 3 3-1.3491 3-3-1.3491-3-3-3zm0 1c1.1105 0 2 0.88951 2 2s-0.88951 2-2 2-2-0.88951-2-2 0.88951-2 2-2z"/>\n'
        '</svg>\n'
    )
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
    wifi_disabled_svg = (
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
    wifi_no_route_svg = (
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
    def _speaker_svg(bars: int, muted: bool = False) -> str:
        body = '<path fill="#2e3436" d="M1.20 6.00L3.80 6.00L7.20 2.80L7.20 13.20L3.80 10.00L1.20 10.00Z"/>\n'
        if muted:
            return (
                '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
                f'  {body}'
                '  <path fill="#2e3436" d="M9.47 6.53L13.47 10.53L14.53 9.47L10.53 5.47Z"/>'
                '<circle fill="#2e3436" cx="10.00" cy="6.00" r="0.75"/><circle fill="#2e3436" cx="14.00" cy="10.00" r="0.75"/>'
                '<path fill="#2e3436" d="M13.47 5.47L9.47 9.47L10.53 10.53L14.53 6.53Z"/>'
                '<circle fill="#2e3436" cx="14.00" cy="6.00" r="0.75"/><circle fill="#2e3436" cx="10.00" cy="10.00" r="0.75"/>\n'
                '</svg>\n'
            )
        def op(level: int) -> str:
            return '' if bars >= level else ' opacity="0.3"'
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
            f'  {body}'
            f'  <g{op(1)}><path fill="#2e3436" d="M9.10 5.39A3.9 3.9 0 0 1 9.10 10.61L8.06 9.67A2.5 2.5 0 0 0 8.06 6.33Z"/><circle fill="#2e3436" cx="8.58" cy="5.86" r="0.70"/><circle fill="#2e3436" cx="8.58" cy="10.14" r="0.70"/></g>\n'
            f'  <g{op(2)}><path fill="#2e3436" d="M10.96 3.72A6.4 6.4 0 0 1 10.96 12.28L9.92 11.35A5.0 5.0 0 0 0 9.92 4.65Z"/><circle fill="#2e3436" cx="10.44" cy="4.19" r="0.70"/><circle fill="#2e3436" cx="10.44" cy="11.81" r="0.70"/></g>\n'
            f'  <g{op(3)}><path fill="#2e3436" d="M12.81 2.04A8.9 8.9 0 0 1 12.81 13.96L11.77 13.02A7.5 7.5 0 0 0 11.77 2.98Z"/><circle fill="#2e3436" cx="12.29" cy="2.51" r="0.70"/><circle fill="#2e3436" cx="12.29" cy="13.49" r="0.70"/></g>\n'
            '</svg>\n'
        )
    gauge_arc = '<path fill="#2e3436" d="M1.80 12.46A6.6 6.6 0 1 1 14.20 12.46L12.70 11.91A5.0 5.0 0 1 0 3.30 11.91Z"/><circle fill="#2e3436" cx="2.55" cy="12.18" r="0.80"/><circle fill="#2e3436" cx="13.45" cy="12.18" r="0.80"/>'
    gauge_low_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        f'  {gauge_arc}<path fill="#2e3436" d="M8.51 9.59L5.30 6.89L4.27 8.11L7.49 10.81Z"/><circle fill="#2e3436" cx="8.00" cy="10.20" r="0.80"/><circle fill="#2e3436" cx="4.78" cy="7.50" r="0.80"/><circle fill="#2e3436" cx="8.00" cy="10.20" r="1.70"/>\n'
        '</svg>\n'
    )
    gauge_mid_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        f'  {gauge_arc}<path fill="#2e3436" d="M8.80 10.20L8.80 6.00L7.20 6.00L7.20 10.20Z"/><circle fill="#2e3436" cx="8.00" cy="10.20" r="0.80"/><circle fill="#2e3436" cx="8.00" cy="6.00" r="0.80"/><circle fill="#2e3436" cx="8.00" cy="10.20" r="1.70"/>\n'
        '</svg>\n'
    )
    gauge_high_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        f'  {gauge_arc}<path fill="#2e3436" d="M8.51 10.81L11.73 8.11L10.70 6.89L7.49 9.59Z"/><circle fill="#2e3436" cx="8.00" cy="10.20" r="0.80"/><circle fill="#2e3436" cx="11.22" cy="7.50" r="0.80"/><circle fill="#2e3436" cx="8.00" cy="10.20" r="1.70"/>\n'
        '</svg>\n'
    )
    dark_mode_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        '  <path fill="#2e3436" fill-rule="evenodd" d="M8 1.5A6.5 6.5 0 1 1 8 14.5A6.5 6.5 0 1 1 8 1.5ZM8 3A5 5 0 1 0 8 13A5 5 0 1 0 8 3Z"/>'
        '<path fill="#2e3436" d="M8 3A5 5 0 0 1 8 13Z"/>\n'
        '</svg>\n'
    )
    night_light_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        '  <path fill="#2e3436" d="M4.4 11.2A3.6 3.6 0 0 1 11.6 11.2Z"/>'
        '<path fill="#2e3436" d="M1.80 13.95L14.20 13.95L14.20 12.45L1.80 12.45Z"/>'
        '<circle fill="#2e3436" cx="1.80" cy="13.20" r="0.75"/><circle fill="#2e3436" cx="14.20" cy="13.20" r="0.75"/>'
        '<path fill="#2e3436" d="M3.44 8.60L2.14 8.08L1.62 9.38L2.92 9.90Z"/><circle fill="#2e3436" cx="3.18" cy="9.25" r="0.70"/><circle fill="#2e3436" cx="1.88" cy="8.73" r="0.70"/>'
        '<path fill="#2e3436" d="M4.82 7.03L3.83 6.04L2.84 7.03L3.83 8.02Z"/><circle fill="#2e3436" cx="4.32" cy="7.52" r="0.70"/><circle fill="#2e3436" cx="3.33" cy="6.53" r="0.70"/>'
        '<path fill="#2e3436" d="M8.70 6.00L8.70 4.60L7.30 4.60L7.30 6.00Z"/><circle fill="#2e3436" cx="8.00" cy="6.00" r="0.70"/><circle fill="#2e3436" cx="8.00" cy="4.60" r="0.70"/>'
        '<path fill="#2e3436" d="M12.17 8.02L13.16 7.03L12.17 6.04L11.18 7.03Z"/><circle fill="#2e3436" cx="11.68" cy="7.52" r="0.70"/><circle fill="#2e3436" cx="12.67" cy="6.53" r="0.70"/>'
        '<path fill="#2e3436" d="M13.08 9.90L14.38 9.38L13.86 8.08L12.56 8.60Z"/><circle fill="#2e3436" cx="12.82" cy="9.25" r="0.70"/><circle fill="#2e3436" cx="14.12" cy="8.73" r="0.70"/>\n'
        '</svg>\n'
    )
    sun_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        '  <circle fill="#2e3436" cx="8.00" cy="8.00" r="3.00"/>'
        '<path fill="#2e3436" d="M13.00 8.75L14.40 8.75L14.40 7.25L13.00 7.25Z"/><circle fill="#2e3436" cx="13.00" cy="8.00" r="0.75"/><circle fill="#2e3436" cx="14.40" cy="8.00" r="0.75"/>'
        '<path fill="#2e3436" d="M11.01 12.07L12.00 13.06L13.06 12.00L12.07 11.01Z"/><circle fill="#2e3436" cx="11.54" cy="11.54" r="0.75"/><circle fill="#2e3436" cx="12.53" cy="12.53" r="0.75"/>'
        '<path fill="#2e3436" d="M7.25 13.00L7.25 14.40L8.75 14.40L8.75 13.00Z"/><circle fill="#2e3436" cx="8.00" cy="13.00" r="0.75"/><circle fill="#2e3436" cx="8.00" cy="14.40" r="0.75"/>'
        '<path fill="#2e3436" d="M3.93 11.01L2.94 12.00L4.00 13.06L4.99 12.07Z"/><circle fill="#2e3436" cx="4.46" cy="11.54" r="0.75"/><circle fill="#2e3436" cx="3.47" cy="12.53" r="0.75"/>'
        '<path fill="#2e3436" d="M3.00 7.25L1.60 7.25L1.60 8.75L3.00 8.75Z"/><circle fill="#2e3436" cx="3.00" cy="8.00" r="0.75"/><circle fill="#2e3436" cx="1.60" cy="8.00" r="0.75"/>'
        '<path fill="#2e3436" d="M4.99 3.93L4.00 2.94L2.94 4.00L3.93 4.99Z"/><circle fill="#2e3436" cx="4.46" cy="4.46" r="0.75"/><circle fill="#2e3436" cx="3.47" cy="3.47" r="0.75"/>'
        '<path fill="#2e3436" d="M8.75 3.00L8.75 1.60L7.25 1.60L7.25 3.00Z"/><circle fill="#2e3436" cx="8.00" cy="3.00" r="0.75"/><circle fill="#2e3436" cx="8.00" cy="1.60" r="0.75"/>'
        '<path fill="#2e3436" d="M12.07 4.99L13.06 4.00L12.00 2.94L11.01 3.93Z"/><circle fill="#2e3436" cx="11.54" cy="4.46" r="0.75"/><circle fill="#2e3436" cx="12.53" cy="3.47" r="0.75"/>\n'
        '</svg>\n'
    )
    bluetooth_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        '  <path fill="#2e3436" d="M6.80 2.00L6.80 14.00L8.40 14.00L8.40 2.00Z"/><circle fill="#2e3436" cx="7.60" cy="2.00" r="0.80"/><circle fill="#2e3436" cx="7.60" cy="14.00" r="0.80"/>'
        '<path fill="#2e3436" d="M7.08 2.61L10.88 5.81L11.92 4.59L8.12 1.39Z"/><circle fill="#2e3436" cx="11.40" cy="5.20" r="0.80"/>'
        '<path fill="#2e3436" d="M10.89 4.58L4.09 10.18L5.11 11.42L11.91 5.82Z"/><circle fill="#2e3436" cx="4.60" cy="10.80" r="0.80"/>'
        '<path fill="#2e3436" d="M4.09 5.82L10.89 11.42L11.91 10.18L5.11 4.58Z"/><circle fill="#2e3436" cx="4.60" cy="5.20" r="0.80"/><circle fill="#2e3436" cx="11.40" cy="10.80" r="0.80"/>'
        '<path fill="#2e3436" d="M10.88 10.19L7.08 13.39L8.12 14.61L11.92 11.41Z"/>\n'
        '</svg>\n'
    )
    airplane_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        '  <g transform="rotate(45 8 8) translate(0.4 0.2) scale(0.92) translate(0.7 0.7)">'
        '<path fill="#2e3436" d="M6.85 1.80L6.85 12.60L9.15 12.60L9.15 1.80Z"/><circle fill="#2e3436" cx="8.00" cy="1.80" r="1.15"/><circle fill="#2e3436" cx="8.00" cy="12.60" r="1.15"/>'
        '<path fill="#2e3436" d="M8.00 5.60L14.30 9.20L14.30 10.60L8.00 8.70L1.70 10.60L1.70 9.20Z"/><path fill="#2e3436" d="M8.00 11.30L10.90 13.30L10.90 14.40L8.00 13.60L5.10 14.40L5.10 13.30Z"/>'
        '</g>\n'
        '</svg>\n'
    )
    moon_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        '  <path fill="#2e3436" d="M6.68 2.47A6.0 6.0 0 1 0 13.57 9.00A5.0 5.0 0 0 1 6.68 2.47Z"/>\n'
        '</svg>\n'
    )
    keyboard_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">\n'
        '  <path fill="#2e3436" fill-rule="evenodd" d="M2.5 8.5H13.5A1.5 1.5 0 0 1 15 10V13.5A1.5 1.5 0 0 1 13.5 15H2.5A1.5 1.5 0 0 1 1 13.5V10A1.5 1.5 0 0 1 2.5 8.5ZM2.6 9.9V13.6H13.4V9.9Z"/>'
        '<rect fill="#2e3436" x="2.95" y="10.7" width="1.3" height="1.1" rx="0.3"/>'
        '<rect fill="#2e3436" x="5.05" y="10.7" width="1.3" height="1.1" rx="0.3"/>'
        '<rect fill="#2e3436" x="7.15" y="10.7" width="1.3" height="1.1" rx="0.3"/>'
        '<rect fill="#2e3436" x="9.25" y="10.7" width="1.3" height="1.1" rx="0.3"/>'
        '<rect fill="#2e3436" x="11.35" y="10.7" width="1.3" height="1.1" rx="0.3"/>'
        '<rect fill="#2e3436" x="5" y="12.3" width="6" height="0.9" rx="0.4"/>'
        '<circle fill="#2e3436" cx="8.00" cy="4.20" r="1.70"/>'
        '<path fill="#2e3436" d="M5.20 3.60L4.10 3.60L4.10 4.80L5.20 4.80Z"/><circle fill="#2e3436" cx="5.20" cy="4.20" r="0.60"/><circle fill="#2e3436" cx="4.10" cy="4.20" r="0.60"/>'
        '<path fill="#2e3436" d="M6.44 1.80L5.67 1.02L4.82 1.87L5.60 2.64Z"/><circle fill="#2e3436" cx="6.02" cy="2.22" r="0.60"/><circle fill="#2e3436" cx="5.24" cy="1.44" r="0.60"/>'
        '<path fill="#2e3436" d="M8.60 1.40L8.60 0.30L7.40 0.30L7.40 1.40Z"/><circle fill="#2e3436" cx="8.00" cy="1.40" r="0.60"/><circle fill="#2e3436" cx="8.00" cy="0.30" r="0.60"/>'
        '<path fill="#2e3436" d="M10.40 2.64L11.18 1.87L10.33 1.02L9.56 1.80Z"/><circle fill="#2e3436" cx="9.98" cy="2.22" r="0.60"/><circle fill="#2e3436" cx="10.76" cy="1.44" r="0.60"/>'
        '<path fill="#2e3436" d="M10.80 4.80L11.90 4.80L11.90 3.60L10.80 3.60Z"/><circle fill="#2e3436" cx="10.80" cy="4.20" r="0.60"/><circle fill="#2e3436" cx="11.90" cy="4.20" r="0.60"/>\n'
        '</svg>\n'
    )

    shell_status_icons: dict[str, str] = {
        "network-wireless-signal-none-symbolic.svg": _wifi_svg(0),
        "network-wireless-signal-weak-symbolic.svg": _wifi_svg(1),
        "network-wireless-signal-ok-symbolic.svg": _wifi_svg(2),
        "network-wireless-signal-good-symbolic.svg": _wifi_svg(3),
        "network-wireless-signal-excellent-symbolic.svg": _wifi_svg(3),
        "network-wireless-symbolic.svg": _wifi_svg(3),
        "network-wireless-acquiring-symbolic.svg": _wifi_svg(1),
        "network-wireless-disabled-symbolic.svg": wifi_disabled_svg,
        "network-wireless-offline-symbolic.svg": wifi_disabled_svg,
        "network-wireless-no-route-symbolic.svg": wifi_no_route_svg,
        "audio-volume-muted-symbolic.svg": _speaker_svg(0, muted=True),
        "audio-volume-muted-blocking-symbolic.svg": _speaker_svg(0, muted=True),
        "audio-volume-low-symbolic.svg": _speaker_svg(1),
        "audio-volume-medium-symbolic.svg": _speaker_svg(2),
        "audio-volume-high-symbolic.svg": _speaker_svg(3),
        "audio-volume-overamplified-symbolic.svg": _speaker_svg(3),
        "power-profile-power-saver-symbolic.svg": gauge_low_svg,
        "power-profile-balanced-symbolic.svg": gauge_mid_svg,
        "power-profile-performance-symbolic.svg": gauge_high_svg,
        "dark-mode-symbolic.svg": dark_mode_svg,
        "night-light-symbolic.svg": night_light_svg,
        "display-brightness-symbolic.svg": sun_svg,
        "keyboard-brightness-symbolic.svg": keyboard_svg,
        "bluetooth-active-symbolic.svg": bluetooth_svg,
        "airplane-mode-symbolic.svg": airplane_svg,
        "notifications-disabled-symbolic.svg": moon_svg,
        "preferences-system-symbolic.svg": gear_line_svg,
        "emblem-system-symbolic.svg": gear_line_svg,
        "org.gnome.Settings-symbolic.svg": gear_line_svg,
        "start-here-symbolic.svg": ubuntu_emblem_svg,
    }

    shell_icons_root = ASSETS_ROOT / "themes" / "Ubac" / "gnome-shell" / "icons" / "scalable"
    if shell_icons_root.is_dir():
        for fname, content in shell_status_icons.items():
            target = shell_icons_root / "status" / fname
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        for app_fname, content in (
            ("org.gnome.Settings-symbolic.svg", gear_line_svg),
            ("preferences-system-symbolic.svg", gear_line_svg),
        ):
            target = shell_icons_root / "apps" / app_fname
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        for place_fname in ("start-here-symbolic.svg", "start-here.svg"):
            target = shell_icons_root / "places" / place_fname
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(ubuntu_emblem_svg, encoding="utf-8")
        action_dark = shell_icons_root / "actions" / "dark-mode-symbolic.svg"
        if action_dark.parent.is_dir():
            action_dark.write_text(dark_mode_svg, encoding="utf-8")

    # Replace Apple logo start-here SVGs with Ubuntu emblem & install line-weight Settings + Control Center SVGs across packs
    for icon_pack_dir in (base_dst, dark_dst, ASSETS_ROOT / "icons" / "Ubac-Icons-Light"):
        if not icon_pack_dir.is_dir():
            continue
        for existing_start in icon_pack_dir.rglob("start-here*.svg"):
            if "fedora" in existing_start.name or "pop-os" in existing_start.name:
                continue
            existing_start.write_text(ubuntu_emblem_svg, encoding="utf-8")
        for rel_start in (
            "places/scalable/start-here-symbolic.svg",
            "places/symbolic/start-here-symbolic.svg",
            "status/symbolic/start-here-symbolic.svg",
        ):
            sp = icon_pack_dir / rel_start
            sp.parent.mkdir(parents=True, exist_ok=True)
            sp.write_text(ubuntu_emblem_svg, encoding="utf-8")

        for rel_sym in (
            "categories/symbolic/preferences-system-symbolic.svg",
            "apps/symbolic/preferences-system-symbolic.svg",
            "apps/symbolic/org.gnome.Settings-symbolic.svg",
            "status/symbolic/preferences-system-symbolic.svg",
            "status/symbolic/emblem-system-symbolic.svg",
            "status/symbolic/org.gnome.Settings-symbolic.svg",
            "categories/symbolic/preferences-desktop-symbolic.svg",
        ):
            sym_path = icon_pack_dir / rel_sym
            sym_path.parent.mkdir(parents=True, exist_ok=True)
            sym_path.write_text(gear_line_svg, encoding="utf-8")

        if icon_pack_dir != base_dst:
            status_sym_dir = icon_pack_dir / "status" / "symbolic"
            status_sym_dir.mkdir(parents=True, exist_ok=True)
            for fname, content in shell_status_icons.items():
                if fname.startswith(("network-wireless-", "audio-volume-", "power-profile-")):
                    (status_sym_dir / fname).write_text(content, encoding="utf-8")

    # 3c. Remove deprecated Clear/Tinted icon packs so strictly Dark & Light exist
    for extra_pack in ("Ubac-Icons-Clear", "Ubac-Icons-Tinted"):
        extra_dir = ASSETS_ROOT / "icons" / extra_pack
        if extra_dir.exists():
            shutil.rmtree(extra_dir, ignore_errors=True)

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
        sdir = dst / "schemas"
        if sdir.is_dir() and any(sdir.glob("*.gschema.xml")):
            glib_compile = shutil.which("glib-compile-schemas")
            if glib_compile:
                subprocess.run([glib_compile, str(sdir)], check=True, capture_output=True)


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
