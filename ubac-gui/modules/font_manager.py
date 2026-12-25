"""System-wide GNOME, Fontconfig, Multi-Language, Custom File, Browser, and Open-Source Font Engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
import zipfile

from errors import FontCompilationError, InvalidFontError
from modules.backup import BackupManager, RestorePoint
from modules.font_compiler import (
    COMPILED_MONO_FAMILY,
    COMPILED_SANS_FAMILY,
    COMPILED_SERIF_FAMILY,
    CompiledFontReport,
    UnifiedFontCompiler,
    compute_build_sig,
)
from prefs import (
    get_ubac_cache_dir,
    get_ubac_config_dir,
    get_ubac_data_dir,
    get_xdg_config_home,
    get_xdg_data_home,
    resolve_assets_root,
)
from system.gsettings_ctl import (
    SCHEMA_INTERFACE,
    SCHEMA_WM_PREFS,
    GSettingsController,
    WriteResult,
)

SCHEMA_INTERFACE_FONT_KEYS = (
    "font-name",
    "document-font-name",
    "monospace-font-name",
    "font-antialiasing",
    "font-hinting",
    "text-scaling-factor",
)

SUPPORTED_FONT_EXTENSIONS = {".ttf", ".otf", ".ttc", ".woff2"}
_FONT_MAGIC_PREFIXES = (
    b"\x00\x01\x00\x00",
    b"OTTO",
    b"true",
    b"typ1",
    b"ttcf",
    b"wOF2",
    b"wOFF",
)

FONT_ANTIALIASING_OPTIONS = ("rgba", "grayscale", "none")
FONT_HINTING_OPTIONS = ("slight", "medium", "full", "none")

FONTSOURCE_INDEX_URL = "https://api.fontsource.org/v1/fonts"
FONTSOURCE_DETAIL_URL = "https://api.fontsource.org/v1/fonts/{font_id}"
GOOGLE_FONTS_DOWNLOAD_LIST_URL = "https://fonts.google.com/download/list?family={family}"
_HTTP_HEADERS = {
    "User-Agent": "Ubac/1.0 (+https://github.com/uzairshahidgithub/Ubac)",
    "Accept": "application/json",
}
_OPEN_CATALOG_TTL_S = 86400


@dataclass(frozen=True)
class LanguageProfile:
    code: str
    name: str
    fc_lang: str
    chrome_script: str
    firefox_group: str
    fontsource_subset: str
    sample_text: str


LANGUAGE_CATALOG: tuple[LanguageProfile, ...] = (
    LanguageProfile("en", "English & Latin", "en", "Zyyy", "x-western", "latin", "The quick brown fox jumps over 0123456789"),
    LanguageProfile("ur", "Urdu (Nastaliq)", "ur", "Arab", "ar", "arabic", "اُردو زبان میں خوبصورت نظام فونٹ ۱۲۳"),
    LanguageProfile("ar", "Arabic", "ar", "Arab", "ar", "arabic", "صِف خَلقَ خَودٍ كَمِثلِ الشَّمسِ ١٢٣"),
    LanguageProfile("fa", "Persian (Farsi)", "fa", "Arab", "ar", "arabic", "نمایش زیبای حروف فارسی در سیستم ۱۲۳"),
    LanguageProfile("hi", "Hindi, Marathi & Nepali", "hi", "Deva", "x-devanagari", "devanagari", "सभी मनुष्यों को गौरव और अधिकार प्राप्त हैं १२३"),
    LanguageProfile("bn", "Bengali", "bn", "Beng", "x-bengali", "bengali", "আমার সোনার বাংলা আমি তোমায় ভালোবাসি ১২৩"),
    LanguageProfile("pa", "Punjabi (Gurmukhi)", "pa", "Guru", "x-guru", "gurmukhi", "ਸਤਿ ਸ੍ਰੀ ਅਕਾਲ ਪੰਜਾਬੀ ਗੁਰਮੁਖੀ ਫੌਂਟ ੧੨੩"),
    LanguageProfile("gu", "Gujarati", "gu", "Gujr", "x-gujr", "gujarati", "ગુજરાતી ભાષાનું સુંદર ફોન્ટ પ્રદર્શન ૧૨૩"),
    LanguageProfile("ta", "Tamil", "ta", "Taml", "x-tamil", "tamil", "யாதும் ஊரே யாவரும் கேளிர் 123"),
    LanguageProfile("te", "Telugu", "te", "Telu", "x-telu", "telugu", "దేశ భాషలందు తెలుగు లెస్స 123"),
    LanguageProfile("kn", "Kannada", "kn", "Knda", "x-knda", "kannada", "ಕನ್ನಡ ಸುಂದರ ಲಿಪಿ ಪರೀಕ್ಷೆ ೧೨೩"),
    LanguageProfile("ml", "Malayalam", "ml", "Mlym", "x-mlym", "malayalam", "മലയാളം മനോഹരമായ അക്ഷരങ്ങൾ 123"),
    LanguageProfile("zh-cn", "Simplified Chinese", "zh-cn", "Hans", "zh-CN", "chinese-simplified", "敏捷的棕色狐狸跃过懒狗 123"),
    LanguageProfile("zh-tw", "Traditional Chinese (Taiwan)", "zh-tw", "Hant", "zh-TW", "chinese-traditional", "敏捷的棕色狐狸躍過懶狗 123"),
    LanguageProfile("zh-hk", "Traditional Chinese (Hong Kong)", "zh-hk", "Hant", "zh-HK", "chinese-hongkong", "香港繁體中文系統字型預覽 123"),
    LanguageProfile("ja", "Japanese", "ja", "Jpan", "ja", "japanese", "いろはにほへと 日本語の美しい書体 123"),
    LanguageProfile("ko", "Korean", "ko", "Hang", "ko", "korean", "다람쥐 헌 쳇바퀴에 타고파 123"),
    LanguageProfile("th", "Thai", "th", "Thai", "th", "thai", "เป็นมนุษย์สุดประเสริฐเลิศคุณค่า ๑๒๓"),
    LanguageProfile("he", "Hebrew", "he", "Hebr", "he", "hebrew", "דג סקרן שט בים מאוכזב 123"),
    LanguageProfile("el", "Greek", "el", "Grek", "el", "greek", "Ταχίστη αλώπηξ βαφής ψημένη γη 123"),
    LanguageProfile("ru", "Russian & Ukrainian (Cyrillic)", "ru", "Cyrl", "x-cyrillic", "cyrillic", "Съешь ещё этих мягких французских булок 123"),
    LanguageProfile("hy", "Armenian", "hy", "Armn", "x-armn", "armenian", "Հայերեն գեղեցիկ համակարգային տառատեսակ 123"),
    LanguageProfile("ka", "Georgian", "ka", "Geor", "x-geor", "georgian", "ქართული სისტემური შრიფტის ნიმუში 123"),
    LanguageProfile("fr", "French", "fr", "Latn", "x-western", "latin-ext", "Portez ce vieux whisky au juge blond 123"),
    LanguageProfile("es", "Spanish", "es", "Latn", "x-western", "latin-ext", "El veloz murciélago hindú comía feliz 123"),
    LanguageProfile("de", "German", "de", "Latn", "x-western", "latin-ext", "Zwölf Boxkämpfer jagen Viktor quer 123"),
    LanguageProfile("vi", "Vietnamese", "vi", "Latn", "x-western", "vietnamese", "Tiếng Việt rực rỡ sắc màu 123"),
    LanguageProfile("tr", "Turkish", "tr", "Latn", "x-western", "latin-ext", "Pijamalı hasta yağız şoföre çabucak güvendi"),
)

LANGUAGE_BY_CODE: dict[str, LanguageProfile] = {lp.code: lp for lp in LANGUAGE_CATALOG}

# Canonical 25-Entry Ubac macOS Font & Emoji Default Stack + Safe Linux Fallback Chains
UBAC_INTERFACE_CHAIN: tuple[str, ...] = ("SF Pro Display", "SF Pro", "Ubuntu Sans", "Inter")
UBAC_SERIF_CHAIN: tuple[str, ...] = ("New York", "Source Serif 4", "DejaVu Serif", "Liberation Serif", "Noto Serif", "New York Extra Large")
UBAC_MONO_CHAIN: tuple[str, ...] = ("SF Mono", "JetBrainsMono Nerd Font", "JetBrains Mono", "Ubuntu Sans Mono")
UBAC_EMOJI_CHAIN: tuple[str, ...] = ("Apple Color Emoji", "Noto Color Emoji")

UBAC_DEFAULT_LANGUAGE_FALLBACKS: dict[str, tuple[str, ...]] = {
    "en": ("SF Pro Display", "SF Pro", "Ubuntu Sans"),
    "ur": ("Noto Nastaliq Urdu", "SF Arabic", "Geeza Pro", "Noto Sans Arabic"),
    "ar": ("SF Arabic", "Geeza Pro", "Noto Naskh Arabic", "Noto Sans Arabic"),
    "fa": ("SF Arabic", "Geeza Pro", "Noto Naskh Arabic", "Noto Sans Arabic"),
    "hi": ("Kohinoor Devanagari", "Noto Sans Devanagari"),
    "mr": ("Kohinoor Devanagari", "Noto Sans Devanagari"),
    "ne": ("Kohinoor Devanagari", "Noto Sans Devanagari"),
    "bn": ("Kohinoor Bangla", "Noto Sans Bengali"),
    "pa": ("Mukta Mahee", "Noto Sans Gurmukhi"),
    "gu": ("Kohinoor Gujarati", "Noto Sans Gujarati"),
    "ta": ("Tamil Sangam MN", "Noto Sans Tamil"),
    "te": ("Kohinoor Telugu", "Noto Sans Telugu"),
    "kn": ("Kannada Sangam MN", "Noto Sans Kannada"),
    "ml": ("Malayalam Sangam MN", "Noto Sans Malayalam"),
    "zh-cn": ("PingFang SC", "Noto Sans CJK SC"),
    "zh-tw": ("PingFang TC", "Noto Sans CJK TC"),
    "zh-hk": ("PingFang HK", "Noto Sans CJK HK"),
    "ja": ("Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans CJK JP"),
    "ko": ("Apple SD Gothic Neo", "Noto Sans CJK KR"),
    "th": ("Thonburi", "Noto Sans Thai"),
    "he": ("SF Hebrew", "Arial Hebrew", "Noto Sans Hebrew"),
    "el": ("SF Pro Display", "SF Pro", "Noto Sans"),
    "ru": ("SF Pro Display", "SF Pro", "Noto Sans"),
    "uk": ("SF Pro Display", "SF Pro", "Noto Sans"),
    "hy": ("SF Armenian", "Noto Sans Armenian"),
    "ka": ("SF Georgian", "Noto Sans Georgian"),
}


@dataclass(frozen=True)
class EmojiPackEntry:
    id: str
    family: str
    license: str
    source_kind: str  # "github-release" or "fontsource"
    repo_or_id: str
    asset_pattern: str
    description: str
    sample_emojis: str = "😀 🚀 🎉 ❤️ ✨ 🍎 🇵🇰"


EMOJI_PACK_CATALOG: tuple[EmojiPackEntry, ...] = (
    EmojiPackEntry(
        id="apple-color-emoji",
        family="Apple Color Emoji",
        license="Apple-Compat / MIT Linux Build",
        source_kind="github-release",
        repo_or_id="samuelngs/apple-emoji-ttf",
        asset_pattern="AppleColorEmoji-Linux.ttf",
        description="Authentic macOS 26 Apple Color Emoji Linux TTF release",
        sample_emojis="🍏 😃 🎉 🚀 ✨ 💬 ❤️",
    ),
    EmojiPackEntry(
        id="noto-color-emoji",
        family="Noto Color Emoji",
        license="Apache-2.0 / OFL-1.1",
        source_kind="fontsource",
        repo_or_id="noto-color-emoji",
        asset_pattern="ttf",
        description="Google open-source full-color Unicode emoji set",
    ),
    EmojiPackEntry(
        id="twemoji-color",
        family="Twitter Color Emoji",
        license="CC-BY-4.0 / MIT",
        source_kind="github-release",
        repo_or_id="13rac1/twemoji-color-font",
        asset_pattern="TwitterColorEmoji-SVGinOT-1",
        description="Crisp flat vector Twemoji SVG-in-OpenType color font",
    ),
    EmojiPackEntry(
        id="openmoji-color",
        family="OpenMoji",
        license="CC-BY-SA-4.0",
        source_kind="github-release",
        repo_or_id="hfg-gmuend/openmoji",
        asset_pattern="openmoji-font.zip",
        description="Open-source designer-crafted OpenMoji glyph font",
    ),
    EmojiPackEntry(
        id="blobmoji",
        family="Blobmoji",
        license="Apache-2.0",
        source_kind="github-release",
        repo_or_id="C1710/blobmoji",
        asset_pattern="Blobmoji.ttf",
        description="Expressive classic blob-style color emoji font",
    ),
    EmojiPackEntry(
        id="noto-emoji",
        family="Noto Emoji",
        license="OFL-1.1",
        source_kind="fontsource",
        repo_or_id="noto-emoji",
        asset_pattern="ttf",
        description="Minimalist monochrome outlines emoji font",
    ),
)


@dataclass
class LanguageFontRule:
    """Per-language font assignment (empty string = follow System Default)."""

    lang_code: str
    sans_family: str = ""
    serif_family: str = ""
    mono_family: str = ""

    def is_default(self) -> bool:
        return not (self.sans_family or self.serif_family or self.mono_family)


@dataclass
class SystemFontProfile:
    interface_family: str
    interface_size: float
    document_family: str
    document_size: float
    monospace_family: str
    monospace_size: float
    titlebar_font: str
    antialiasing: str
    hinting: str
    scaling_factor: float
    emoji_family: str = "Apple Color Emoji"


@dataclass
class InstalledFontFamily:
    family: str
    slug: str
    styles: list[str]
    sample_file: Path
    source: str  # "ubac-custom", "user", "system"
    category: str  # "sans-serif", "serif", "monospace"
    langs: set[str] = field(default_factory=set)
    file_paths: list[Path] = field(default_factory=list)


@dataclass
class OpenFontCatalogEntry:
    id: str
    family: str
    category: str
    license: str
    subsets: tuple[str, ...]
    weights: tuple[int, ...]
    source_type: str  # "google" or "other"
    variable: bool = False
    description: str = ""


CURATED_OPEN_FONTS: tuple[OpenFontCatalogEntry, ...] = (
    OpenFontCatalogEntry("inter", "Inter", "sans-serif", "OFL-1.1", ("latin", "latin-ext", "cyrillic", "greek", "vietnamese"), (300, 400, 500, 600, 700, 800), "google", True, "Crisp Apple-like UI sans-serif designed for screens"),
    OpenFontCatalogEntry("plus-jakarta-sans", "Plus Jakarta Sans", "sans-serif", "OFL-1.1", ("latin", "latin-ext", "vietnamese"), (400, 500, 600, 700), "google", True, "Modern geometric display & UI sans"),
    OpenFontCatalogEntry("ibm-plex-sans", "IBM Plex Sans", "sans-serif", "OFL-1.1", ("latin", "latin-ext", "cyrillic", "greek", "vietnamese"), (400, 500, 600, 700), "google", False, "Precision technical sans with wide script support"),
    OpenFontCatalogEntry("dm-sans", "DM Sans", "sans-serif", "OFL-1.1", ("latin", "latin-ext"), (400, 500, 700), "google", True, "Clean low-contrast geometric grotesque"),
    OpenFontCatalogEntry("jetbrains-mono", "JetBrains Mono", "monospace", "OFL-1.1", ("latin", "latin-ext", "cyrillic", "greek", "vietnamese"), (400, 500, 600, 700), "google", True, "Developer monospace with ligatures & tall x-height"),
    OpenFontCatalogEntry("fira-code", "Fira Code", "monospace", "OFL-1.1", ("latin", "latin-ext", "cyrillic", "greek"), (400, 500, 600, 700), "google", True, "Popular coding monospace font with ligatures"),
    OpenFontCatalogEntry("source-serif-4", "Source Serif 4", "serif", "OFL-1.1", ("latin", "latin-ext", "cyrillic", "greek", "vietnamese"), (400, 500, 600, 700), "google", True, "Editorial document & reading serif"),
    OpenFontCatalogEntry("noto-nastaliq-urdu", "Noto Nastaliq Urdu", "serif", "OFL-1.1", ("arabic", "latin"), (400, 500, 600, 700), "google", True, "Authentic Nastaliq script for Urdu, Kashmiri & Persian"),
    OpenFontCatalogEntry("gulzar", "Gulzar", "serif", "OFL-1.1", ("arabic", "latin"), (400,), "google", False, "Contemporary hybrid Nastaliq-Latin reading face"),
    OpenFontCatalogEntry("cairo", "Cairo", "sans-serif", "OFL-1.1", ("arabic", "latin", "latin-ext"), (400, 500, 600, 700), "google", True, "Clean modern Arabic & Latin dual-script sans"),
    OpenFontCatalogEntry("vazirmatn", "Vazirmatn", "sans-serif", "OFL-1.1", ("arabic", "latin", "latin-ext"), (400, 500, 600, 700), "google", True, "Crisp Persian/Arabic geometric UI font"),
    OpenFontCatalogEntry("noto-sans-arabic", "Noto Sans Arabic", "sans-serif", "OFL-1.1", ("arabic",), (400, 500, 600, 700), "google", True, "Standard modern UI Arabic sans-serif"),
    OpenFontCatalogEntry("noto-sans-devanagari", "Noto Sans Devanagari", "sans-serif", "OFL-1.1", ("devanagari", "latin"), (400, 500, 600, 700), "google", True, "Clean UI sans for Hindi, Marathi, Sanskrit & Nepali"),
    OpenFontCatalogEntry("noto-sans-jp", "Noto Sans JP", "sans-serif", "OFL-1.1", ("japanese", "latin"), (400, 500, 700), "google", True, "Complete Japanese UI font covering Kanji, Hiragana & Katakana"),
    OpenFontCatalogEntry("noto-sans-kr", "Noto Sans KR", "sans-serif", "OFL-1.1", ("korean", "latin"), (400, 500, 700), "google", True, "Modern Korean UI sans for Hangul"),
    OpenFontCatalogEntry("noto-sans-sc", "Noto Sans SC", "sans-serif", "OFL-1.1", ("chinese-simplified", "latin"), (400, 500, 700), "google", True, "Clean Simplified Chinese UI sans"),
    OpenFontCatalogEntry("nunito", "Nunito", "sans-serif", "OFL-1.1", ("latin", "latin-ext", "cyrillic", "vietnamese"), (400, 600, 700), "google", True, "Soft rounded friendly UI sans"),
    OpenFontCatalogEntry("space-grotesk", "Space Grotesk", "sans-serif", "OFL-1.1", ("latin", "latin-ext", "vietnamese"), (400, 500, 700), "google", True, "Technical modern display & UI sans"),
    OpenFontCatalogEntry("ibm-plex-mono", "IBM Plex Mono", "monospace", "OFL-1.1", ("latin", "latin-ext", "cyrillic", "vietnamese"), (400, 500, 600, 700), "google", False, "Precision terminal monospace"),
    OpenFontCatalogEntry("lora", "Lora", "serif", "OFL-1.1", ("latin", "latin-ext", "cyrillic", "vietnamese"), (400, 500, 600, 700), "google", True, "Balanced calligraphic reading serif"),
)


@dataclass
class FontCompileStatus:
    compiled_active: bool = False
    last_compile_ok: bool = True
    last_compile_error: str = ""
    last_compiled_summary: str = ""
    last_compile_at: str = ""
    glyph_count: int = 0
    scripts_included: list[str] = field(default_factory=list)


@dataclass
class FontApplyResult:
    profile: SystemFontProfile
    fontconfig_path: Path
    write_results: list[WriteResult]
    restore_point: RestorePoint | None
    compile_report: CompiledFontReport | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass
class BrowserSyncReport:
    updated_profiles: list[str] = field(default_factory=list)
    skipped_profiles: list[str] = field(default_factory=list)
    running_browsers: list[str] = field(default_factory=list)


def slugify_font_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", name.strip()).strip("-.")
    return cleaned[:70] or "custom-font"


def split_font_spec(spec: str, fallback_family: str = "Sans", fallback_size: float = 11.0) -> tuple[str, float]:
    raw = spec.strip().strip("'\"")
    if not raw:
        return fallback_family, fallback_size
    m = re.match(r"^(.*?)\s+(\d+(?:\.\d+)?)$", raw)
    if m:
        fam = m.group(1).strip() or fallback_family
        try:
            sz = max(6.0, min(48.0, float(m.group(2))))
        except ValueError:
            sz = fallback_size
        return fam, sz
    return raw, fallback_size


def join_font_spec(family: str, size: float) -> str:
    clean_fam = family.strip().strip("'\"") or "Sans"
    size_str = str(int(round(size))) if abs(size - round(size)) < 0.05 else f"{size:.1f}"
    return f"{clean_fam} {size_str}"


def get_language_profile(code: str) -> LanguageProfile:
    norm = code.strip().lower().replace("_", "-")
    if norm in LANGUAGE_BY_CODE:
        return LANGUAGE_BY_CODE[norm]
    base = norm.split("-", 1)[0]
    if base in LANGUAGE_BY_CODE:
        return LANGUAGE_BY_CODE[base]
    return LanguageProfile(
        code=norm or "custom",
        name=f"Language ({norm or 'custom'})",
        fc_lang=norm or "en",
        chrome_script="Zyyy",
        firefox_group="x-unicode",
        fontsource_subset=norm or "latin",
        sample_text="AaBbCcDd 0123456789",
    )


class FontManager:
    """Manages GNOME system fonts, Fontconfig multi-language rules, local imports, open-source store, and browser sync."""

    def __init__(
        self,
        gsettings_ctl: GSettingsController,
        backup_mgr: BackupManager | None = None,
    ) -> None:
        self._gs = gsettings_ctl
        self._backup = backup_mgr
        self._installed_cache: list[InstalledFontFamily] | None = None
        self.compile_failure_injector: Callable[[str], None] | None = None

    # ------------------------------------------------------------------
    # Authoritative Directories
    # ------------------------------------------------------------------
    @property
    def user_fonts_root(self) -> Path:
        return get_xdg_data_home() / "fonts" / "ubac"

    @property
    def compiled_fonts_root(self) -> Path:
        return get_xdg_data_home() / "fonts" / "ubac-compiled"

    @property
    def font_parts_cache_dir(self) -> Path:
        return get_ubac_cache_dir() / "font-parts"

    @property
    def system_fonts_root(self) -> Path:
        return Path("/usr/share/fonts/truetype/ubac")

    @property
    def fontconfig_dir(self) -> Path:
        return get_xdg_config_home() / "fontconfig" / "conf.d"

    @property
    def fontconfig_file(self) -> Path:
        return self.fontconfig_dir / "90-ubac-fonts.conf"

    @property
    def overrides_config_path(self) -> Path:
        return get_ubac_config_dir() / "font-overrides.json"

    @property
    def open_catalog_cache_path(self) -> Path:
        return get_ubac_cache_dir() / "open-fonts-index.json"

    @property
    def browser_backup_dir(self) -> Path:
        return get_ubac_data_dir() / "browser-font-backups"

    # ------------------------------------------------------------------
    # Overrides Metadata & Compiled Font Status
    # ------------------------------------------------------------------
    def _read_overrides_doc(self) -> dict[str, Any]:
        path = self.overrides_config_path
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return raw
            except (OSError, json.JSONDecodeError, ValueError):
                pass
        return {}

    def _write_overrides_doc(self, updates: dict[str, Any]) -> None:
        doc = self._read_overrides_doc()
        doc.update(updates)
        doc["schema_version"] = 2
        if "languages" not in doc:
            doc["languages"] = [asdict(r) for r in self.load_language_rules()]
        if "emoji_family" not in doc:
            doc["emoji_family"] = self.load_emoji_family()
        self.overrides_config_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.overrides_config_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        os.replace(tmp, self.overrides_config_path)

    def get_compile_status(self) -> FontCompileStatus:
        doc = self._read_overrides_doc()
        compiled_sans = self.compiled_fonts_root / "UbacSans-Regular.ttf"
        live_iface, _ = split_font_spec(self._gs.get_string(SCHEMA_INTERFACE, "font-name"), "", 11.0)
        is_compiled_live = compiled_sans.is_file() and live_iface == COMPILED_SANS_FAMILY
        return FontCompileStatus(
            compiled_active=is_compiled_live,
            last_compile_ok=bool(doc.get("last_compile_ok", True)),
            last_compile_error=str(doc.get("last_compile_error", "")),
            last_compiled_summary=str(doc.get("last_compiled_summary", "")),
            last_compile_at=str(doc.get("last_compile_at", "")),
            glyph_count=int(doc.get("glyph_count", 0) or 0),
            scripts_included=list(doc.get("scripts_included", [])),
        )

    # ------------------------------------------------------------------
    # Read / Write GNOME GSettings System Font Profile
    # ------------------------------------------------------------------
    def get_system_font_profile(self) -> SystemFontProfile:
        doc = self._read_overrides_doc()
        iface_fam, iface_sz = split_font_spec(
            self._gs.get_string(SCHEMA_INTERFACE, "font-name"),
            "Ubuntu Sans",
            11.0,
        )
        doc_fam, doc_sz = split_font_spec(
            self._gs.get_string(SCHEMA_INTERFACE, "document-font-name"),
            "Sans",
            11.0,
        )
        mono_fam, mono_sz = split_font_spec(
            self._gs.get_string(SCHEMA_INTERFACE, "monospace-font-name"),
            "Ubuntu Sans Mono",
            11.0,
        )
        if iface_fam == COMPILED_SANS_FAMILY:
            stored_iface = str(doc.get("base_interface_family", "")).strip()
            iface_fam = stored_iface if (stored_iface and stored_iface != COMPILED_SANS_FAMILY) else "SF Pro Display"
        if doc_fam == COMPILED_SERIF_FAMILY:
            stored_doc = str(doc.get("base_document_family", "")).strip()
            doc_fam = stored_doc if (stored_doc and stored_doc != COMPILED_SERIF_FAMILY) else "New York Extra Large"
        if mono_fam == COMPILED_MONO_FAMILY:
            stored_mono = str(doc.get("base_monospace_family", "")).strip()
            mono_fam = stored_mono if (stored_mono and stored_mono != COMPILED_MONO_FAMILY) else "JetBrainsMono Nerd Font"

        title_font = self._gs.get_string(SCHEMA_WM_PREFS, "titlebar-font") or join_font_spec(
            f"{iface_fam} Bold", iface_sz
        )
        aa = "rgba"
        hint = "slight"
        scale = 1.0
        if self._gs.has_schema(SCHEMA_INTERFACE, "font-antialiasing"):
            aa = self._gs.get_string(SCHEMA_INTERFACE, "font-antialiasing") or "rgba"
        if self._gs.has_schema(SCHEMA_INTERFACE, "font-hinting"):
            hint = self._gs.get_string(SCHEMA_INTERFACE, "font-hinting") or "slight"
        if self._gs.has_schema(SCHEMA_INTERFACE, "text-scaling-factor"):
            try:
                scale = float(self._gs.get_settings(SCHEMA_INTERFACE).get_double("text-scaling-factor"))
            except Exception:
                scale = 1.0
        return SystemFontProfile(
            interface_family=iface_fam,
            interface_size=iface_sz,
            document_family=doc_fam,
            document_size=doc_sz,
            monospace_family=mono_fam,
            monospace_size=mono_sz,
            titlebar_font=title_font,
            antialiasing=aa,
            hinting=hint,
            scaling_factor=max(0.75, min(2.0, scale)),
            emoji_family=self.load_emoji_family(),
        )

    def load_emoji_family(self) -> str:
        doc = self._read_overrides_doc()
        ef = str(doc.get("emoji_family", "")).strip()
        if ef:
            return ef
        return "Apple Color Emoji"

    def save_emoji_family(self, emoji_family: str) -> str:
        clean = emoji_family.strip() or "Apple Color Emoji"
        self._write_overrides_doc({"emoji_family": clean})
        return clean

    def set_text_scaling_and_rendering(
        self,
        antialiasing: str | None = None,
        hinting: str | None = None,
        scaling_factor: float | None = None,
    ) -> list[WriteResult]:
        results: list[WriteResult] = []
        if antialiasing and antialiasing in FONT_ANTIALIASING_OPTIONS:
            if self._gs.has_schema(SCHEMA_INTERFACE, "font-antialiasing"):
                results.append(self._gs.set_string(SCHEMA_INTERFACE, "font-antialiasing", antialiasing, strict=False))
        if hinting and hinting in FONT_HINTING_OPTIONS:
            if self._gs.has_schema(SCHEMA_INTERFACE, "font-hinting"):
                results.append(self._gs.set_string(SCHEMA_INTERFACE, "font-hinting", hinting, strict=False))
        if scaling_factor is not None and self._gs.has_schema(SCHEMA_INTERFACE, "text-scaling-factor"):
            val = round(max(0.75, min(2.0, float(scaling_factor))), 2)
            settings = self._gs.get_settings(SCHEMA_INTERFACE)
            settings.set_double("text-scaling-factor", val)
            from gi.repository import Gio

            Gio.Settings.sync()
        return results

    # ------------------------------------------------------------------
    # Language Font Rules Persistence (English = Default or Custom Languages)
    # ------------------------------------------------------------------
    def load_language_rules(self) -> list[LanguageFontRule]:
        path = self.overrides_config_path
        if not path.is_file():
            # Default: showcase English set explicitly to System Default so the user immediately sees the model
            return [LanguageFontRule(lang_code="en")]
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            items = raw.get("languages", [])
            rules: list[LanguageFontRule] = []
            seen: set[str] = set()
            for entry in items:
                code = str(entry.get("lang_code", "")).strip().lower()
                if not code or code in seen:
                    continue
                seen.add(code)
                rules.append(
                    LanguageFontRule(
                        lang_code=code,
                        sans_family=str(entry.get("sans_family", "")).strip(),
                        serif_family=str(entry.get("serif_family", "")).strip(),
                        mono_family=str(entry.get("mono_family", "")).strip(),
                    )
                )
            if "en" not in seen:
                rules.insert(0, LanguageFontRule(lang_code="en"))
            return rules
        except (OSError, json.JSONDecodeError, ValueError):
            return [LanguageFontRule(lang_code="en")]

    def save_language_rules(self, rules: list[LanguageFontRule]) -> None:
        self._write_overrides_doc({"languages": [asdict(r) for r in rules]})

    def set_language_font_rule(
        self,
        lang_code: str,
        sans_family: str = "",
        serif_family: str = "",
        mono_family: str = "",
    ) -> list[LanguageFontRule]:
        norm = lang_code.strip().lower().replace("_", "-")
        rules = self.load_language_rules()
        updated = False
        for rule in rules:
            if rule.lang_code == norm:
                rule.sans_family = sans_family.strip()
                rule.serif_family = serif_family.strip()
                rule.mono_family = mono_family.strip()
                updated = True
                break
        if not updated:
            rules.append(
                LanguageFontRule(
                    lang_code=norm,
                    sans_family=sans_family.strip(),
                    serif_family=serif_family.strip(),
                    mono_family=mono_family.strip(),
                )
            )
        self.save_language_rules(rules)
        return rules

    def remove_language_rule(self, lang_code: str) -> list[LanguageFontRule]:
        norm = lang_code.strip().lower().replace("_", "-")
        rules = self.load_language_rules()
        if norm == "en":
            # Keep English row anchored, reset to System Default
            for r in rules:
                if r.lang_code == "en":
                    r.sans_family = ""
                    r.serif_family = ""
                    r.mono_family = ""
        else:
            rules = [r for r in rules if r.lang_code != norm]
        self.save_language_rules(rules)
        return rules

    # ------------------------------------------------------------------
    # Fontconfig XML Generation & Verification
    # ------------------------------------------------------------------
    @staticmethod
    def _unique_chain(primary: str, fallbacks: tuple[str, ...]) -> list[str]:
        out: list[str] = []
        for fam in (primary, *fallbacks):
            c = fam.strip()
            if c and c not in out:
                out.append(c)
        return out

    def generate_fontconfig_xml(
        self,
        profile: SystemFontProfile,
        rules: list[LanguageFontRule],
    ) -> str:
        root = ET.Element("fontconfig")
        root.append(ET.Comment("Managed by Ubac Font Engine. Do not hand-edit while Ubac manages fonts."))

        emoji_chain = self._unique_chain(profile.emoji_family, UBAC_EMOJI_CHAIN)

        # 1. Global generic family + Emoji routing (GTK, Qt, Chrome, Firefox, Electron, LibreOffice)
        # Put unified compiled Ubac families first when active, followed by source fallbacks and active Emoji
        use_compiled = (self.compiled_fonts_root / "UbacSans-Regular.ttf").is_file()
        sans_prefix = (COMPILED_SANS_FAMILY,) if use_compiled else ()
        serif_prefix = (
            (COMPILED_SERIF_FAMILY,)
            if (use_compiled and (self.compiled_fonts_root / "UbacSerif-Regular.ttf").is_file())
            else ()
        )
        mono_prefix = (
            (COMPILED_MONO_FAMILY,)
            if (use_compiled and (self.compiled_fonts_root / "UbacMono-Regular.ttf").is_file())
            else ()
        )

        alias_map = (
            ("sans-serif", self._unique_chain(profile.interface_family, (*sans_prefix, *UBAC_INTERFACE_CHAIN, *emoji_chain)) if not sans_prefix else self._unique_chain(COMPILED_SANS_FAMILY, (profile.interface_family, *UBAC_INTERFACE_CHAIN, *emoji_chain))),
            ("system-ui", self._unique_chain(profile.interface_family, (*sans_prefix, *UBAC_INTERFACE_CHAIN, *emoji_chain)) if not sans_prefix else self._unique_chain(COMPILED_SANS_FAMILY, (profile.interface_family, *UBAC_INTERFACE_CHAIN, *emoji_chain))),
            ("ui-sans-serif", self._unique_chain(profile.interface_family, (*sans_prefix, *UBAC_INTERFACE_CHAIN, *emoji_chain)) if not sans_prefix else self._unique_chain(COMPILED_SANS_FAMILY, (profile.interface_family, *UBAC_INTERFACE_CHAIN, *emoji_chain))),
            ("serif", self._unique_chain(profile.document_family, (*UBAC_SERIF_CHAIN, *emoji_chain)) if not serif_prefix else self._unique_chain(COMPILED_SERIF_FAMILY, (profile.document_family, *UBAC_SERIF_CHAIN, *emoji_chain))),
            ("monospace", self._unique_chain(profile.monospace_family, (*UBAC_MONO_CHAIN, *emoji_chain)) if not mono_prefix else self._unique_chain(COMPILED_MONO_FAMILY, (profile.monospace_family, *UBAC_MONO_CHAIN, *emoji_chain))),
            ("ui-monospace", self._unique_chain(profile.monospace_family, (*UBAC_MONO_CHAIN, *emoji_chain)) if not mono_prefix else self._unique_chain(COMPILED_MONO_FAMILY, (profile.monospace_family, *UBAC_MONO_CHAIN, *emoji_chain))),
            ("emoji", emoji_chain),
        )
        for generic, fam_chain in alias_map:
            if not fam_chain:
                continue
            al = ET.SubElement(root, "alias")
            ET.SubElement(al, "family").text = generic
            pref = ET.SubElement(al, "prefer")
            for fam in fam_chain:
                ET.SubElement(pref, "family").text = fam

        # Ensure emoji glyphs in any font pattern resolve cleanly to active emoji pack first
        em_match = ET.SubElement(root, "match", target="pattern")
        em_test = ET.SubElement(em_match, "test", qual="any", name="family")
        ET.SubElement(em_test, "string").text = "emoji"
        em_edit = ET.SubElement(em_match, "edit", name="family", mode="prepend", binding="strong")
        ET.SubElement(em_edit, "string").text = emoji_chain[0]

        # 2. Per-language Fontconfig pattern overrides (with graceful fallback chains)
        for rule in rules:
            if rule.is_default():
                continue
            lp = get_language_profile(rule.lang_code)
            fallbacks = UBAC_DEFAULT_LANGUAGE_FALLBACKS.get(rule.lang_code, ())
            for generic, fam in (
                ("sans-serif", rule.sans_family),
                ("system-ui", rule.sans_family),
                ("serif", rule.serif_family),
                ("monospace", rule.mono_family),
            ):
                if not fam:
                    continue
                match = ET.SubElement(root, "match", target="pattern")
                t_fam = ET.SubElement(match, "test", qual="any", name="family")
                ET.SubElement(t_fam, "string").text = generic
                t_lang = ET.SubElement(match, "test", name="lang", compare="contains")
                ET.SubElement(t_lang, "string").text = lp.fc_lang
                edit = ET.SubElement(match, "edit", name="family", mode="prepend", binding="strong")
                # Prepend primary plus curated fallback chain so missing proprietary weights fall back gracefully
                for cfam in reversed(self._unique_chain(fam, fallbacks if generic != "monospace" else ())):
                    ET.SubElement(edit, "string").text = cfam

        ET.indent(root, space="  ")
        xml_body = ET.tostring(root, encoding="unicode")
        return '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n' + xml_body + "\n"

    def write_fontconfig(
        self,
        profile: SystemFontProfile,
        rules: list[LanguageFontRule],
    ) -> Path:
        self.fontconfig_dir.mkdir(parents=True, exist_ok=True)
        xml_text = self.generate_fontconfig_xml(profile, rules)
        tmp = self.fontconfig_file.with_suffix(".conf.tmp")
        tmp.write_text(xml_text, encoding="utf-8")
        os.replace(tmp, self.fontconfig_file)
        return self.fontconfig_file

    def refresh_font_cache(self, target_dir: Path | None = None) -> None:
        fc_cache = shutil.which("fc-cache")
        if not fc_cache:
            return
        if target_dir is not None and target_dir.is_dir():
            cmd = [fc_cache, "-f", str(target_dir)]
        else:
            # Incremental cache rebuild without unlinking unrelated system mmap caches in live processes
            cmd = [fc_cache]
        try:
            subprocess.run(cmd, check=False, capture_output=True, timeout=20)
        except subprocess.SubprocessError:
            pass
        self._installed_cache = None

    def resolve_font_for_language(self, lang_code: str, generic: str = "sans-serif") -> str:
        """Query Fontconfig `fc-match` directly to verify live resolved family for a language."""
        fc_match = shutil.which("fc-match")
        if not fc_match:
            return ""
        lp = get_language_profile(lang_code)
        try:
            out = subprocess.check_output(
                [fc_match, "--format=%{family[0]}", f"{generic}:lang={lp.fc_lang}"],
                text=True,
                timeout=4,
            ).strip()
            return out
        except subprocess.SubprocessError:
            return ""

    # ------------------------------------------------------------------
    # Transactional System-Wide Apply (GSettings + Fontconfig + Browser Sync)
    # ------------------------------------------------------------------
    def _build_local_font_path_map(self) -> dict[str, Path]:
        out: dict[str, Path] = {}
        for fam in self.list_installed_fonts():
            if fam.sample_file.is_file() and fam.sample_file.stat().st_size >= 256:
                out[fam.family.lower()] = fam.sample_file
        return out

    def _effective_browser_family(
        self,
        requested: str,
        lang_code: str,
        installed_map: dict[str, InstalledFontFamily],
    ) -> str:
        clean = requested.strip()
        if not clean:
            return ""
        if clean.lower() in installed_map:
            return installed_map[clean.lower()].family
        for cand in UBAC_DEFAULT_LANGUAGE_FALLBACKS.get(lang_code, ()):
            if cand.lower() in installed_map:
                return installed_map[cand.lower()].family
        return COMPILED_SANS_FAMILY if (self.compiled_fonts_root / "UbacSans-Regular.ttf").is_file() else clean

    def _compile_unified_ubac_fonts(
        self,
        base_iface: str,
        base_doc: str,
        base_mono: str,
        rules: list[LanguageFontRule],
        on_progress: Callable[[str], None] | None = None,
    ) -> CompiledFontReport:
        local_paths = self._build_local_font_path_map()

        base_sans_candidates = (
            (base_iface, *UBAC_INTERFACE_CHAIN)
            if base_iface in UBAC_INTERFACE_CHAIN
            else (base_iface,)
        )
        base_serif_candidates = (
            (base_doc, *UBAC_SERIF_CHAIN)
            if base_doc in UBAC_SERIF_CHAIN
            else (base_doc, base_iface)
        )
        base_mono_candidates = (
            (base_mono, *UBAC_MONO_CHAIN)
            if base_mono in UBAC_MONO_CHAIN
            else (base_mono, base_iface)
        )

        # Build prioritized script compilation layers; user-specific choices fail visibly if broken
        layers_sans: list[tuple[str, tuple[str, ...]]] = []
        layers_serif: list[tuple[str, tuple[str, ...]]] = []
        layers_mono: list[tuple[str, tuple[str, ...]]] = []

        for rule in rules:
            if rule.lang_code == "en" and rule.is_default():
                continue
            default_chain = UBAC_DEFAULT_LANGUAGE_FALLBACKS.get(rule.lang_code, ())
            if rule.sans_family:
                if default_chain and rule.sans_family == default_chain[0]:
                    cands = tuple(self._unique_chain(rule.sans_family, default_chain))
                else:
                    cands = (rule.sans_family,)
                layers_sans.append((rule.lang_code, cands))
            if rule.serif_family:
                layers_serif.append((rule.lang_code, (rule.serif_family,)))
            if rule.mono_family:
                layers_mono.append((rule.lang_code, (rule.mono_family,)))

        compiler = UnifiedFontCompiler(
            compiled_dir=self.compiled_fonts_root,
            cache_dir=self.font_parts_cache_dir,
            failure_injector=self.compile_failure_injector,
        )
        return compiler.compile_and_install(
            base_sans_candidates=base_sans_candidates,
            base_serif_candidates=base_serif_candidates,
            base_mono_candidates=base_mono_candidates,
            language_layers_sans=layers_sans,
            language_layers_serif=layers_serif,
            language_layers_mono=layers_mono,
            local_paths=local_paths,
            on_progress=on_progress,
        )

    def apply_system_fonts(
        self,
        interface_family: str | None = None,
        interface_size: float | None = None,
        document_family: str | None = None,
        document_size: float | None = None,
        monospace_family: str | None = None,
        monospace_size: float | None = None,
        antialiasing: str | None = None,
        hinting: str | None = None,
        scaling_factor: float | None = None,
        emoji_family: str | None = None,
        sync_browsers: bool = False,
        create_snapshot: bool = True,
        compile_unified: bool = True,
        on_progress: Callable[[str], None] | None = None,
    ) -> FontApplyResult:
        cur = self.get_system_font_profile()
        if interface_family == COMPILED_SANS_FAMILY:
            interface_family = None
        if document_family == COMPILED_SERIF_FAMILY:
            document_family = None
        if monospace_family == COMPILED_MONO_FAMILY:
            monospace_family = None

        new_iface_fam = (interface_family or cur.interface_family).strip()
        new_iface_sz = float(interface_size if interface_size is not None else cur.interface_size)
        new_doc_fam = (document_family or cur.document_family).strip()
        new_doc_sz = float(document_size if document_size is not None else cur.document_size)
        new_mono_fam = (monospace_family or cur.monospace_family).strip()
        new_mono_sz = float(monospace_size if monospace_size is not None else cur.monospace_size)
        new_emoji_fam = (emoji_family or cur.emoji_family).strip() or "Apple Color Emoji"

        rules = self.load_language_rules()

        # Backup previous compiled font dir before attempting rebuild so GSettings failures roll back binaries too
        pre_tx_compiled_bak = self.compiled_fonts_root.parent / ".ubac-pretx-compiled"
        shutil.rmtree(pre_tx_compiled_bak, ignore_errors=True)
        had_compiled_before = self.compiled_fonts_root.is_dir()
        if had_compiled_before:
            try:
                shutil.copytree(self.compiled_fonts_root, pre_tx_compiled_bak)
            except OSError:
                had_compiled_before = False

        compile_report: CompiledFontReport | None = None
        if compile_unified:
            try:
                compile_report = self._compile_unified_ubac_fonts(
                    base_iface=new_iface_fam,
                    base_doc=new_doc_fam,
                    base_mono=new_mono_fam,
                    rules=rules,
                    on_progress=on_progress,
                )
            except FontCompilationError as exc:
                shutil.rmtree(pre_tx_compiled_bak, ignore_errors=True)
                self._write_overrides_doc(
                    {
                        "last_compile_ok": False,
                        "last_compile_error": exc.details or exc.message,
                        "last_compile_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    }
                )
                raise

        use_compiled_families = (self.compiled_fonts_root / "UbacSans-Regular.ttf").is_file()
        eff_iface = (
            COMPILED_SANS_FAMILY
            if (compile_report is not None or use_compiled_families)
            else new_iface_fam
        )
        eff_doc = (
            COMPILED_SERIF_FAMILY
            if ((self.compiled_fonts_root / "UbacSerif-Regular.ttf").is_file() and (compile_report is not None or use_compiled_families))
            else new_doc_fam
        )
        eff_mono = (
            COMPILED_MONO_FAMILY
            if ((self.compiled_fonts_root / "UbacMono-Regular.ttf").is_file() and (compile_report is not None or use_compiled_families))
            else new_mono_fam
        )
        title_fam = eff_iface if "Bold" in eff_iface else f"{eff_iface} Bold"

        updated_profile = SystemFontProfile(
            interface_family=new_iface_fam,
            interface_size=new_iface_sz,
            document_family=new_doc_fam,
            document_size=new_doc_sz,
            monospace_family=new_mono_fam,
            monospace_size=new_mono_sz,
            titlebar_font=join_font_spec(title_fam, new_iface_sz),
            antialiasing=antialiasing or cur.antialiasing,
            hinting=hinting or cur.hinting,
            scaling_factor=scaling_factor if scaling_factor is not None else cur.scaling_factor,
            emoji_family=new_emoji_fam,
        )

        def _restore_pre_tx_compiled() -> None:
            shutil.rmtree(self.compiled_fonts_root, ignore_errors=True)
            if had_compiled_before and pre_tx_compiled_bak.is_dir():
                os.replace(pre_tx_compiled_bak, self.compiled_fonts_root)
                self.refresh_font_cache(self.compiled_fonts_root)

        def _op(_rp: RestorePoint | None = None) -> FontApplyResult:
            if on_progress:
                on_progress("Writing Fontconfig & GNOME system fonts...")
            wrs: list[WriteResult] = []
            warns: list[str] = list(compile_report.warnings) if compile_report else []

            # Write Fontconfig & refresh cache BEFORE signaling GNOME gsettings font-name
            # so no already-running GTK/Pango process sees 'Ubac Sans' before Fontconfig resolves it.
            fc_path = self.write_fontconfig(updated_profile, rules)
            if self.compiled_fonts_root.is_dir():
                self.refresh_font_cache(self.compiled_fonts_root)
            else:
                self.refresh_font_cache()

            wrs.append(
                self._gs.set_string(
                    SCHEMA_INTERFACE,
                    "font-name",
                    join_font_spec(eff_iface, updated_profile.interface_size),
                    strict=True,
                )
            )
            wrs.append(
                self._gs.set_string(
                    SCHEMA_INTERFACE,
                    "document-font-name",
                    join_font_spec(eff_doc, updated_profile.document_size),
                    strict=True,
                )
            )
            wrs.append(
                self._gs.set_string(
                    SCHEMA_INTERFACE,
                    "monospace-font-name",
                    join_font_spec(eff_mono, updated_profile.monospace_size),
                    strict=True,
                )
            )
            wrs.append(
                self._gs.set_string(
                    SCHEMA_WM_PREFS,
                    "titlebar-font",
                    updated_profile.titlebar_font,
                    strict=False,
                )
            )
            wrs.extend(
                self.set_text_scaling_and_rendering(
                    antialiasing=updated_profile.antialiasing,
                    hinting=updated_profile.hinting,
                    scaling_factor=updated_profile.scaling_factor,
                )
            )
            for wr in wrs:
                if not wr.matched and wr.warning:
                    warns.append(wr.warning)

            overrides_patch: dict[str, Any] = {
                "base_interface_family": new_iface_fam,
                "base_document_family": new_doc_fam,
                "base_monospace_family": new_mono_fam,
                "emoji_family": new_emoji_fam,
                "compiled_active": use_compiled_families,
            }
            if compile_report is not None:
                overrides_patch.update(
                    {
                        "last_compile_ok": True,
                        "last_compile_error": "",
                        "last_compile_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "glyph_count": compile_report.glyph_count,
                        "scripts_included": compile_report.scripts_included,
                        "last_compiled_summary": (
                            f"{COMPILED_SANS_FAMILY} ({len(compile_report.scripts_included)} scripts, "
                            f"{compile_report.glyph_count} glyphs in {compile_report.build_seconds:.1f}s)"
                        ),
                    }
                )
            self._write_overrides_doc(overrides_patch)

            if sync_browsers:
                if on_progress:
                    on_progress("Synchronizing Chrome, Brave & Firefox...")
                rep = self.sync_browser_fonts(updated_profile, rules)
                if rep.running_browsers:
                    warns.append(
                        f"Browsers updated ({len(rep.updated_profiles)} profiles). "
                        f"Restart {', '.join(rep.running_browsers)} if already open so Chrome picks up Preferences cleanly."
                    )

            return FontApplyResult(
                profile=updated_profile,
                fontconfig_path=fc_path,
                write_results=wrs,
                restore_point=None,
                compile_report=compile_report,
                warnings=warns,
            )

        try:
            if create_snapshot and self._backup is not None:
                dirs: list[tuple[str, str, Path]] = []
                if self.fontconfig_dir.is_dir():
                    dirs.append(("fontconfig", "conf.d", self.fontconfig_dir))
                rp, res = self._backup.run_transaction(
                    trigger="font",
                    description=f"System fonts: {eff_iface} ({new_iface_fam}) + {len([r for r in rules if not r.is_default()])} language rules",
                    operation=_op,
                    target_directories=dirs or None,
                )
                res.restore_point = rp
                shutil.rmtree(pre_tx_compiled_bak, ignore_errors=True)
                return res
            res = _op()
            shutil.rmtree(pre_tx_compiled_bak, ignore_errors=True)
            return res
        except Exception:
            if compile_report is not None:
                _restore_pre_tx_compiled()
            shutil.rmtree(pre_tx_compiled_bak, ignore_errors=True)
            raise

    # ------------------------------------------------------------------
    # Browser Font Synchronization (Chrome, Chromium, Brave, Firefox)
    # ------------------------------------------------------------------
    def discover_browser_targets(self) -> tuple[list[Path], list[Path]]:
        """Return (chromium_preferences_files, firefox_profile_dirs) present under HOME."""
        home = Path.home()
        chromium_prefs: list[Path] = []
        for base in (
            home / ".config" / "google-chrome",
            home / ".config" / "chromium",
            home / "snap" / "chromium" / "common" / "chromium",
            home / ".config" / "BraveSoftware" / "Brave-Browser",
            home / "snap" / "brave" / "current" / ".config" / "BraveSoftware" / "Brave-Browser",
            home / ".config" / "microsoft-edge",
            home / ".config" / "vivaldi",
            home / ".var" / "app" / "com.google.Chrome" / "config" / "google-chrome",
            home / ".var" / "app" / "com.brave.Browser" / "config" / "BraveSoftware" / "Brave-Browser",
            home / ".var" / "app" / "org.chromium.Chromium" / "config" / "chromium",
        ):
            if not base.is_dir():
                continue
            for child in sorted(base.iterdir()):
                pref = child / "Preferences"
                if pref.is_file() and child.name not in ("System Profile", "Guest Profile"):
                    chromium_prefs.append(pref)

        firefox_profiles: list[Path] = []
        for ff_base in (
            home / ".mozilla" / "firefox",
            home / "snap" / "firefox" / "common" / ".mozilla" / "firefox",
            home / ".var" / "app" / "org.mozilla.firefox" / ".mozilla" / "firefox",
        ):
            if not ff_base.is_dir():
                continue
            for child in sorted(ff_base.iterdir()):
                if child.is_dir() and (
                    (child / "prefs.js").is_file() or (child / "times.json").is_file()
                ):
                    firefox_profiles.append(child)

        return chromium_prefs, firefox_profiles

    @staticmethod
    def _detect_running_chromium_names() -> list[str]:
        found: list[str] = []
        pgrep = shutil.which("pgrep")
        if not pgrep:
            return found
        for label, pat in (("Chrome", "chrome"), ("Chromium", "chromium"), ("Brave", "brave")):
            try:
                res = subprocess.run([pgrep, "-x", pat], capture_output=True, timeout=2)
                if res.returncode == 0:
                    found.append(label)
            except subprocess.SubprocessError:
                pass
        return found

    def _backup_browser_file_once(self, target: Path) -> None:
        self.browser_backup_dir.mkdir(parents=True, exist_ok=True)
        safe_id = slugify_font_name(str(target.relative_to(Path.home())).replace("/", "__"))
        bak = self.browser_backup_dir / safe_id
        if not bak.exists() and target.is_file():
            shutil.copy2(target, bak)

    def sync_browser_fonts(
        self,
        profile: SystemFontProfile | None = None,
        rules: list[LanguageFontRule] | None = None,
    ) -> BrowserSyncReport:
        """Apply compiled unified Ubac fonts and per-language script overrides to browsers."""
        prof = profile or self.get_system_font_profile()
        lang_rules = rules if rules is not None else self.load_language_rules()
        installed_map = {f.family.lower(): f for f in self.list_installed_fonts()}
        use_compiled = (self.compiled_fonts_root / "UbacSans-Regular.ttf").is_file()
        eff_sans = COMPILED_SANS_FAMILY if use_compiled else prof.interface_family
        eff_serif = (
            COMPILED_SERIF_FAMILY
            if (use_compiled and (self.compiled_fonts_root / "UbacSerif-Regular.ttf").is_file())
            else prof.document_family
        )
        eff_mono = (
            COMPILED_MONO_FAMILY
            if (use_compiled and (self.compiled_fonts_root / "UbacMono-Regular.ttf").is_file())
            else prof.monospace_family
        )

        chromium_prefs, firefox_dirs = self.discover_browser_targets()
        report = BrowserSyncReport(running_browsers=self._detect_running_chromium_names())

        # 1. Chrome / Chromium / Brave / Edge JSON webkit.webprefs.fonts
        for pref_path in chromium_prefs:
            try:
                self._backup_browser_file_once(pref_path)
                data = json.loads(pref_path.read_text(encoding="utf-8"))
                webkit = data.setdefault("webkit", {})
                webprefs = webkit.setdefault("webprefs", {})
                fonts = webprefs.setdefault("fonts", {})

                for category, fam in (
                    ("standard", eff_sans),
                    ("sansserif", eff_sans),
                    ("serif", eff_serif),
                    ("fixed", eff_mono),
                ):
                    cat_map = fonts.setdefault(category, {})
                    cat_map["Zyyy"] = fam

                for rule in lang_rules:
                    lp = get_language_profile(rule.lang_code)
                    script = lp.chrome_script
                    if rule.is_default():
                        # Reset script override back to default if previously set
                        if script != "Zyyy":
                            for category in ("standard", "sansserif", "serif", "fixed"):
                                fonts.get(category, {}).pop(script, None)
                        continue
                    if rule.sans_family:
                        res_sans = eff_sans if use_compiled else self._effective_browser_family(
                            rule.sans_family, rule.lang_code, installed_map
                        )
                        fonts.setdefault("sansserif", {})[script] = res_sans
                        fonts.setdefault("standard", {})[script] = res_sans
                    if rule.serif_family:
                        res_ser = eff_serif if use_compiled else self._effective_browser_family(
                            rule.serif_family, rule.lang_code, installed_map
                        )
                        fonts.setdefault("serif", {})[script] = res_ser
                    if rule.mono_family:
                        res_mon = eff_mono if use_compiled else self._effective_browser_family(
                            rule.mono_family, rule.lang_code, installed_map
                        )
                        fonts.setdefault("fixed", {})[script] = res_mon

                tmp = pref_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                os.replace(tmp, pref_path)
                report.updated_profiles.append(str(pref_path.parent.name))
            except Exception:
                report.skipped_profiles.append(str(pref_path))

        # 2. Firefox user.js cleanly delimited block
        ff_lines = [
            "// BEGIN UBAC MANAGED FONTS",
            f'user_pref("font.name.sans-serif.x-western", {json.dumps(eff_sans)});',
            f'user_pref("font.name.serif.x-western", {json.dumps(eff_serif)});',
            f'user_pref("font.name.monospace.x-western", {json.dumps(eff_mono)});',
        ]
        for rule in lang_rules:
            if rule.is_default():
                continue
            lp = get_language_profile(rule.lang_code)
            if rule.sans_family:
                res_sans = eff_sans if use_compiled else self._effective_browser_family(
                    rule.sans_family, rule.lang_code, installed_map
                )
                ff_lines.append(
                    f'user_pref("font.name.sans-serif.{lp.firefox_group}", {json.dumps(res_sans)});'
                )
            if rule.serif_family:
                res_ser = eff_serif if use_compiled else self._effective_browser_family(
                    rule.serif_family, rule.lang_code, installed_map
                )
                ff_lines.append(
                    f'user_pref("font.name.serif.{lp.firefox_group}", {json.dumps(res_ser)});'
                )
            if rule.mono_family:
                res_mon = eff_mono if use_compiled else self._effective_browser_family(
                    rule.mono_family, rule.lang_code, installed_map
                )
                ff_lines.append(
                    f'user_pref("font.name.monospace.{lp.firefox_group}", {json.dumps(res_mon)});'
                )
        ff_lines.append("// END UBAC MANAGED FONTS\n")
        block = "\n".join(ff_lines)

        for ff_dir in firefox_dirs:
            user_js = ff_dir / "user.js"
            try:
                existing = user_js.read_text(encoding="utf-8") if user_js.is_file() else ""
                cleaned = re.sub(
                    r"// BEGIN UBAC MANAGED FONTS.*?// END UBAC MANAGED FONTS\s*\n?",
                    "",
                    existing,
                    flags=re.DOTALL,
                )
                sep = "\n" if cleaned and not cleaned.endswith("\n") else ""
                new_content = f"{cleaned}{sep}{block}"
                tmp = user_js.with_suffix(".js.tmp")
                tmp.write_text(new_content, encoding="utf-8")
                os.replace(tmp, user_js)
                report.updated_profiles.append(f"firefox:{ff_dir.name}")
            except Exception:
                report.skipped_profiles.append(str(ff_dir))

        return report

    def revert_browser_fonts(self) -> int:
        """Remove Ubac-managed font preferences from Chrome/Chromium/Firefox cleanly."""
        reverted = 0
        chromium_prefs, firefox_dirs = self.discover_browser_targets()
        for pref_path in chromium_prefs:
            try:
                data = json.loads(pref_path.read_text(encoding="utf-8"))
                fonts = data.get("webkit", {}).get("webprefs", {}).get("fonts")
                if isinstance(fonts, dict):
                    data["webkit"]["webprefs"].pop("fonts", None)
                    tmp = pref_path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                    os.replace(tmp, pref_path)
                    reverted += 1
            except Exception:
                pass

        for ff_dir in firefox_dirs:
            user_js = ff_dir / "user.js"
            if not user_js.is_file():
                continue
            try:
                existing = user_js.read_text(encoding="utf-8")
                cleaned = re.sub(
                    r"// BEGIN UBAC MANAGED FONTS.*?// END UBAC MANAGED FONTS\s*\n?",
                    "",
                    existing,
                    flags=re.DOTALL,
                )
                if cleaned != existing:
                    if cleaned.strip():
                        user_js.write_text(cleaned, encoding="utf-8")
                    else:
                        user_js.unlink(missing_ok=True)
                    reverted += 1
            except Exception:
                pass
        return reverted

    # ------------------------------------------------------------------
    # Complete Installed Font Library Enumeration
    # ------------------------------------------------------------------
    def _classify_category(self, family: str, spacing: str) -> str:
        try:
            sp_int = int(spacing)
        except ValueError:
            sp_int = 0
        low = family.lower()
        if sp_int >= 90 or any(tok in low for tok in ("mono", "code", "console", "courier", "terminal", "hack", "iosevka", "proto")):
            return "monospace"
        if any(tok in low for tok in ("serif", "nastaliq", "garamond", "georgia", "times", "palatino", "bookman", "lora", "merriweather", "playfair", "c059")):
            if "sans serif" not in low and "sans-serif" not in low:
                return "serif"
        return "sans-serif"

    def _classify_source(self, file_path: Path) -> str:
        s = str(file_path)
        if "/fonts/ubac/" in s or "/truetype/ubac/" in s:
            return "ubac-custom"
        if s.startswith(str(Path.home())) or "/.local/share/fonts/" in s or "/.fonts/" in s:
            return "user"
        return "system"

    def list_installed_fonts(self, force_refresh: bool = False) -> list[InstalledFontFamily]:
        if self._installed_cache is not None and not force_refresh:
            return self._installed_cache

        grouped: dict[str, InstalledFontFamily] = {}
        fc_list = shutil.which("fc-list")
        if fc_list:
            try:
                proc = subprocess.run(
                    [fc_list, "--format=%{family[0]}\t%{style[0]}\t%{file}\t%{lang}\t%{spacing}\n"],
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=10,
                )
                for line in proc.stdout.splitlines():
                    parts = line.split("\t")
                    if len(parts) < 3:
                        continue
                    fam = parts[0].strip()
                    style = parts[1].strip() or "Regular"
                    fpath = Path(parts[2].strip())
                    lang_raw = parts[3].strip() if len(parts) > 3 else ""
                    spacing = parts[4].strip() if len(parts) > 4 else "0"
                    if not fam or fam in (COMPILED_SANS_FAMILY, COMPILED_SERIF_FAMILY, COMPILED_MONO_FAMILY):
                        continue
                    fam_lower = fam.lower()
                    if fam_lower.startswith("customtkinter") or "shapes_font" in fam_lower or fam_lower == "opensymbol":
                        continue
                    if "/fonts/ubac-compiled/" in str(fpath):
                        continue
                    if fpath.is_file() and fpath.stat().st_size < 256:
                        continue
                    langs = {tok.strip() for tok in lang_raw.split("|") if tok.strip()}
                    existing = grouped.get(fam)
                    if existing is None:
                        grouped[fam] = InstalledFontFamily(
                            family=fam,
                            slug=slugify_font_name(fam),
                            styles=[style],
                            sample_file=fpath,
                            source=self._classify_source(fpath),
                            category=self._classify_category(fam, spacing),
                            langs=langs,
                            file_paths=[fpath] if fpath.is_file() else [],
                        )
                    else:
                        if style not in existing.styles:
                            existing.styles.append(style)
                        existing.langs.update(langs)
                        if fpath.is_file() and fpath not in existing.file_paths:
                            existing.file_paths.append(fpath)
                        if self._classify_source(fpath) == "ubac-custom":
                            existing.source = "ubac-custom"
            except subprocess.SubprocessError:
                pass

        result = sorted(grouped.values(), key=lambda f: (0 if f.source == "ubac-custom" else (1 if f.source == "user" else 2), f.family.lower()))
        self._installed_cache = result
        return result

    # ------------------------------------------------------------------
    # Direct Custom Font File & Zip Import + Removal
    # ------------------------------------------------------------------
    @staticmethod
    def _is_valid_font_binary(path: Path) -> bool:
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_FONT_EXTENSIONS:
            return False
        try:
            header = path.read_bytes()[:4]
        except OSError:
            return False
        return any(header.startswith(prefix) for prefix in _FONT_MAGIC_PREFIXES)

    @staticmethod
    def _query_font_family_name(path: Path) -> str:
        fc_query = shutil.which("fc-query")
        if fc_query:
            try:
                out = subprocess.check_output(
                    [fc_query, "--format=%{family[0]}\n", str(path)],
                    text=True,
                    timeout=5,
                ).strip()
                first = out.splitlines()[0].strip() if out else ""
                if first:
                    return first
            except subprocess.SubprocessError:
                pass
        return re.sub(r"[-_]+(Regular|Bold|Italic|Medium|Light|Variable).*$", "", path.stem, flags=re.IGNORECASE).strip() or path.stem

    def add_custom_font_files(self, source_paths: list[Path]) -> list[InstalledFontFamily]:
        """Validate and install custom .ttf/.otf/.ttc/.woff2/.zip font files into ~/.local/share/fonts/ubac/."""
        if not source_paths:
            return []

        staged_fonts: list[tuple[Path, str]] = []
        temp_dirs: list[Path] = []
        try:
            for src in source_paths:
                if src.is_dir():
                    candidates = [p for p in src.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_FONT_EXTENSIONS]
                elif src.is_file() and src.suffix.lower() == ".zip":
                    tmp = Path(tempfile.mkdtemp(prefix="ubac-fontzip-"))
                    temp_dirs.append(tmp)
                    with zipfile.ZipFile(src, "r") as zf:
                        for info in zf.infolist():
                            norm = os.path.normpath(info.filename)
                            if info.filename.startswith("/") or norm.startswith(".."):
                                continue
                            if info.is_dir():
                                continue
                            if Path(info.filename).suffix.lower() in SUPPORTED_FONT_EXTENSIONS:
                                dest = tmp / Path(info.filename).name
                                with zf.open(info, "r") as rfh, dest.open("wb") as wfh:
                                    shutil.copyfileobj(rfh, wfh)
                    candidates = list(tmp.iterdir())
                elif src.is_file():
                    candidates = [src]
                else:
                    raise InvalidFontError(str(src), "Path does not exist")

                for cand in candidates:
                    if not self._is_valid_font_binary(cand):
                        raise InvalidFontError(cand.name, "Unsupported or corrupted font file header")
                    fam = self._query_font_family_name(cand)
                    staged_fonts.append((cand, fam))

            if not staged_fonts:
                raise InvalidFontError(str(source_paths[0]), "No valid .ttf, .otf, .ttc, or .woff2 fonts found")

            self.user_fonts_root.mkdir(parents=True, exist_ok=True)
            installed_families: set[str] = set()
            for font_file, fam in staged_fonts:
                dest_dir = self.user_fonts_root / slugify_font_name(fam)
                dest_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(font_file, dest_dir / font_file.name)
                installed_families.add(fam)

            self.refresh_font_cache(self.user_fonts_root)
            all_fonts = self.list_installed_fonts(force_refresh=True)
            by_name = {f.family: f for f in all_fonts}
            return [
                by_name.get(
                    fam,
                    InstalledFontFamily(
                        family=fam,
                        slug=slugify_font_name(fam),
                        styles=["Regular"],
                        sample_file=self.user_fonts_root / slugify_font_name(fam),
                        source="ubac-custom",
                        category="sans-serif",
                    ),
                )
                for fam in sorted(installed_families)
            ]
        finally:
            for td in temp_dirs:
                shutil.rmtree(td, ignore_errors=True)

    def remove_custom_font_family(self, family_or_slug: str) -> bool:
        slug = slugify_font_name(family_or_slug)
        target = self.user_fonts_root / slug
        if not target.is_dir():
            return False
        shutil.rmtree(target, ignore_errors=True)
        self.refresh_font_cache()
        return True

    # ------------------------------------------------------------------
    # Open-Source Font Supporters (Fontsource + Google Fonts Official TTF)
    # ------------------------------------------------------------------
    def list_open_fonts(self, use_cache_only: bool = False) -> list[OpenFontCatalogEntry]:
        cache_path = self.open_catalog_cache_path
        if cache_path.is_file():
            try:
                raw = json.loads(cache_path.read_text(encoding="utf-8"))
                entries = [
                    OpenFontCatalogEntry(
                        id=str(item["id"]),
                        family=str(item["family"]),
                        category=str(item.get("category", "sans-serif")),
                        license=str(item.get("license", "OFL-1.1")),
                        subsets=tuple(item.get("subsets", ())),
                        weights=tuple(int(w) for w in item.get("weights", (400,))),
                        source_type=str(item.get("type", "google")),
                        variable=bool(item.get("variable", False)),
                        description=str(item.get("description", "")),
                    )
                    for item in raw.get("fonts", [])
                    if item.get("id") and item.get("family")
                ]
                if entries:
                    return entries
            except Exception:
                pass
        return list(CURATED_OPEN_FONTS)

    def refresh_open_fonts_from_network(self) -> tuple[list[OpenFontCatalogEntry], str]:
        """Fetch the full 2,300+ open-source Fontsource index and cache locally."""
        try:
            req = urllib.request.Request(FONTSOURCE_INDEX_URL, headers=_HTTP_HEADERS)
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw_list = json.load(resp)
            if not isinstance(raw_list, list) or not raw_list:
                raise InvalidFontError("Fontsource", "Unexpected empty response")

            entries: list[OpenFontCatalogEntry] = []
            serializable: list[dict[str, Any]] = []
            curated_desc = {c.id: c.description for c in CURATED_OPEN_FONTS}
            for item in raw_list:
                fid = str(item.get("id", "")).strip()
                fam = str(item.get("family", "")).strip()
                if not fid or not fam:
                    continue
                ent = OpenFontCatalogEntry(
                    id=fid,
                    family=fam,
                    category=str(item.get("category", "sans-serif")),
                    license=str(item.get("license", "OFL-1.1")),
                    subsets=tuple(str(s) for s in item.get("subsets", ())),
                    weights=tuple(int(w) for w in item.get("weights", (400,)) if str(w).isdigit()),
                    source_type=str(item.get("type", "google")),
                    variable=bool(item.get("variable", False)),
                    description=curated_desc.get(fid, ""),
                )
                entries.append(ent)
                serializable.append(
                    {
                        "id": ent.id,
                        "family": ent.family,
                        "category": ent.category,
                        "license": ent.license,
                        "subsets": list(ent.subsets),
                        "weights": list(ent.weights),
                        "type": ent.source_type,
                        "variable": ent.variable,
                        "description": ent.description,
                    }
                )

            self.open_catalog_cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.open_catalog_cache_path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps({"fetched_at": time.time(), "fonts": serializable}),
                encoding="utf-8",
            )
            os.replace(tmp, self.open_catalog_cache_path)
            return entries, f"Connected: {len(entries)} open-source fonts ready"
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            return list(CURATED_OPEN_FONTS), f"Offline curated library ({exc})"

    def _resolve_open_font_download_urls(self, entry: OpenFontCatalogEntry) -> list[tuple[str, str]]:
        """Return list of (filename, https_url) for full TTF files of an open-source font."""
        urls: list[tuple[str, str]] = []
        # 1. Google Fonts download manifest provides full complete TTFs across weights/scripts
        if entry.source_type == "google":
            manifest_url = GOOGLE_FONTS_DOWNLOAD_LIST_URL.format(
                family=urllib.parse.quote(entry.family)
            )
            try:
                req = urllib.request.Request(manifest_url, headers=_HTTP_HEADERS)
                with urllib.request.urlopen(req, timeout=12) as resp:
                    txt = resp.read().decode("utf-8")
                    if txt.startswith(")]}'"):
                        txt = txt.split("\n", 1)[1]
                    data = json.loads(txt)
                    file_refs = data.get("manifest", {}).get("fileRefs", [])
                    ttf_refs = [
                        (Path(str(ref.get("filename", ""))).name, str(ref.get("url", "")))
                        for ref in file_refs
                        if str(ref.get("filename", "")).lower().endswith((".ttf", ".otf"))
                        and str(ref.get("url", "")).startswith("https://")
                    ]
                    if ttf_refs:
                        # Prefer static weights if reasonable count, else prioritize primary variable/weights
                        static_refs = [r for r in ttf_refs if "18pt" not in r[0] and "24pt" not in r[0]]
                        chosen = static_refs if static_refs else ttf_refs
                        return chosen[:10]
            except Exception:
                pass

        # 2. Fallback: Fontsource per-font metadata endpoint -> cdn.jsdelivr.net TTF assets
        detail_url = FONTSOURCE_DETAIL_URL.format(font_id=urllib.parse.quote(entry.id))
        try:
            req = urllib.request.Request(detail_url, headers=_HTTP_HEADERS)
            with urllib.request.urlopen(req, timeout=12) as resp:
                detail = json.load(resp)
            variants = detail.get("variants", {})
            seen_urls: set[str] = set()
            for weight_key in ("400", "500", "600", "700", "300"):
                w_map = variants.get(weight_key, {})
                for style_key in ("normal", "italic"):
                    st_map = w_map.get(style_key, {})
                    for sub_key, sub_obj in st_map.items():
                        ttf_url = str(sub_obj.get("url", {}).get("ttf", ""))
                        if ttf_url.startswith("https://") and ttf_url not in seen_urls:
                            seen_urls.add(ttf_url)
                            urls.append((f"{entry.id}-{sub_key}-{weight_key}-{style_key}.ttf", ttf_url))
                            if len(urls) >= 8:
                                return urls
        except Exception as exc:
            raise InvalidFontError(entry.family, f"Unable to resolve download URLs: {exc}") from exc

        if not urls:
            raise InvalidFontError(entry.family, "No downloadable .ttf assets found for font")
        return urls

    def download_and_install_open_font(
        self,
        entry: OpenFontCatalogEntry,
        on_progress: Callable[[str], None] | None = None,
    ) -> tuple[InstalledFontFamily, Path]:
        """Download TTF files from Fontsource/Google Fonts and install directly into user/OS fonts."""
        if on_progress:
            on_progress(f"Resolving {entry.family} assets...")
        targets = self._resolve_open_font_download_urls(entry)

        slug = slugify_font_name(entry.family)
        dest_dir = self.user_fonts_root / slug
        dest_dir.mkdir(parents=True, exist_ok=True)
        written_files: list[Path] = []

        for idx, (fname, url) in enumerate(targets, start=1):
            if on_progress:
                on_progress(f"Downloading {entry.family} ({idx}/{len(targets)})...")
            req = urllib.request.Request(url, headers={"User-Agent": "Ubac/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
            if len(data) < 256 or not any(data[:4].startswith(p) for p in _FONT_MAGIC_PREFIXES):
                continue
            out_file = dest_dir / fname
            out_file.write_bytes(data)
            written_files.append(out_file)

        if not written_files:
            raise InvalidFontError(entry.family, "Downloaded font payload was empty or invalid")

        (dest_dir / "LICENSE.txt").write_text(
            f"{entry.family} - License: {entry.license}\nInstalled via Ubac Open Font Store ({entry.source_type}).\n",
            encoding="utf-8",
        )
        if on_progress:
            on_progress("Rebuilding OS font cache...")
        self.refresh_font_cache(self.user_fonts_root)
        all_fonts = self.list_installed_fonts(force_refresh=True)
        matched = next(
            (f for f in all_fonts if f.family.lower() == entry.family.lower()),
            InstalledFontFamily(
                family=entry.family,
                slug=slug,
                styles=["Regular"],
                sample_file=written_files[0],
                source="ubac-custom",
                category=entry.category if entry.category in ("sans-serif", "serif", "monospace") else "sans-serif",
                langs=set(),
                file_paths=written_files,
            ),
        )
        return matched, dest_dir

    # ------------------------------------------------------------------
    # Ubac Bundled Fonts & Default 25-Entry macOS Library Preset
    # ------------------------------------------------------------------
    def install_bundled_ubac_fonts(self) -> Path | None:
        """Install bundled macOS/Ubac fonts (SF Pro, New York, JetBrainsMono) to user font dir."""
        src = resolve_assets_root() / "fonts" / "ubac"
        if not src.is_dir():
            return None
        dest = self.user_fonts_root / "Ubac-Theme"
        dest.mkdir(parents=True, exist_ok=True)
        copied = False
        for item in sorted(src.iterdir()):
            if item.is_file() and item.suffix.lower() in SUPPORTED_FONT_EXTENSIONS:
                out = dest / item.name
                if not out.exists():
                    shutil.copy2(item, out)
                    copied = True
        if copied:
            self.refresh_font_cache(self.user_fonts_root)
        return dest

    def _pick_first_installed(self, candidates: tuple[str, ...]) -> str:
        installed_map = {f.family.lower(): f.family for f in self.list_installed_fonts()}
        for cand in candidates:
            if cand.lower() in installed_map:
                return installed_map[cand.lower()]
        return candidates[0]

    def _install_prebuilt_ubac_compiled(
        self,
        base_iface: str,
        base_doc: str,
        base_mono: str,
        rules: list[LanguageFontRule],
    ) -> CompiledFontReport | None:
        prebuilt_dir = resolve_assets_root() / "fonts" / "ubac-compiled"
        prebuilt_sans = prebuilt_dir / "UbacSans-Regular.ttf"
        if not prebuilt_sans.is_file() or self.compile_failure_injector is not None:
            return None

        self.compiled_fonts_root.parent.mkdir(parents=True, exist_ok=True)
        staging = self.compiled_fonts_root.parent / ".ubac-compiled-staging"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True, exist_ok=True)

        copied_files: list[Path] = []
        for ttf in sorted(prebuilt_dir.glob("*.ttf")):
            dst = staging / ttf.name
            shutil.copy2(ttf, dst)
            copied_files.append(dst)
        if not copied_files or not (staging / "UbacSans-Regular.ttf").is_file():
            shutil.rmtree(staging, ignore_errors=True)
            return None

        local_paths = self._build_local_font_path_map()
        base_sans_cands = (base_iface, *UBAC_INTERFACE_CHAIN) if base_iface in UBAC_INTERFACE_CHAIN else (base_iface,)
        base_serif_cands = (base_doc, *UBAC_SERIF_CHAIN) if base_doc in UBAC_SERIF_CHAIN else (base_doc, base_iface)
        base_mono_cands = (base_mono, *UBAC_MONO_CHAIN) if base_mono in UBAC_MONO_CHAIN else (base_mono, base_iface)
        layers_sans: list[tuple[str, tuple[str, ...]]] = []
        for r in rules:
            if r.lang_code == "en" and r.is_default():
                continue
            dc = UBAC_DEFAULT_LANGUAGE_FALLBACKS.get(r.lang_code, ())
            if r.sans_family:
                cands = tuple(self._unique_chain(r.sans_family, dc)) if (dc and r.sans_family == dc[0]) else (r.sans_family,)
                layers_sans.append((r.lang_code, cands))

        sig = compute_build_sig(base_sans_cands, base_serif_cands, base_mono_cands, layers_sans, [], [], local_paths=local_paths)
        meta_file = prebuilt_dir / ".prebuilt_meta"
        glyphs = 14000
        scripts = ["en", *[c for c, _ in layers_sans]]
        if meta_file.is_file():
            try:
                m_raw = json.loads(meta_file.read_text(encoding="utf-8"))
                glyphs = int(m_raw.get("glyph_count", glyphs))
                if m_raw.get("scripts"):
                    scripts = list(m_raw["scripts"])
            except Exception:
                pass
        (staging / ".build_sig").write_text(f"{sig}|{','.join(scripts)}", encoding="utf-8")

        self.compiled_fonts_root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.compiled_fonts_root, 0o755)
        staged_names = {p.name for p in staging.glob("*.ttf")}
        for old_ttf in self.compiled_fonts_root.glob("*.ttf"):
            if old_ttf.name not in staged_names:
                old_ttf.unlink(missing_ok=True)
        for src_ttf in staging.glob("*.ttf"):
            dst_ttf = self.compiled_fonts_root / src_ttf.name
            tmp_dst = self.compiled_fonts_root / f".in-{src_ttf.name}"
            shutil.copyfile(src_ttf, tmp_dst)
            os.chmod(tmp_dst, 0o644)
            os.utime(tmp_dst, None)
            os.replace(tmp_dst, dst_ttf)
        shutil.copyfile(staging / ".build_sig", self.compiled_fonts_root / ".build_sig")
        os.utime(self.compiled_fonts_root, None)
        shutil.rmtree(staging, ignore_errors=True)
        self.refresh_font_cache(self.compiled_fonts_root)

        self._write_overrides_doc(
            {
                "base_interface_family": base_iface,
                "base_document_family": base_doc,
                "base_monospace_family": base_mono,
                "compiled_active": True,
                "last_compile_ok": True,
                "last_compile_error": "",
                "last_compile_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "glyph_count": glyphs,
                "scripts_included": scripts,
                "last_compiled_summary": f"{COMPILED_SANS_FAMILY} ({len(scripts)} scripts, {glyphs} glyphs)",
            }
        )
        return CompiledFontReport(
            compiled_dir=self.compiled_fonts_root,
            sans_regular=self.compiled_fonts_root / "UbacSans-Regular.ttf",
            sans_bold=(self.compiled_fonts_root / "UbacSans-Bold.ttf") if (self.compiled_fonts_root / "UbacSans-Bold.ttf").is_file() else None,
            serif_regular=(self.compiled_fonts_root / "UbacSerif-Regular.ttf") if (self.compiled_fonts_root / "UbacSerif-Regular.ttf").is_file() else None,
            mono_regular=(self.compiled_fonts_root / "UbacMono-Regular.ttf") if (self.compiled_fonts_root / "UbacMono-Regular.ttf").is_file() else None,
            mono_bold=(self.compiled_fonts_root / "UbacMono-Bold.ttf") if (self.compiled_fonts_root / "UbacMono-Bold.ttf").is_file() else None,
            glyph_count=glyphs,
            scripts_included=scripts,
            build_seconds=0.05,
            warnings=[],
        )

    def apply_ubac_default_font_library(
        self,
        sync_browsers: bool = True,
        create_snapshot: bool = True,
    ) -> FontApplyResult:
        """Apply Ubac's complete 25-entry macOS Font & Apple Color Emoji Library defaults."""
        self.install_bundled_ubac_fonts()
        self._installed_cache = None

        iface = self._pick_first_installed(UBAC_INTERFACE_CHAIN)
        serif = self._pick_first_installed(UBAC_SERIF_CHAIN)
        mono = self._pick_first_installed(UBAC_MONO_CHAIN)
        emoji = self._pick_first_installed(UBAC_EMOJI_CHAIN)

        # Build the full Ubac multi-language rule table: English stays System Default (SF Pro),
        # while all 21 additional language/script profiles get their Apple/Noto Ubac defaults.
        rules: list[LanguageFontRule] = [LanguageFontRule(lang_code="en")]
        for code, chain in UBAC_DEFAULT_LANGUAGE_FALLBACKS.items():
            if code in ("en", "mr", "ne", "uk"):
                continue
            rules.append(LanguageFontRule(lang_code=code, sans_family=chain[0]))
        self.save_language_rules(rules)
        self.save_emoji_family(emoji)

        prebuilt_rep = self._install_prebuilt_ubac_compiled(iface, serif, mono, rules)
        res = self.apply_system_fonts(
            interface_family=iface,
            interface_size=11.0,
            document_family=serif,
            document_size=11.0,
            monospace_family=mono,
            monospace_size=11.0,
            emoji_family=emoji,
            sync_browsers=sync_browsers,
            create_snapshot=create_snapshot,
            compile_unified=(prebuilt_rep is None),
        )
        if prebuilt_rep is not None and res.compile_report is None:
            res.compile_report = prebuilt_rep
        return res

    # ------------------------------------------------------------------
    # Emoji Font Selection & Open-Source Emoji Downloader
    # ------------------------------------------------------------------
    def list_emoji_packs(self) -> list[EmojiPackEntry]:
        return list(EMOJI_PACK_CATALOG)

    def list_installed_emoji_fonts(self) -> list[InstalledFontFamily]:
        return [
            f
            for f in self.list_installed_fonts()
            if "emoji" in f.family.lower() or "emoji" in str(f.sample_file).lower()
        ]

    def _resolve_emoji_download_url(self, pack: EmojiPackEntry) -> tuple[str, str]:
        if pack.source_kind == "fontsource":
            dummy = OpenFontCatalogEntry(
                id=pack.repo_or_id,
                family=pack.family,
                category="display",
                license=pack.license,
                subsets=("emoji",),
                weights=(400,),
                source_type="google",
            )
            urls = self._resolve_open_font_download_urls(dummy)
            return urls[0]

        api_url = f"https://api.github.com/repos/{pack.repo_or_id}/releases/latest"
        try:
            req = urllib.request.Request(api_url, headers=_HTTP_HEADERS)
            with urllib.request.urlopen(req, timeout=12) as resp:
                rel = json.load(resp)
            for asset in rel.get("assets", []):
                name = str(asset.get("name", ""))
                dl = str(asset.get("browser_download_url", ""))
                if dl.startswith("https://") and pack.asset_pattern in name:
                    return name, dl
        except Exception as exc:
            raise InvalidFontError(pack.family, f"Unable to resolve emoji release asset: {exc}") from exc

        raise InvalidFontError(pack.family, f"Emoji asset matching '{pack.asset_pattern}' not found")

    def download_and_install_emoji_pack(
        self,
        pack: EmojiPackEntry,
        on_progress: Callable[[str], None] | None = None,
    ) -> tuple[InstalledFontFamily, Path]:
        """Download an emoji .ttf or release .zip (Apple Color Emoji, Twemoji, OpenMoji, Blobmoji, Noto) and install it."""
        if on_progress:
            on_progress(f"Resolving {pack.family} release...")
        fname, url = self._resolve_emoji_download_url(pack)

        slug = slugify_font_name(pack.family)
        dest_dir = self.user_fonts_root / "emoji" / slug
        dest_dir.mkdir(parents=True, exist_ok=True)
        written_files: list[Path] = []

        if on_progress:
            on_progress(f"Downloading {pack.family}...")
        req = urllib.request.Request(url, headers={"User-Agent": "Ubac/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw_bytes = resp.read()

        if fname.lower().endswith(".zip"):
            with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tf:
                tmp_zip = Path(tf.name)
                tf.write(raw_bytes)
            try:
                with zipfile.ZipFile(tmp_zip, "r") as zf:
                    for info in zf.infolist():
                        norm = os.path.normpath(info.filename)
                        if info.filename.startswith("/") or norm.startswith("..") or info.is_dir():
                            continue
                        if Path(info.filename).suffix.lower() in SUPPORTED_FONT_EXTENSIONS:
                            out_p = dest_dir / Path(info.filename).name
                            with zf.open(info, "r") as rfh, out_p.open("wb") as wfh:
                                shutil.copyfileobj(rfh, wfh)
                            if self._is_valid_font_binary(out_p):
                                written_files.append(out_p)
                            else:
                                out_p.unlink(missing_ok=True)
            finally:
                tmp_zip.unlink(missing_ok=True)
        else:
            if len(raw_bytes) >= 256 and any(raw_bytes[:4].startswith(p) for p in _FONT_MAGIC_PREFIXES):
                out_p = dest_dir / Path(fname).name
                out_p.write_bytes(raw_bytes)
                written_files.append(out_p)

        if not written_files:
            raise InvalidFontError(pack.family, "Downloaded emoji archive contained no valid font binaries")

        (dest_dir / "LICENSE.txt").write_text(
            f"{pack.family} - License: {pack.license}\nInstalled via Ubac Emoji Store.\n",
            encoding="utf-8",
        )
        if on_progress:
            on_progress("Updating OS font cache...")
        self.refresh_font_cache(self.user_fonts_root)

        # Detect exact font family string reported by Fontconfig (zip packages like
        # OpenMoji or Twemoji may declare e.g. 'OpenMoji Color' vs 'OpenMoji') and
        # register a Fontconfig alias when they differ while keeping canonical pack.family.
        resolved_family = pack.family
        try:
            out = subprocess.check_output(
                ["fc-query", "--format=%{family[0]}\n", str(written_files[0])],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=8,
            ).strip()
            if out:
                resolved_family = out.splitlines()[0].split(",")[0].strip() or pack.family
        except Exception:
            pass

        if resolved_family.lower() != pack.family.lower():
            alias_conf = self.fontconfig_dir / "98-ubac-emoji-pack.conf"
            alias_conf.parent.mkdir(parents=True, exist_ok=True)
            alias_conf.write_text(
                '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n'
                "<fontconfig>\n"
                f"  <alias>\n    <family>{escape(pack.family)}</family>\n"
                f"    <prefer><family>{escape(resolved_family)}</family></prefer>\n  </alias>\n"
                "</fontconfig>\n",
                encoding="utf-8",
            )
            self.refresh_font_cache(self.user_fonts_root)

        self.save_emoji_family(pack.family)

        all_fonts = self.list_installed_fonts(force_refresh=True)
        matched = next(
            (f for f in all_fonts if f.family.lower() == pack.family.lower()),
            InstalledFontFamily(
                family=pack.family,
                slug=slug,
                styles=["Regular"],
                sample_file=written_files[0],
                source="ubac-custom",
                category="sans-serif",
                langs={"und-zsye"},
                file_paths=written_files,
            ),
        )
        return matched, dest_dir

    # ------------------------------------------------------------------
    # Full Reset to Ubuntu Defaults
    # ------------------------------------------------------------------
    def reset_all_to_defaults(self, remove_custom_fonts: bool = False) -> list[str]:
        actions: list[str] = []
        for schema_id, key in (
            (SCHEMA_INTERFACE, "font-name"),
            (SCHEMA_INTERFACE, "document-font-name"),
            (SCHEMA_INTERFACE, "monospace-font-name"),
            (SCHEMA_INTERFACE, "font-antialiasing"),
            (SCHEMA_INTERFACE, "font-hinting"),
            (SCHEMA_INTERFACE, "text-scaling-factor"),
            (SCHEMA_WM_PREFS, "titlebar-font"),
        ):
            if self._gs.reset_key(schema_id, key):
                actions.append(f"reset {schema_id} {key}")

        if self.fontconfig_file.exists():
            self.fontconfig_file.unlink(missing_ok=True)
            actions.append(f"removed {self.fontconfig_file}")
        if self.overrides_config_path.exists():
            self.overrides_config_path.unlink(missing_ok=True)
            actions.append(f"removed {self.overrides_config_path}")

        for cdir in (
            self.compiled_fonts_root,
            self.compiled_fonts_root.parent / ".ubac-compiled-staging",
            self.compiled_fonts_root.parent / ".ubac-compiled-prev",
            self.compiled_fonts_root.parent / ".ubac-pretx-compiled",
            self.font_parts_cache_dir,
        ):
            if cdir.is_dir():
                shutil.rmtree(cdir, ignore_errors=True)
                actions.append(f"removed {cdir}")

        if remove_custom_fonts and self.user_fonts_root.is_dir():
            shutil.rmtree(self.user_fonts_root, ignore_errors=True)
            actions.append(f"removed {self.user_fonts_root}")

        reverted = self.revert_browser_fonts()
        if reverted:
            actions.append(f"reverted fonts on {reverted} browser profiles")

        self.refresh_font_cache()
        return actions
