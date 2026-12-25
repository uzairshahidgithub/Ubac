#!/usr/bin/env python3
"""Fetch and compose authentic specimen preview strips for all Ubac Emoji Packs."""

from __future__ import annotations

import io
from pathlib import Path
import sys
import tempfile
import urllib.request
from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "assets" / "emoji-previews"

APPLE_CODES = ("1f600", "1f680", "1f389", "2764-fe0f", "2728", "1f34e")
OPENMOJI_CODES = ("1F600", "1F680", "1F389", "2764", "2728", "1F34E")

PACK_URLS: dict[str, list[str]] = {
    "apple-color-emoji": [
        f"https://cdn.jsdelivr.net/npm/emoji-datasource-apple/img/apple/64/{c}.png" for c in APPLE_CODES
    ],
    "noto-color-emoji": [
        f"https://cdn.jsdelivr.net/npm/emoji-datasource-google/img/google/64/{c}.png" for c in APPLE_CODES
    ],
    "twemoji-color": [
        f"https://cdn.jsdelivr.net/npm/emoji-datasource-twitter/img/twitter/64/{c}.png" for c in APPLE_CODES
    ],
    "openmoji-color": [
        f"https://cdn.jsdelivr.net/gh/hfg-gmuend/openmoji@15.1.0/color/72x72/{c}.png" for c in OPENMOJI_CODES
    ],
}


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Ubac-AssetBuilder/1.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read()


def build_strip(pack_id: str, urls: list[str]) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{pack_id}.png"
    tile_sz = 44
    gap = 8
    w = len(urls) * tile_sz + (len(urls) - 1) * gap
    canvas = Image.new("RGBA", (w, tile_sz), (0, 0, 0, 0))
    for i, url in enumerate(urls):
        raw = _get(url)
        glyph = Image.open(io.BytesIO(raw)).convert("RGBA").resize((tile_sz, tile_sz), Image.Resampling.LANCZOS)
        canvas.paste(glyph, (i * (tile_sz + gap), 0), glyph)
    canvas.save(out, format="PNG")
    return out


def build_blobmoji_strip() -> Path:
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    gi.require_version("Gio", "2.0")
    gi.require_version("GLib", "2.0")
    from gi.repository import GdkPixbuf, Gio, GLib

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "blobmoji.png"
    codes = ("1f600", "1f680", "1f389", "2764", "2728", "1f34e")
    tile_sz = 44
    gap = 8
    w = len(codes) * tile_sz + (len(codes) - 1) * gap
    canvas = Image.new("RGBA", (w, tile_sz), (0, 0, 0, 0))
    for i, c in enumerate(codes):
        svg_bytes = _get(f"https://cdn.jsdelivr.net/gh/C1710/blobmoji@main/svg/emoji_u{c}.svg")
        stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(svg_bytes))
        pb = GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream, tile_sz, tile_sz, True, None)
        ok, png_bytes = pb.save_to_bufferv("png", [], [])
        if not ok:
            raise RuntimeError(f"Failed rasterizing blobmoji {c}")
        glyph = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
        canvas.paste(glyph, (i * (tile_sz + gap), 0), glyph)
    canvas.save(out, format="PNG")
    return out


def build_monochrome_noto_strip() -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "noto-emoji.png"
    ttf_url = "https://fonts.gstatic.com/s/notoemoji/v65/bMrnmSyK7YY-MEu6aWjPDs-ar6uWaGWuob_10jwvS-FGJCMY.ttf"
    raw = _get(ttf_url)
    font = ImageFont.truetype(io.BytesIO(raw), 34)
    chars = ["😀", "🚀", "🎉", "❤", "✨", "🍎"]
    tile_sz = 44
    gap = 8
    w = len(chars) * tile_sz + (len(chars) - 1) * gap
    canvas = Image.new("RGBA", (w, tile_sz), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    for i, ch in enumerate(chars):
        cx = i * (tile_sz + gap) + tile_sz // 2
        cy = tile_sz // 2
        draw.text((cx, cy), ch, font=font, fill=(140, 148, 166, 255), anchor="mm")
    canvas.save(out, format="PNG")
    return out


def verify_offline() -> bool:
    for pid in (*PACK_URLS.keys(), "blobmoji", "noto-emoji"):
        p = OUT_DIR / f"{pid}.png"
        if not p.is_file() or p.stat().st_size < 500:
            return False
    return True


def main() -> int:
    if "--force" not in sys.argv[1:] and verify_offline():
        print("Verified offline emoji preview strips (6)")
        return 0
    for pid, urls in PACK_URLS.items():
        p = build_strip(pid, urls)
        print(f"Built {p.name}")
    print(f"Built {build_blobmoji_strip().name}")
    print(f"Built {build_monochrome_noto_strip().name}")
    return 0 if verify_offline() else 1


if __name__ == "__main__":
    raise SystemExit(main())
