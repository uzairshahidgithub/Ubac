#!/usr/bin/env python3
"""Build Ubac's GNOME 50 GDM Login & Lockscreen theme assets:

1. Vector distributor logos (`ubac-logo-text-dark.svg` & `ubac-logo-text.svg`)
   preserving Ubuntu's iconic Circle-of-Friends emblem badge while replacing
   the `"ubuntu"` text with crisp SF Pro / Ubac Sans vector `"Ubac"` wordmark paths.
2. Ocean-Midnight atmospheric blurred wallpaper (`ubac-gdm-backdrop.jpg`) for
   `#lockDialogGroup` derived from Ubac's macOS 26 Tahoe wallpapers.
3. Compiled GNOME Shell GDM resource bundle (`assets/gdm/gnome-shell-theme.gresource`)
   compatible with both vanilla GNOME (`gdm.css`, `gnome-shell*.css`) and Ubuntu
   (`Yaru/gnome-shell*.css`) so `/usr/share/gnome-shell/gdm-theme.gresource` works
   cleanly across Ubuntu 24.04-26.04+ (GNOME 46-51+).
"""

from __future__ import annotations

import argparse
import base64
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_ROOT = REPO_ROOT / "assets"
THEME_SHELL_DIR = ASSETS_ROOT / "themes" / "Ubac" / "gnome-shell"
THEME_ASSETS_DIR = THEME_SHELL_DIR / "assets"
GDM_OUT_DIR = ASSETS_ROOT / "gdm"
YARU_GRESOURCE = Path("/usr/share/gnome-shell/theme/Yaru/gnome-shell-theme.gresource")
UBAC_LOGO_PNG = ASSETS_ROOT / "icons" / "ubac.png"


def _resolve_wordmark_font() -> Path:
    for cand in (
        ASSETS_ROOT / "fonts" / "ubac" / "SF-Pro-Display-Regular.otf",
        ASSETS_ROOT / "fonts" / "ubac-compiled" / "UbacSans-Regular.ttf",
        Path("/usr/share/fonts/truetype/ubac/UbacSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ):
        if cand.is_file():
            return cand
    raise FileNotFoundError("No wordmark font available to generate Ubac GDM logo SVGs.")


def _wordmark_svg_paths(text: str = "Ubac") -> tuple[list[str], float]:
    """Convert `Ubac` into crisp pure-SVG vector `<path d='...'/>` outlines."""
    font_path = _resolve_wordmark_font()
    font = TTFont(str(font_path))
    cmap = font.getBestCmap() or {}
    glyph_set = font.getGlyphSet()
    hmtx = font["hmtx"]

    # Vertically center cap-height cleanly alongside the 256x256 Ubac app squircle (center y=200)
    u_gname = cmap.get(ord("U"), "")
    cap_bounds = BoundsPen(glyph_set)
    if u_gname:
        glyph_set[u_gname].draw(cap_bounds)
    cap_h = (cap_bounds.bounds[3] - cap_bounds.bounds[1]) if cap_bounds.bounds else 1446.0
    scale = 158.0 / max(1.0, cap_h)

    cursor_x = 278.0
    baseline_y = 258.0
    tracking = 7.0
    paths: list[str] = []

    for idx, ch in enumerate(text):
        gname = cmap.get(ord(ch))
        if not gname or gname not in glyph_set:
            continue
        advance_w, _lsb = hmtx[gname]
        pen = SVGPathPen(glyph_set)
        tpen = TransformPen(pen, (scale, 0, 0, -scale, cursor_x, baseline_y))
        glyph_set[gname].draw(tpen)
        d = pen.getCommands()
        if d:
            paths.append(d)
        cursor_x += advance_w * scale + (tracking if idx < len(text) - 1 else 0.0)

    total_w = max(720.0, round(cursor_x + 24.0, 2))
    return paths, total_w


def _ubac_logo_data_uri(size: int = 256) -> str:
    if not UBAC_LOGO_PNG.is_file():
        raise FileNotFoundError(f"Canonical Ubac icon not found at {UBAC_LOGO_PNG}")
    buf = io.BytesIO()
    with Image.open(UBAC_LOGO_PNG) as im:
        im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS).save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def generate_ubac_gdm_logos(out_dir: Path = GDM_OUT_DIR) -> tuple[Path, Path]:
    """Generate icon-only `ubac-logo-text-dark.svg` and `ubac-logo-text.svg` from canonical `ubac.png`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    logo_b64 = _ubac_logo_data_uri(256)
    display_size = 56

    def _build_svg(shadow_hex: str) -> str:
        return (
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg width="{display_size}" height="{display_size}" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 256 256">\n'
            f'  <defs>\n'
            f'    <filter id="ubac-soft" x="-10%" y="-10%" width="120%" height="120%">\n'
            f'      <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="{shadow_hex}" flood-opacity="0.16"/>\n'
            f'    </filter>\n'
            f'  </defs>\n'
            f'  <image aria-label="Ubac Logo" x="8" y="8" width="240" height="240" filter="url(#ubac-soft)" preserveAspectRatio="xMidYMid meet" xlink:href="data:image/png;base64,{logo_b64}"/>\n'
            f'</svg>\n'
        )

    dark_svg = out_dir / "ubac-logo-text-dark.svg"
    light_svg = out_dir / "ubac-logo-text.svg"
    dark_svg.write_text(_build_svg("#ffffff"), encoding="utf-8")
    light_svg.write_text(_build_svg("#1c1d21"), encoding="utf-8")
    return dark_svg, light_svg


def _find_source_wallpaper() -> Path | None:
    wp_dir = ASSETS_ROOT / "wallpapers" / "macos26"
    for preferred in (
        "2026-11-08-17-37-13-WWDC26_Mac.png",
        "MacBook-Pro.jpg",
        "16InchPro.png",
    ):
        cand = wp_dir / preferred
        if cand.is_file():
            return cand
    if wp_dir.is_dir():
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
            hits = sorted(wp_dir.glob(ext))
            if hits:
                return hits[0]
    return None


def render_blurred_gdm_backdrop(
    src_wallpaper: Path | None,
    dest_jpg: Path,
    *,
    width: int = 1920,
    height: int = 1080,
) -> Path:
    """Create a pure Gaussian-blurred wallpaper lock/GDM backdrop (`mfabijanic/gdm3theme-blur`)."""
    dest_jpg.parent.mkdir(parents=True, exist_ok=True)
    if src_wallpaper is not None and src_wallpaper.is_file():
        with Image.open(src_wallpaper) as raw:
            im = raw.convert("RGB")
            src_ratio = im.width / max(1, im.height)
            dst_ratio = width / height
            if src_ratio > dst_ratio:
                new_w = int(im.height * dst_ratio)
                left = (im.width - new_w) // 2
                im = im.crop((left, 0, left + new_w, im.height))
            else:
                new_h = int(im.width / dst_ratio)
                top = (im.height - new_h) // 2
                im = im.crop((0, top, im.width, top + new_h))
            im = im.resize((width, height), Image.Resampling.LANCZOS)
    else:
        im = Image.new("RGB", (width, height), (16, 18, 22))
        draw = ImageDraw.Draw(im)
        for y in range(height):
            t = y / max(1, height - 1)
            c = int(16 + 14 * (1.0 - abs(2 * t - 1)))
            draw.line([(0, y), (width, y)], fill=(c, c + 2, c + 6))

    # Pure gdm3theme-blur style: Gaussian blur of active wallpaper with clean readability brightness
    im = im.filter(ImageFilter.GaussianBlur(radius=32))
    ImageEnhance.Brightness(im).enhance(0.86).save(
        dest_jpg, "JPEG", quality=90, optimize=True, progressive=True
    )
    return dest_jpg


def _extract_yaru_support_files(stage_dir: Path) -> list[str]:
    """Copy base support files from host Yaru gresource (or fallback SVG assets) into stage_dir."""
    files_copied: list[str] = []
    if YARU_GRESOURCE.is_file() and shutil.which("gresource"):
        try:
            res = subprocess.run(
                ["gresource", "list", str(YARU_GRESOURCE)],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
            for res_path in res.stdout.splitlines():
                res_path = res_path.strip()
                if not res_path.startswith("/org/gnome/shell/theme/"):
                    continue
                rel = res_path[len("/org/gnome/shell/theme/"):]
                # Skip CSS files we supply with Ubac's own CSS
                if rel in (
                    "gdm.css",
                    "gnome-shell.css",
                    "gnome-shell-dark.css",
                    "gnome-shell-light.css",
                    "Yaru/gnome-shell.css",
                    "Yaru/gnome-shell-dark.css",
                ):
                    continue
                ext = subprocess.run(
                    ["gresource", "extract", str(YARU_GRESOURCE), res_path],
                    check=True,
                    capture_output=True,
                    timeout=10,
                )
                target = stage_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(ext.stdout)
                files_copied.append(rel)
        except (subprocess.CalledProcessError, OSError):
            pass
    return files_copied


def build_gdm_gresource(
    shell_css_path: Path | None = None,
    backdrop_path: Path | None = None,
    out_gresource: Path | None = None,
) -> Path:
    """Compile `gnome-shell-theme.gresource` for `/usr/share/gnome-shell/gdm-theme.gresource`."""
    glib_res = shutil.which("glib-compile-resources")
    if not glib_res:
        raise RuntimeError("glib-compile-resources is required to compile GDM gresource.")

    css_src = shell_css_path or (THEME_SHELL_DIR / "gnome-shell.css")
    if not css_src.is_file():
        raise FileNotFoundError(f"Missing Ubac gnome-shell.css at {css_src}")

    backdrop_src = backdrop_path or (THEME_ASSETS_DIR / "ubac-gdm-backdrop.jpg")
    target_gres = out_gresource or (GDM_OUT_DIR / "gnome-shell-theme.gresource")
    target_gres.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="ubac-gdm-res-") as tmp:
        stage = Path(tmp)
        entries: set[str] = set(_extract_yaru_support_files(stage))

        # Copy all Ubac gnome-shell/assets into both `assets/` and `Yaru/assets/`
        if THEME_ASSETS_DIR.is_dir():
            for asset_file in THEME_ASSETS_DIR.iterdir():
                if not asset_file.is_file():
                    continue
                for prefix in ("assets", "Yaru/assets"):
                    dst = stage / prefix / asset_file.name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(asset_file, dst)
                    entries.add(f"{prefix}/{asset_file.name}")

        if backdrop_src.is_file():
            for prefix in ("assets", "Yaru/assets"):
                dst = stage / prefix / "ubac-gdm-backdrop.jpg"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backdrop_src, dst)
                entries.add(f"{prefix}/ubac-gdm-backdrop.jpg")

        # Provide Ubuntu Circle-of-Friends start-here icon at resource:///org/gnome/shell/theme/gnome-shell-start.svg
        start_svg = ASSETS_ROOT / "icons" / "Ubac-Icons-Dark" / "places" / "scalable" / "start-here-symbolic.svg"
        if start_svg.is_file():
            for rel_start in ("gnome-shell-start.svg", "Yaru/gnome-shell-start.svg"):
                dst = stage / rel_start
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(start_svg, dst)
                entries.add(rel_start)

        # Ensure CSS variants exist for both upstream GNOME and Ubuntu Yaru resource layouts
        css_text = css_src.read_text(encoding="utf-8", errors="ignore")
        css_targets = (
            "gnome-shell.css",
            "gnome-shell-dark.css",
            "gnome-shell-light.css",
            "gdm.css",
            "Yaru/gnome-shell.css",
            "Yaru/gnome-shell-dark.css",
        )
        for rel_css in css_targets:
            dst = stage / rel_css
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(css_text, encoding="utf-8")
            entries.add(rel_css)

        for minimal_css in ("pad-osd.css", "gnome-shell-high-contrast.css", "Yaru/gnome-shell-high-contrast.css"):
            if minimal_css not in entries:
                dst = stage / minimal_css
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(css_text if "high-contrast" in minimal_css else "", encoding="utf-8")
                entries.add(minimal_css)

        xml_root = ET.Element("gresources")
        gresource_el = ET.SubElement(xml_root, "gresource", prefix="/org/gnome/shell/theme")
        for rel in sorted(entries):
            f_el = ET.SubElement(gresource_el, "file")
            if rel.endswith((".css", ".svg", ".xml")):
                f_el.set("compressed", "true")
            f_el.text = rel

        xml_path = stage / "gnome-shell-theme.gresource.xml"
        ET.ElementTree(xml_root).write(xml_path, encoding="utf-8", xml_declaration=True)

        subprocess.run(
            [
                glib_res,
                f"--sourcedir={stage}",
                f"--target={target_gres}",
                str(xml_path),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
    return target_gres


def build_all(wallpaper_override: Path | None = None, out_dir: Path | None = None) -> tuple[Path, Path, Path, Path]:
    gdm_dir = out_dir or GDM_OUT_DIR
    dark_svg, light_svg = generate_ubac_gdm_logos(gdm_dir)
    wp_src = wallpaper_override if (wallpaper_override and wallpaper_override.is_file()) else _find_source_wallpaper()
    backdrop = render_blurred_gdm_backdrop(wp_src, THEME_ASSETS_DIR / "ubac-gdm-backdrop.jpg")
    gres = build_gdm_gresource(
        shell_css_path=THEME_SHELL_DIR / "gnome-shell.css",
        backdrop_path=backdrop,
        out_gresource=gdm_dir / "gnome-shell-theme.gresource",
    )
    return dark_svg, light_svg, backdrop, gres


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Ubac GDM Lockscreen theme & vector Ubac monogram logos")
    parser.add_argument("--wallpaper", default="", help="Optional custom wallpaper image to blur for GDM backdrop")
    args = parser.parse_args()
    wp = Path(args.wallpaper) if args.wallpaper else None
    dark_svg, light_svg, backdrop, gres = build_all(wallpaper_override=wp)
    print(f"Generated Ubac GDM logos: {dark_svg.name}, {light_svg.name}")
    print(f"Generated gdm3theme-blur backdrop: {backdrop}")
    print(f"Compiled GDM GResource: {gres} ({gres.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
