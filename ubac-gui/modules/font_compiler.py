"""Unified multi-language TrueType font compiler for Ubac with atomic update & rollback."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import logging
import os
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any, Callable

from errors import FontCompilationError


def _ft():
    """Lazy-import fontTools modules so Ubac cold startup stays fast and memory-light."""
    from fontTools.merge import Merger
    from fontTools.merge import Options as MergeOptions
    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.subset import Options, Subsetter
    from fontTools.ttLib import TTFont, newTable
    from fontTools.ttLib.scaleUpem import scale_upem
    from fontTools.varLib.instancer import instantiateVariableFont

    return {
        "Merger": Merger,
        "MergeOptions": MergeOptions,
        "Cu2QuPen": Cu2QuPen,
        "TTGlyphPen": TTGlyphPen,
        "Options": Options,
        "Subsetter": Subsetter,
        "TTFont": TTFont,
        "newTable": newTable,
        "scale_upem": scale_upem,
        "instantiateVariableFont": instantiateVariableFont,
    }

COMPILED_SANS_FAMILY = "Ubac Sans"
COMPILED_SERIF_FAMILY = "Ubac Serif"
COMPILED_MONO_FAMILY = "Ubac Mono"

TARGET_UPM = 2048
_MAX_TTF_GLYPHS = 62000

_DROP_TABLES = (
    "bsln",
    "trak",
    "MERG",
    "meta",
    "feat",
    "morx",
    "DSIG",
    "FFTM",
    "vhea",
    "vmtx",
    "PfEd",
    "SVG ",
    "CBDT",
    "CBLC",
    "sbix",
)


def _rng(*pairs: tuple[int, int]) -> tuple[int, ...]:
    out: list[int] = []
    for lo, hi in pairs:
        out.extend(range(lo, hi + 1))
    return tuple(out)


# Core Unicode ranges allocated per language when compiling unified Ubac fonts
_BASE_LATIN_AND_PUNCT: tuple[int, ...] = _rng(
    (0x0020, 0x024F),  # Basic Latin, Latin-1 Supplement, Latin Ext-A/B
    (0x2000, 0x20CF),  # General Punctuation, Zero-Width Joiners, Currency (EUR, PKR Rs, etc.)
    (0x2190, 0x22FF),  # Arrows & Common Math Operators
    (0x25A0, 0x27BF),  # Geometric Shapes & Dingbats (checkmarks, bullets)
)

_BASE_GREEK_CYRILLIC: tuple[int, ...] = _rng(
    (0x0370, 0x03FF),  # Greek
    (0x0400, 0x052F),  # Cyrillic
)

_MONO_TECH_UNICODES: tuple[int, ...] = _rng(
    (0x2500, 0x259F),  # Box Drawing & Block Elements
    (0x2800, 0x28FF),  # Braille Patterns
    (0xE0A0, 0xE0D4),  # Powerline Symbols
    (0xE5FA, 0xE6AC),  # Seti / Devicons subset
    (0xF000, 0xF2E0),  # FontAwesome subset in Nerd Fonts
    (0xF400, 0xF532),  # Octicons subset
)

_HONORIFIC_UNICODES: tuple[int, ...] = _rng(
    (0x0610, 0x0615),  # Arabic honorific signs (ﷺ/ؓ/ؑ/ؒ/ؐ)
    (0xFDF2, 0xFDFF),  # Allah, Akbar, Sallallahou Alayhe Wasallam (ﷺ), Basmala
)

_OPTICAL_METRICS_FLOOR: dict[str, int] = {
    "hhea_ascent": 2220,
    "hhea_descent": -720,
    "hhea_line_gap": 110,
    "win_ascent": 2400,
    "win_descent": 800,
    "space_adv": 550,
}

LANGUAGE_UNICODE_BLOCKS: dict[str, tuple[int, ...]] = {
    "en": _BASE_LATIN_AND_PUNCT,
    "vi": _rng((0x1E00, 0x1EFF), (0x0300, 0x036F)),
    "fr": _rng((0x00C0, 0x017F)),
    "de": _rng((0x00C0, 0x017F), (0x1E9E, 0x1E9E)),
    "es": _rng((0x00A1, 0x017F)),
    "tr": _rng((0x00C0, 0x015F)),
    "ur": _rng(
        (0x0600, 0x060F),
        (0x0616, 0x06FF),
        (0x0750, 0x077F),
        (0x08A0, 0x08FF),
        (0xFB50, 0xFDF1),
        (0xFE70, 0xFEFF),
        (0x200C, 0x200F),
    ),
    "ar": _rng(
        (0x0600, 0x060F),
        (0x0616, 0x06FF),
        (0x0750, 0x077F),
        (0x08A0, 0x08FF),
        (0xFB50, 0xFDF1),
        (0xFE70, 0xFEFF),
        (0x200C, 0x200F),
    ),
    "fa": _rng(
        (0x0600, 0x060F),
        (0x0616, 0x06FF),
        (0xFB50, 0xFDF1),
        (0xFE70, 0xFEFF),
        (0x200C, 0x200F),
    ),
    "hi": _rng((0x0900, 0x097F), (0xA8E0, 0xA8FF), (0x200C, 0x200D)),
    "mr": _rng((0x0900, 0x097F), (0xA8E0, 0xA8FF), (0x200C, 0x200D)),
    "ne": _rng((0x0900, 0x097F), (0x200C, 0x200D)),
    "bn": _rng((0x0980, 0x09FF), (0x200C, 0x200D)),
    "pa": _rng((0x0A00, 0x0A7F)),
    "gu": _rng((0x0A80, 0x0AFF)),
    "ta": _rng((0x0B80, 0x0BFF)),
    "te": _rng((0x0C00, 0x0C7F)),
    "kn": _rng((0x0C80, 0x0CFF)),
    "ml": _rng((0x0D00, 0x0D7F), (0x200C, 0x200D)),
    "th": _rng((0x0E00, 0x0E7F)),
    "he": _rng((0x0590, 0x05FF), (0xFB1D, 0xFB4F)),
    "el": _rng((0x0370, 0x03FF), (0x1F00, 0x1FFF)),
    "ru": _rng((0x0400, 0x052F)),
    "uk": _rng((0x0400, 0x052F)),
    "hy": _rng((0x0530, 0x058F), (0xFB13, 0xFB17)),
    "ka": _rng((0x10A0, 0x10FF), (0x1C90, 0x1CBF)),
    "ja": _rng((0x3000, 0x30FF), (0x31F0, 0x31FF), (0xFF00, 0xFFEF), (0x4E00, 0x51FF)),
    "ko": _rng((0x3130, 0x318F)),
    "zh-cn": _rng((0x3000, 0x303F), (0x3100, 0x312F), (0xFF00, 0xFFEF), (0x4E00, 0x51FF)),
    "zh-tw": _rng((0x3000, 0x303F), (0x3100, 0x312F), (0xFF00, 0xFFEF), (0x4E00, 0x51FF)),
    "zh-hk": _rng((0x3000, 0x303F), (0xFF00, 0xFFEF), (0x4E00, 0x51FF)),
}


@dataclass
class CompiledFontReport:
    compiled_dir: Path
    sans_regular: Path
    sans_bold: Path | None = None
    serif_regular: Path | None = None
    mono_regular: Path | None = None
    mono_bold: Path | None = None
    glyph_count: int = 0
    scripts_included: list[str] = field(default_factory=list)
    build_seconds: float = 0.0
    warnings: list[str] = field(default_factory=list)


def _quiet_fonttools_logging() -> None:
    for logger_name in ("fontTools", "fontTools.subset", "fontTools.merge", "fontTools.varLib"):
        logging.getLogger(logger_name).setLevel(logging.ERROR)


def _prefer_weight_sibling(fpath: Path, weight: int) -> Path:
    """Fix upstream fonts whose OS/2 weight or alphabetical sort causes Bold/Black to match Regular."""
    name = fpath.name
    low = name.lower()
    want_bold = weight >= 180
    if want_bold and "regular" in low:
        for tok in ("-Bold", "_Bold", "Bold"):
            cand = fpath.with_name(name.replace("-Regular", tok).replace("_Regular", tok).replace("Regular", tok))
            if cand.is_file() and cand.stat().st_size >= 256:
                return cand
    elif not want_bold:
        non_reg = (
            "-Black",
            "-ExtraBold",
            "-SemiBold",
            "-Bold",
            "-Heavy",
            "-Medium",
            "-Light",
            "-ExtraLight",
            "-Thin",
            "-Condensed",
            "_Bold",
            "Bold",
            "-black",
            "-bold",
        )
        for tok in non_reg:
            if tok in name:
                rep = "-Regular" if tok.startswith("-") else ("_Regular" if tok.startswith("_") else "Regular")
                cand = fpath.with_name(name.replace(tok, rep))
                if cand.is_file() and cand.stat().st_size >= 256:
                    return cand
    return fpath


def _norm_fc_match(family: str, weight: int = 80, local_paths: dict[str, Path] | None = None) -> tuple[Path | None, int, str]:
    """Resolve an installed outline font file via local lookup or Fontconfig `fc-match`."""
    if local_paths:
        direct = local_paths.get(family.lower())
        if direct and direct.is_file() and direct.stat().st_size >= 256:
            return _prefer_weight_sibling(direct, weight), 0, family

    fc_match = shutil.which("fc-match")
    if fc_match:
        queries = (
            [f"{family}:style=Regular:weight=80", f"{family}:style=Regular", f"{family}:weight={weight}"]
            if weight <= 100
            else [f"{family}:weight={weight}", f"{family}:style=Bold"]
        )
        for query in queries:
            try:
                out = subprocess.check_output(
                    [fc_match, "--format=%{file}|%{index}|%{family[0]}", query],
                    text=True,
                    timeout=4,
                ).strip()
                parts = out.split("|", 2)
                if len(parts) >= 2 and parts[0]:
                    fpath = Path(parts[0])
                    fidx = int(parts[1] or "0")
                    matched_fam = parts[2] if len(parts) > 2 else ""
                    if fpath.is_file() and fpath.stat().st_size >= 256:
                        if _font_family_matches(family, matched_fam) or query == queries[-1]:
                            picked = _prefer_weight_sibling(fpath, weight)
                            return picked, fidx if picked == fpath else 0, matched_fam
            except (subprocess.SubprocessError, ValueError, OSError):
                continue
    return None, 0, ""


def _font_family_matches(requested: str, matched: str) -> bool:
    r = requested.strip().lower()
    m = matched.strip().lower()
    if not r or not m:
        return False
    return r == m or r in m or m in r


def _resolve_chain_font(
    candidates: tuple[str, ...],
    weight: int = 80,
    strict_primary: bool = False,
    local_paths: dict[str, Path] | None = None,
) -> tuple[Path, int, str] | None:
    """Resolve first genuinely matching outline font file along a candidate fallback chain."""
    for idx, fam in enumerate(candidates):
        fpath, font_idx, matched_fam = _norm_fc_match(fam, weight=weight, local_paths=local_paths)
        if fpath is not None and _font_family_matches(fam, matched_fam):
            # Ignore bitmap-only color emoji binaries in outline merge chain
            if "emoji" in fpath.name.lower() or "coloremoji" in fpath.name.lower():
                continue
            return fpath, font_idx, matched_fam
        if idx == 0 and strict_primary:
            # Explicit user-selected custom family missing on disk must fail visibly
            break
    return None


def _sanitize_langsys_tables(font: Any) -> None:
    """Move ReqFeatureIndex into FeatureIndex and clear it so fontTools.merge handles all LangSys."""
    for tbl_tag in ("GSUB", "GPOS"):
        if tbl_tag not in font:
            continue
        tbl = getattr(font[tbl_tag], "table", None)
        slist = getattr(tbl, "ScriptList", None) if tbl else None
        if slist is None:
            continue
        for srec in getattr(slist, "ScriptRecord", ()):
            scr = getattr(srec, "Script", None)
            if scr is None:
                continue
            lang_objs = [
                lr.LangSys
                for lr in getattr(scr, "LangSysRecord", ())
                if getattr(lr, "LangSys", None) is not None
            ]
            if getattr(scr, "DefaultLangSys", None) is not None:
                lang_objs.append(scr.DefaultLangSys)
            for ls in lang_objs:
                req_idx = getattr(ls, "ReqFeatureIndex", 0xFFFF)
                if req_idx != 0xFFFF:
                    fidx = getattr(ls, "FeatureIndex", [])
                    if req_idx not in fidx:
                        fidx.append(req_idx)
                    ls.ReqFeatureIndex = 0xFFFF


def _open_ttfont(path: Path, font_idx: int) -> Any:
    ft = _ft()
    kwargs: dict[str, Any] = {}
    if path.suffix.lower() in (".ttc", ".otc"):
        kwargs["fontNumber"] = max(0, font_idx)
    return ft["TTFont"](str(path), **kwargs)


def _embolden_glyf_contours(font: Any, dx: float = 28.0, dy: float = 18.0) -> None:
    """Apply geometric outward stroke expansion on simple TrueType contours when Bold lacks a native face."""
    import math

    glyf = font["glyf"]
    hmtx = font["hmtx"]
    for gname in font.getGlyphOrder():
        glyph = glyf[gname]
        has_advance = gname in hmtx.metrics and hmtx[gname][0] > 0 and gname not in (".notdef", "space")
        if glyph.isComposite() or glyph.numberOfContours <= 0:
            if has_advance:
                adv, lsb = hmtx[gname]
                hmtx[gname] = (adv + int(round(dx * 1.15)), lsb)
            continue
        coords, end_pts, _flags = glyph.getCoordinates(glyf)
        if len(coords) < 3:
            continue
        start = 0
        new_pts = list(coords)
        for end in end_pts:
            n = end - start + 1
            if n >= 3:
                for i in range(n):
                    p_prev = coords[start + ((i - 1) % n)]
                    p_curr = coords[start + i]
                    p_next = coords[start + ((i + 1) % n)]
                    vx1, vy1 = p_curr[0] - p_prev[0], p_curr[1] - p_prev[1]
                    l1 = math.hypot(vx1, vy1)
                    vx2, vy2 = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
                    l2 = math.hypot(vx2, vy2)
                    n1 = (-vy1 / l1, vx1 / l1) if l1 > 1e-4 else (0.0, 0.0)
                    n2 = (-vy2 / l2, vx2 / l2) if l2 > 1e-4 else (0.0, 0.0)
                    nx, ny = n1[0] + n2[0], n1[1] + n2[1]
                    nl = math.hypot(nx, ny)
                    if nl > 1e-4:
                        nx /= nl
                        ny /= nl
                        dot = max(0.35, 0.5 * (n1[0] * nx + n1[1] * ny + n2[0] * nx + n2[1] * ny))
                        scale = min(1.75, 1.0 / dot)
                        new_pts[start + i] = (
                            int(round(p_curr[0] + nx * dx * scale)),
                            int(round(p_curr[1] + ny * dy * scale)),
                        )
            start = end + 1
        glyph.coordinates = type(coords)(new_pts)
        glyph.recalcBounds(glyf)
        if has_advance:
            adv, lsb = hmtx[gname]
            hmtx[gname] = (adv + int(round(dx * 1.15)), lsb)


def _needs_synthetic_embolden(font: Any, src_path: Path, had_fvar_wght: bool) -> bool:
    if had_fvar_wght:
        return False
    low = src_path.stem.lower()
    if any(tok in low for tok in ("bold", "heavy", "black", "semibold", "demibold", "extrabold")):
        return False
    if "OS/2" in font and int(getattr(font["OS/2"], "usWeightClass", 400) or 400) >= 600:
        return False
    return True


def _prepare_ttf_part(
    src_path: Path,
    font_idx: int,
    unicodes: tuple[int, ...],
    weight_val: float,
    cache_dir: Path,
    optical_scale: float | None = None,
    min_space_adv: int = 0,
    embolden_if_regular: bool = False,
) -> Path | None:
    """Subset, instantiate variable axes, convert CFF->glyf, normalize UPM=2048 & scale, and cache."""
    ft = _ft()
    TTFont = ft["TTFont"]
    newTable = ft["newTable"]
    st = src_path.stat()
    uc_sig = hashlib.sha256(
        f"{unicodes[0]}:{unicodes[-1]}:{len(unicodes)}:{sum(unicodes)}".encode("utf-8")
    ).hexdigest()[:12]
    opt_key = "auto" if optical_scale is None else f"{optical_scale:.3f}"
    part_key = hashlib.sha256(
        f"v4:{src_path}:{font_idx}:{st.st_mtime_ns}:{st.st_size}:{int(weight_val)}:{TARGET_UPM}:{opt_key}:{min_space_adv}:{int(embolden_if_regular)}:{uc_sig}".encode("utf-8")
    ).hexdigest()[:24]
    cached_path = cache_dir / f"{part_key}.ttf"
    if cached_path.is_file() and cached_path.stat().st_size >= 512:
        try:
            probe = TTFont(str(cached_path))
            probe.close()
            return cached_path
        except Exception:
            cached_path.unlink(missing_ok=True)

    font = _open_ttfont(src_path, font_idx)
    try:
        cmap = font.getBestCmap() or {}
        present = [u for u in unicodes if u in cmap]
        if not present:
            return None

        had_fvar_wght = "fvar" in font and any(a.axisTag == "wght" for a in font["fvar"].axes)
        should_embolden = embolden_if_regular and weight_val >= 650 and _needs_synthetic_embolden(font, src_path, had_fvar_wght)

        opts = ft["Options"]()
        opts.layout_features = ["*"]
        opts.notdef_outline = True
        opts.glyph_names = True
        opts.drop_tables += list(_DROP_TABLES)
        sub = ft["Subsetter"](opts)
        sub.populate(unicodes=present)
        sub.subset(font)

        if "fvar" in font:
            axes = {a.axisTag: a for a in font["fvar"].axes}
            pin: dict[str, float] = {}
            if "wght" in axes:
                lo, hi = axes["wght"].minValue, axes["wght"].maxValue
                pin["wght"] = max(lo, min(hi, weight_val))
            if "wdth" in axes:
                lo, hi = axes["wdth"].minValue, axes["wdth"].maxValue
                pin["wdth"] = max(lo, min(hi, 100.0))
            if "opsz" in axes:
                lo, hi = axes["opsz"].minValue, axes["opsz"].maxValue
                pin["opsz"] = max(lo, min(hi, 14.0))
            font = ft["instantiateVariableFont"](font, pin)

        for tag in _DROP_TABLES:
            if tag in font:
                del font[tag]

        if "CFF " in font or "CFF2" in font:
            glyph_order = font.getGlyphOrder()
            glyph_set = font.getGlyphSet()
            glyf = newTable("glyf")
            glyf.glyphs = {}
            for gname in glyph_order:
                pen = ft["TTGlyphPen"](glyph_set)
                c2q = ft["Cu2QuPen"](pen, max_err=1.0, reverse_direction=True)
                glyph_set[gname].draw(c2q)
                glyf.glyphs[gname] = pen.glyph()
            font["glyf"] = glyf
            font["loca"] = newTable("loca")
            maxp = font["maxp"]
            maxp.tableVersion = 0x00010000
            maxp.numGlyphs = len(glyph_order)
            maxp.maxZones = 1
            maxp.maxTwilightPoints = 0
            maxp.maxStorage = 0
            maxp.maxFunctionDefs = 0
            maxp.maxInstructionDefs = 0
            maxp.maxStackElements = 0
            maxp.maxSizeOfInstructions = 0
            for cff_tag in ("CFF ", "CFF2"):
                if cff_tag in font:
                    del font[cff_tag]
            font.sfntVersion = "\x00\x01\x00\x00"
            if "post" in font:
                font["post"].formatType = 2.0
                font["post"].extraNames = []
                font["post"].mapping = {}

        if "glyf" not in font:
            return None

        # Auto-detect tall calligraphic fonts (e.g. Noto Nastaliq Urdu asc_2048=3899) and scale down 20%
        eff_scale = optical_scale
        if eff_scale is None:
            upm_now = max(1, int(font["head"].unitsPerEm or TARGET_UPM))
            asc_2048 = (int(font["hhea"].ascent) * TARGET_UPM) / upm_now if "hhea" in font else 0.0
            eff_scale = 0.80 if asc_2048 > 2750.0 else 1.0

        scaled_upm = max(600, int(round(TARGET_UPM * eff_scale)))
        if font["head"].unitsPerEm != scaled_upm:
            ft["scale_upem"](font, scaled_upm)
        if abs(eff_scale - 1.0) > 0.005:
            font["head"].unitsPerEm = TARGET_UPM

        if should_embolden:
            _embolden_glyf_contours(font, dx=28.0, dy=18.0)

        if min_space_adv > 0 and "hmtx" in font:
            cmap_now = font.getBestCmap() or {}
            sp_gname = cmap_now.get(0x0020, "space" if "space" in font["hmtx"].metrics else None)
            if sp_gname and sp_gname in font["hmtx"].metrics:
                adv, lsb = font["hmtx"][sp_gname]
                if adv < min_space_adv:
                    font["hmtx"][sp_gname] = (min_space_adv, lsb)
            nbsp_gname = cmap_now.get(0x00A0)
            if nbsp_gname and nbsp_gname in font["hmtx"].metrics:
                adv, lsb = font["hmtx"][nbsp_gname]
                if adv < min_space_adv:
                    font["hmtx"][nbsp_gname] = (min_space_adv, lsb)

        _sanitize_langsys_tables(font)

        cache_dir.mkdir(parents=True, exist_ok=True)
        tmp_cached = cache_dir / f".tmp-{part_key}.ttf"
        font.save(str(tmp_cached))
        os.replace(tmp_cached, cached_path)
        return cached_path
    finally:
        font.close()


def _capture_base_metrics(base_part_path: Path) -> dict[str, Any]:
    """Capture crisp vertical UI metrics from the primary base font (e.g. SF Pro Display)."""
    TTFont = _ft()["TTFont"]
    out: dict[str, Any] = {}
    font = TTFont(str(base_part_path))
    try:
        if "hhea" in font:
            hhea = font["hhea"]
            out["hhea"] = (int(hhea.ascent), int(hhea.descent), int(hhea.lineGap))
        if "OS/2" in font:
            os2 = font["OS/2"]
            out["os2"] = (
                int(os2.sTypoAscender),
                int(os2.sTypoDescender),
                int(os2.sTypoLineGap),
                int(os2.usWinAscent),
                int(os2.usWinDescent),
                int(getattr(os2, "sxHeight", 0) or 0),
                int(getattr(os2, "sCapHeight", 0) or 0),
            )
    finally:
        font.close()
    return out


def _finalize_merged_font(
    merged: Any,
    family_name: str,
    subfamily: str,
    out_path: Path,
    base_metrics: dict[str, Any] | None = None,
    has_multiscript: bool = False,
) -> tuple[int, int]:
    """Set authoritative SFNT metadata, balanced multi-script UI metrics, Unicode ranges, and save."""
    TTFont = _ft()["TTFont"]
    is_bold = subfamily.lower() == "bold"
    ps_name = f"{family_name.replace(' ', '')}-{subfamily}"
    full_name = family_name if subfamily == "Regular" else f"{family_name} {subfamily}"

    # Balance UI compactness from SF Pro with generous breathing room for Arabic harakat, Nastaliq & Indic matras
    if base_metrics:
        if "hhea" in base_metrics and "hhea" in merged:
            asc, desc, lgap = base_metrics["hhea"]
            if has_multiscript:
                asc = max(asc, _OPTICAL_METRICS_FLOOR["hhea_ascent"])
                desc = min(desc, _OPTICAL_METRICS_FLOOR["hhea_descent"])
                lgap = max(lgap, _OPTICAL_METRICS_FLOOR["hhea_line_gap"])
            merged["hhea"].ascent = asc
            merged["hhea"].descent = desc
            merged["hhea"].lineGap = lgap
        if "os2" in base_metrics and "OS/2" in merged:
            ta, td, tl, wa, wd, xh, ch = base_metrics["os2"]
            if has_multiscript:
                ta = max(ta, _OPTICAL_METRICS_FLOOR["hhea_ascent"])
                td = min(td, _OPTICAL_METRICS_FLOOR["hhea_descent"])
                tl = max(tl, _OPTICAL_METRICS_FLOOR["hhea_line_gap"])
                wa = max(wa, _OPTICAL_METRICS_FLOOR["win_ascent"])
                wd = max(wd, _OPTICAL_METRICS_FLOOR["win_descent"])
            os2 = merged["OS/2"]
            os2.sTypoAscender = ta
            os2.sTypoDescender = td
            os2.sTypoLineGap = tl
            os2.usWinAscent = max(wa, ta)
            os2.usWinDescent = max(wd, abs(td))
            if xh and hasattr(os2, "sxHeight"):
                os2.sxHeight = xh
            if ch and hasattr(os2, "sCapHeight"):
                os2.sCapHeight = ch

    # Stamp monotonic fontRevision so caches notice updated Ubac builds cleanly
    rev_frac = (int(time.time()) % 999) / 1000.0
    merged["head"].fontRevision = 1.0 + rev_frac
    if is_bold:
        merged["head"].macStyle |= 1
    else:
        merged["head"].macStyle &= ~1

    if "OS/2" in merged:
        os2 = merged["OS/2"]
        os2.usWeightClass = 700 if is_bold else 400
        if is_bold:
            os2.fsSelection = (os2.fsSelection & ~0x41) | 0x20
        else:
            os2.fsSelection = (os2.fsSelection & ~0x21) | 0x40
        try:
            os2.recalcUnicodeRanges(merged)
        except Exception:
            pass

    nt = merged["name"]
    nt.names = []
    build_id = str(int(time.time()))
    for nid, val in (
        (1, family_name),
        (2, subfamily),
        (3, f"Ubac:{ps_name}:{build_id}"),
        (4, full_name),
        (5, "Version 1.000"),
        (6, ps_name),
        (16, family_name),
        (17, subfamily),
    ):
        nt.setName(val, nid, 3, 1, 0x0409)
        nt.setName(val, nid, 1, 0, 0)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_suffix(".ttf.tmp")
    merged.save(str(tmp_out))
    os.replace(tmp_out, out_path)

    # Read-back verification via TTFont + fc-query
    verify = TTFont(str(out_path))
    try:
        glyphs = int(verify["maxp"].numGlyphs)
        cmap_len = len(verify.getBestCmap() or {})
    finally:
        verify.close()

    if glyphs < 10 or cmap_len < 32:
        raise FontCompilationError(f"Compiled {out_path.name} failed glyph/cmap validation ({glyphs} glyphs, {cmap_len} chars)")

    fc_query = shutil.which("fc-query")
    if fc_query:
        res = subprocess.run(
            [fc_query, "--format=%{family[0]}", str(out_path)],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        detected = res.stdout.strip()
        if res.returncode != 0 or detected != family_name:
            raise FontCompilationError(
                f"Fontconfig validation failed for {out_path.name}: got {detected!r} instead of {family_name!r}"
            )
    return glyphs, cmap_len


def compute_build_sig(
    base_sans_candidates: tuple[str, ...],
    base_serif_candidates: tuple[str, ...],
    base_mono_candidates: tuple[str, ...],
    language_layers_sans: list[tuple[str, tuple[str, ...]]],
    language_layers_serif: list[tuple[str, tuple[str, ...]]],
    language_layers_mono: list[tuple[str, tuple[str, ...]]],
    local_paths: dict[str, Path] | None = None,
) -> str:
    lmap = {k.lower(): v for k, v in (local_paths or {}).items()}
    sig_payload = repr(
        (
            "compiler_v4",
            base_sans_candidates,
            base_serif_candidates,
            base_mono_candidates,
            language_layers_sans,
            language_layers_serif,
            language_layers_mono,
            sorted(
                (k, str(v), v.stat().st_mtime_ns if v.is_file() else 0)
                for k, v in lmap.items()
            ),
        )
    ).encode("utf-8")
    return hashlib.sha256(sig_payload).hexdigest()[:24]


class UnifiedFontCompiler:
    """Compiles user base fonts and multi-language selections into unified Ubac TTFs."""

    def __init__(
        self,
        compiled_dir: Path,
        cache_dir: Path,
        failure_injector: Callable[[str], None] | None = None,
    ) -> None:
        self.compiled_dir = compiled_dir
        self.cache_dir = cache_dir
        self._failure_injector = failure_injector
        _quiet_fonttools_logging()

    def _compile_family_variant(
        self,
        out_path: Path,
        family_name: str,
        subfamily: str,
        base_candidates: tuple[str, ...],
        extra_mono_glyphs: bool,
        language_layers: list[tuple[str, tuple[str, ...]]],
        strict_custom: bool,
        local_paths: dict[str, Path],
        staging_parts_dir: Path,
        fallback_script_parts: dict[str, Path] | None = None,
    ) -> tuple[int, list[str], dict[str, Path]]:
        fc_weight = 200 if subfamily.lower() == "bold" else 80
        inst_weight = 700.0 if subfamily.lower() == "bold" else 400.0

        base_resolved = _resolve_chain_font(
            base_candidates,
            weight=fc_weight,
            strict_primary=strict_custom,
            local_paths=local_paths,
        )
        if base_resolved is None:
            raise FontCompilationError(
                f"Base font family '{base_candidates[0]}' could not be found or is unreadable"
            )

        claimed: set[int] = set()
        base_codepoints: list[int] = list(_BASE_LATIN_AND_PUNCT)
        custom_lang_codes = {code for code, _ in language_layers}
        if "el" not in custom_lang_codes and "ru" not in custom_lang_codes and "uk" not in custom_lang_codes:
            base_codepoints.extend(_BASE_GREEK_CYRILLIC)
        if extra_mono_glyphs:
            base_codepoints.extend(_MONO_TECH_UNICODES)

        part_paths: list[str] = []
        included_scripts: list[str] = ["en"]
        built_script_parts: dict[str, Path] = {}
        total_glyph_budget = 0

        ft = _ft()
        TTFont = ft["TTFont"]
        sp_floor = 0 if extra_mono_glyphs else _OPTICAL_METRICS_FLOOR["space_adv"]
        base_part = _prepare_ttf_part(
            base_resolved[0],
            base_resolved[1],
            tuple(dict.fromkeys(base_codepoints)),
            inst_weight,
            self.cache_dir,
            optical_scale=1.0,
            min_space_adv=sp_floor,
            embolden_if_regular=(subfamily.lower() == "bold"),
        )
        if base_part is None:
            # Base font might be specialized or symbol-only; fall back cleanly to its existing cmap
            src_probe = _open_ttfont(base_resolved[0], base_resolved[1])
            try:
                raw_ucs = sorted((src_probe.getBestCmap() or {}).keys())[:2048]
            finally:
                src_probe.close()
            if not raw_ucs:
                raise FontCompilationError(f"Font file '{base_resolved[0]}' has no readable character map")
            base_part = _prepare_ttf_part(
                base_resolved[0],
                base_resolved[1],
                tuple(raw_ucs),
                inst_weight,
                self.cache_dir,
                optical_scale=1.0,
                min_space_adv=sp_floor,
                embolden_if_regular=(subfamily.lower() == "bold"),
            )
            if base_part is None:
                raise FontCompilationError(f"Unable to convert base font '{base_resolved[0]}' into TTF")

        part_paths.append(str(base_part))
        probe_base = TTFont(str(base_part))
        try:
            claimed.update((probe_base.getBestCmap() or {}).keys())
            total_glyph_budget += int(probe_base["maxp"].numGlyphs)
        finally:
            probe_base.close()

        # Compact inline Arabic/Urdu honorifics (ﷺ/ؓ/ؑ/ؒ/ؐ) before tall calligraphic Arabic/Urdu layers
        if custom_lang_codes & {"ur", "ar", "fa"}:
            hon_resolved = _resolve_chain_font(
                ("Noto Naskh Arabic", "Noto Sans Arabic", "SF Arabic"),
                weight=fc_weight,
                strict_primary=False,
                local_paths=local_paths,
            )
            if hon_resolved is not None:
                hon_part = _prepare_ttf_part(
                    hon_resolved[0],
                    hon_resolved[1],
                    _HONORIFIC_UNICODES,
                    inst_weight,
                    self.cache_dir,
                    optical_scale=0.90,
                    embolden_if_regular=(subfamily.lower() == "bold"),
                )
                if hon_part is not None:
                    h_font = TTFont(str(hon_part))
                    try:
                        h_glyphs = int(h_font["maxp"].numGlyphs)
                        if total_glyph_budget + h_glyphs < _MAX_TTF_GLYPHS:
                            total_glyph_budget += h_glyphs
                            claimed.update((h_font.getBestCmap() or {}).keys())
                            part_paths.append(str(hon_part))
                    finally:
                        h_font.close()

        for lang_code, lang_candidates in language_layers:
            block = LANGUAGE_UNICODE_BLOCKS.get(lang_code, ())
            if not block:
                continue
            needed = tuple(cp for cp in block if cp not in claimed)
            if not needed:
                continue

            # If primary requested font explicitly missing & no fallback specified, surface clear error
            resolved = _resolve_chain_font(
                lang_candidates,
                weight=fc_weight,
                strict_primary=(len(lang_candidates) == 1),
                local_paths=local_paths,
            )
            if resolved is None:
                if len(lang_candidates) == 1:
                    raise FontCompilationError(
                        f"Selected font '{lang_candidates[0]}' for language '{lang_code}' was not found or is invalid"
                    )
                continue

            # Reuse pre-built Regular part only for huge CJK TTC packs (>4MB), so Bold Urdu/Indic/Arabic compile natively
            reused_part = fallback_script_parts.get(lang_code) if fallback_script_parts else None
            if (
                reused_part is not None
                and reused_part.is_file()
                and (resolved[0].suffix.lower() in (".ttc", ".otc") or resolved[0].stat().st_size > 4_000_000)
            ):
                part = reused_part
            else:
                part = _prepare_ttf_part(
                    resolved[0],
                    resolved[1],
                    needed,
                    inst_weight,
                    self.cache_dir,
                    optical_scale=None,
                    embolden_if_regular=(subfamily.lower() == "bold"),
                )
            if part is None:
                continue

            p_font = TTFont(str(part))
            try:
                part_glyphs = int(p_font["maxp"].numGlyphs)
                if total_glyph_budget + part_glyphs >= _MAX_TTF_GLYPHS:
                    continue
                total_glyph_budget += part_glyphs
                claimed.update((p_font.getBestCmap() or {}).keys())
            finally:
                p_font.close()

            built_script_parts[lang_code] = part
            part_paths.append(str(part))
            included_scripts.append(lang_code)

        if self._failure_injector is not None:
            self._failure_injector(f"{family_name}:{subfamily}")

        base_metrics = _capture_base_metrics(base_part)

        try:
            if len(part_paths) == 1:
                merged = TTFont(part_paths[0])
            else:
                try:
                    merged = ft["Merger"]().merge(part_paths)
                except AssertionError:
                    # Incompatible GPOS subtable across mixed fonts; retry keeping GSUB script shaping
                    merged = ft["Merger"](options=ft["MergeOptions"](drop_tables=["GPOS"])).merge(part_paths)
        except Exception as exc:
            raise FontCompilationError(
                f"Failed merging {len(part_paths)} font layers into {family_name} ({subfamily}): {exc or type(exc).__name__}"
            ) from exc

        try:
            glyphs, _cmap_len = _finalize_merged_font(
                merged,
                family_name,
                subfamily,
                out_path,
                base_metrics=base_metrics,
                has_multiscript=(len(included_scripts) > 1),
            )
        finally:
            merged.close()

        return glyphs, included_scripts, built_script_parts

    def compile_and_install(
        self,
        base_sans_candidates: tuple[str, ...],
        base_serif_candidates: tuple[str, ...],
        base_mono_candidates: tuple[str, ...],
        language_layers_sans: list[tuple[str, tuple[str, ...]]],
        language_layers_serif: list[tuple[str, tuple[str, ...]]],
        language_layers_mono: list[tuple[str, tuple[str, ...]]],
        local_paths: dict[str, Path] | None = None,
        on_progress: Callable[[str], None] | None = None,
        skip_fc_match_check: bool = False,
    ) -> CompiledFontReport:
        """Compile Ubac Sans/Serif/Mono in staging and atomically replace existing compiled fonts."""
        t0 = time.perf_counter()
        lmap = {k.lower(): v for k, v in (local_paths or {}).items()}
        build_sig = compute_build_sig(
            base_sans_candidates,
            base_serif_candidates,
            base_mono_candidates,
            language_layers_sans,
            language_layers_serif,
            language_layers_mono,
            local_paths=lmap,
        )
        sig_file = self.compiled_dir / ".build_sig"
        existing_sans = self.compiled_dir / "UbacSans-Regular.ttf"
        if (
            self._failure_injector is None
            and sig_file.is_file()
            and existing_sans.is_file()
            and sig_file.read_text(encoding="utf-8").strip().startswith(build_sig)
        ):
            try:
                v_font = _ft()["TTFont"](str(existing_sans))
                gcount = int(v_font["maxp"].numGlyphs)
                v_font.close()
                if gcount >= 10:
                    meta_parts = sig_file.read_text(encoding="utf-8").strip().split("|")
                    scripts_cached = meta_parts[1].split(",") if len(meta_parts) > 1 and meta_parts[1] else ["en"]
                    return CompiledFontReport(
                        compiled_dir=self.compiled_dir,
                        sans_regular=existing_sans,
                        sans_bold=(self.compiled_dir / "UbacSans-Bold.ttf") if (self.compiled_dir / "UbacSans-Bold.ttf").is_file() else None,
                        serif_regular=(self.compiled_dir / "UbacSerif-Regular.ttf") if (self.compiled_dir / "UbacSerif-Regular.ttf").is_file() else None,
                        mono_regular=(self.compiled_dir / "UbacMono-Regular.ttf") if (self.compiled_dir / "UbacMono-Regular.ttf").is_file() else None,
                        mono_bold=(self.compiled_dir / "UbacMono-Bold.ttf") if (self.compiled_dir / "UbacMono-Bold.ttf").is_file() else None,
                        glyph_count=gcount,
                        scripts_included=scripts_cached,
                        build_seconds=round(time.perf_counter() - t0, 3),
                        warnings=[],
                    )
            except Exception:
                pass

        parent = self.compiled_dir.parent
        parent.mkdir(parents=True, exist_ok=True)
        staging = parent / ".ubac-compiled-staging"
        prev_backup = parent / ".ubac-compiled-prev"

        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True, exist_ok=True)

        warnings: list[str] = []
        try:
            if on_progress:
                on_progress("Compiling Ubac Sans (Regular)...")
            sans_reg_out = staging / "UbacSans-Regular.ttf"
            glyph_count, scripts, reg_script_parts = self._compile_family_variant(
                out_path=sans_reg_out,
                family_name=COMPILED_SANS_FAMILY,
                subfamily="Regular",
                base_candidates=base_sans_candidates,
                extra_mono_glyphs=False,
                language_layers=language_layers_sans,
                strict_custom=(len(base_sans_candidates) == 1),
                local_paths=lmap,
                staging_parts_dir=staging,
            )

            sans_bold_out: Path | None = staging / "UbacSans-Bold.ttf"
            try:
                if on_progress:
                    on_progress("Compiling Ubac Sans (Bold)...")
                self._compile_family_variant(
                    out_path=sans_bold_out,
                    family_name=COMPILED_SANS_FAMILY,
                    subfamily="Bold",
                    base_candidates=base_sans_candidates,
                    extra_mono_glyphs=False,
                    language_layers=language_layers_sans,
                    strict_custom=False,
                    local_paths=lmap,
                    staging_parts_dir=staging,
                    fallback_script_parts=reg_script_parts,
                )
            except Exception as bold_exc:
                sans_bold_out = None
                warnings.append(f"Bold weight skipped ({bold_exc})")

            if on_progress:
                on_progress("Compiling Ubac Mono & Serif...")
            serif_out: Path | None = staging / "UbacSerif-Regular.ttf"
            try:
                self._compile_family_variant(
                    out_path=serif_out,
                    family_name=COMPILED_SERIF_FAMILY,
                    subfamily="Regular",
                    base_candidates=base_serif_candidates,
                    extra_mono_glyphs=False,
                    language_layers=language_layers_serif,
                    strict_custom=False,
                    local_paths=lmap,
                    staging_parts_dir=staging,
                )
            except Exception as serif_exc:
                serif_out = None
                warnings.append(f"Serif build skipped ({serif_exc})")

            mono_reg_out: Path | None = staging / "UbacMono-Regular.ttf"
            try:
                self._compile_family_variant(
                    out_path=mono_reg_out,
                    family_name=COMPILED_MONO_FAMILY,
                    subfamily="Regular",
                    base_candidates=base_mono_candidates,
                    extra_mono_glyphs=True,
                    language_layers=language_layers_mono,
                    strict_custom=False,
                    local_paths=lmap,
                    staging_parts_dir=staging,
                )
            except Exception as mono_exc:
                mono_reg_out = None
                warnings.append(f"Mono build skipped ({mono_exc})")

            mono_bold_out: Path | None = staging / "UbacMono-Bold.ttf"
            if mono_reg_out is not None:
                try:
                    self._compile_family_variant(
                        out_path=mono_bold_out,
                        family_name=COMPILED_MONO_FAMILY,
                        subfamily="Bold",
                        base_candidates=base_mono_candidates,
                        extra_mono_glyphs=True,
                        language_layers=language_layers_mono,
                        strict_custom=False,
                        local_paths=lmap,
                        staging_parts_dir=staging,
                    )
                except Exception:
                    mono_bold_out = None
            else:
                mono_bold_out = None

            if self._failure_injector is not None:
                self._failure_injector("post-stage-swap")

            # Atomic in-place file replacement keeping compiled_dir inode & permissions intact
            # so active desktop Fontconfig/AppArmor handles never encounter missing directory inodes.
            shutil.rmtree(prev_backup, ignore_errors=True)
            had_previous = self.compiled_dir.exists()
            if had_previous:
                shutil.copytree(self.compiled_dir, prev_backup)

            self.compiled_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(self.compiled_dir, 0o755)
            try:
                staged_names = {p.name for p in staging.glob("*.ttf")}
                for old_ttf in self.compiled_dir.glob("*.ttf"):
                    if old_ttf.name not in staged_names:
                        old_ttf.unlink(missing_ok=True)
                for src_ttf in staging.glob("*.ttf"):
                    dst_ttf = self.compiled_dir / src_ttf.name
                    tmp_dst = self.compiled_dir / f".in-{src_ttf.name}"
                    shutil.copyfile(src_ttf, tmp_dst)
                    os.chmod(tmp_dst, 0o644)
                    os.utime(tmp_dst, None)
                    os.replace(tmp_dst, dst_ttf)
                os.utime(self.compiled_dir, None)
                shutil.rmtree(staging, ignore_errors=True)

                fc_cache = shutil.which("fc-cache")
                if fc_cache:
                    subprocess.run(
                        [fc_cache, "-f", str(self.compiled_dir)],
                        check=True,
                        capture_output=True,
                        timeout=20,
                    )
                fc_match = shutil.which("fc-match")
                if fc_match and not skip_fc_match_check:
                    resolved_check = subprocess.check_output(
                        [fc_match, "--format=%{family[0]}", COMPILED_SANS_FAMILY],
                        text=True,
                        timeout=4,
                    ).strip()
                    if resolved_check != COMPILED_SANS_FAMILY:
                        raise FontCompilationError(
                            f"Fontconfig did not activate compiled '{COMPILED_SANS_FAMILY}' (got {resolved_check!r})"
                        )
            except Exception as swap_exc:
                # Deterministic rollback to previous compiled Ubac font
                if had_previous and prev_backup.is_dir():
                    for old_ttf in self.compiled_dir.glob("*.ttf"):
                        old_ttf.unlink(missing_ok=True)
                    for prev_file in prev_backup.iterdir():
                        if prev_file.is_file():
                            dst = self.compiled_dir / prev_file.name
                            shutil.copyfile(prev_file, dst)
                            os.chmod(dst, 0o644)
                            os.utime(dst, None)
                    os.utime(self.compiled_dir, None)
                else:
                    shutil.rmtree(self.compiled_dir, ignore_errors=True)
                fc_bin = shutil.which("fc-cache")
                if fc_bin and self.compiled_dir.is_dir():
                    subprocess.run(
                        [fc_bin, "-f", str(self.compiled_dir)],
                        check=False,
                        capture_output=True,
                        timeout=15,
                    )
                if isinstance(swap_exc, FontCompilationError):
                    raise
                raise FontCompilationError(
                    str(swap_exc),
                    rolled_back_to_previous=had_previous,
                ) from swap_exc

            shutil.rmtree(prev_backup, ignore_errors=True)
            final_sans_reg = self.compiled_dir / "UbacSans-Regular.ttf"
            (self.compiled_dir / ".build_sig").write_text(
                f"{build_sig}|{','.join(scripts)}",
                encoding="utf-8",
            )
            final_sans_bold = (self.compiled_dir / "UbacSans-Bold.ttf") if sans_bold_out else None
            final_serif = (self.compiled_dir / "UbacSerif-Regular.ttf") if serif_out else None
            final_mono_reg = (self.compiled_dir / "UbacMono-Regular.ttf") if mono_reg_out else None
            final_mono_bold = (self.compiled_dir / "UbacMono-Bold.ttf") if mono_bold_out else None

            return CompiledFontReport(
                compiled_dir=self.compiled_dir,
                sans_regular=final_sans_reg,
                sans_bold=final_sans_bold if final_sans_bold and final_sans_bold.is_file() else None,
                serif_regular=final_serif if final_serif and final_serif.is_file() else None,
                mono_regular=final_mono_reg if final_mono_reg and final_mono_reg.is_file() else None,
                mono_bold=final_mono_bold if final_mono_bold and final_mono_bold.is_file() else None,
                glyph_count=glyph_count,
                scripts_included=scripts,
                build_seconds=round(time.perf_counter() - t0, 2),
                warnings=warnings,
            )

        except FontCompilationError:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        except Exception as exc:
            shutil.rmtree(staging, ignore_errors=True)
            raise FontCompilationError(
                str(exc),
                rolled_back_to_previous=self.compiled_dir.exists(),
            ) from exc
