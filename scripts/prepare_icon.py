#!/usr/bin/env python3
"""Prepare canonical `Ubac Icon.png` into `assets/icons/ubac.png` and generate
hicolor icon sizes (16, 24, 32, 48, 64, 128, 256, 512, plus scalable raster copy).

Rules enforced (Addendum v2 §A):
- Never recolors, crops, distorts, or regenerates the brand mark.
- If `Ubac Icon.png` is already a square power-of-two PNG, copies it verbatim.
- Otherwise pads with pure transparency (`rgba(0,0,0,0)`) to the nearest square
  power-of-two canvas, centering the original mark at 1:1 pixel fidelity without scaling.
- Generates hicolor raster sizes via ImageMagick `convert` (falling back to Pillow LANCZOS
  only if `convert` is absent on a minimal host).
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
HICOLOR_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256, 512)


def _nearest_power_of_two(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


def locate_source_icon(repo_root: Path = REPO_ROOT) -> Path:
    candidates = [
        repo_root / "assets" / "Ubac Icon.png",
        repo_root / "Ubac Icon.png",
    ]
    for c in candidates:
        if c.is_file():
            return c
    raise FileNotFoundError(
        "Canonical brand icon 'Ubac Icon.png' not found in project root or assets/."
    )


def prepare_canonical_source_icon(
    source_icon: Path | None = None,
    dest_icon: Path | None = None,
) -> Path:
    src = source_icon or locate_source_icon()
    dst = dest_icon or (REPO_ROOT / "assets" / "icons" / "ubac.png")
    dst.parent.mkdir(parents=True, exist_ok=True)

    with Image.open(src) as im:
        width, height = im.size
        is_square_pow2 = (width == height) and (width > 0) and ((width & (width - 1)) == 0)

        if is_square_pow2:
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            return dst

        # Pad with pure transparency to nearest square power-of-two canvas WITHOUT scaling
        target_side = _nearest_power_of_two(max(width, height))
        rgba = im.convert("RGBA")
        canvas = Image.new("RGBA", (target_side, target_side), (0, 0, 0, 0))
        offset_x = (target_side - width) // 2
        offset_y = (target_side - height) // 2
        canvas.paste(rgba, (offset_x, offset_y))
        canvas.save(dst, format="PNG")
    return dst


def generate_hicolor_tree(master_png: Path, hicolor_root: Path) -> list[Path]:
    """Generate 16..512 hicolor PNGs plus `scalable/apps/ubac.png` referencing 512x512."""
    convert_bin = shutil.which("convert")
    generated: list[Path] = []

    for size in HICOLOR_SIZES:
        out_dir = hicolor_root / f"{size}x{size}" / "apps"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_png = out_dir / "ubac.png"

        if convert_bin:
            subprocess.run(
                [
                    convert_bin,
                    str(master_png),
                    "-filter",
                    "Lanczos",
                    "-resize",
                    f"{size}x{size}",
                    f"PNG32:{out_png}",
                ],
                check=True,
                capture_output=True,
                timeout=30,
            )
        else:
            with Image.open(master_png) as im:
                resized = im.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
                resized.save(out_png, format="PNG")
        generated.append(out_png)

    # Scalable copy at <hicolor>/scalable/apps/ubac.png referencing the largest (512x512) raster
    scalable_dir = hicolor_root / "scalable" / "apps"
    scalable_dir.mkdir(parents=True, exist_ok=True)
    scalable_png = scalable_dir / "ubac.png"
    largest_png = hicolor_root / "512x512" / "apps" / "ubac.png"
    shutil.copy2(largest_png, scalable_png)
    generated.append(scalable_png)
    return generated


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare Ubac canonical brand icon & hicolor tree")
    parser.add_argument(
        "--hicolor-dest",
        type=Path,
        default=None,
        help="Optional target hicolor directory (e.g. debian/ubac/usr/share/icons/hicolor)",
    )
    args = parser.parse_args()

    master = prepare_canonical_source_icon()
    print(f"Prepared canonical square power-of-two icon: {master}")
    if args.hicolor_dest is not None:
        written = generate_hicolor_tree(master, args.hicolor_dest)
        print(f"Generated {len(written)} hicolor icon files under {args.hicolor_dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
