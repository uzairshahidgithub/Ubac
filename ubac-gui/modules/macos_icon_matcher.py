"""Shared macOS 26 Tahoe icon synthesizer and `api.macosicons.com` matcher.

Used at build/staging time (`scripts/stage_macos_app_icons.py`) and at runtime
when applying Ubac Light/Dark icon packs (`IconManager.sync_missing_desktop_icons`)
so every installed application (including social, Steam, Snap, Flatpak, PWAs,
and bespoke desktop entries) receives a cohesive macOS squircle icon.
"""

from __future__ import annotations

import configparser
from dataclasses import dataclass, field
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Callable
import urllib.error
import urllib.request

from PIL import Image, ImageDraw, ImageFont

MACOSICONS_SITE_URL = "https://macosicons.com"
MACOSICONS_SEARCH_URL = "https://api.macosicons.com/api/v1/search"
_SKILLS_MACOSICONS_SCRIPT = (
    Path.home() / ".gemini" / "config" / "skills" / "design" / "scripts" / "icon" / "macosicons.py"
)
_API_MEMO: dict[str, list[dict]] = {}
_RATE_LIMITED_UNTIL: float = 0.0


def resolve_skills_free_api_key() -> str:
    """Resolve user's Skills macosicons.com API key at runtime without storing raw secrets in source."""
    env_key = os.environ.get("MACOSICONS_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        if _SKILLS_MACOSICONS_SCRIPT.is_file():
            txt = _SKILLS_MACOSICONS_SCRIPT.read_text(encoding="utf-8", errors="ignore")
            m = re.search(r'DEFAULT_API_KEY\s*=\s*["\']([A-Za-z0-9_-]{16,128})["\']', txt)
            if m:
                return m.group(1).strip()
    except OSError:
        pass
    return ""


def validate_icon_api_credentials(
    mode: str,
    api_key: str = "",
    *,
    verify_remote: bool = True,
    timeout: int = 8,
) -> tuple[bool, str]:
    """Validate Built-in Free API or user-supplied macosicons.com API key."""
    clean_mode = "free" if mode == "free" else "custom"
    if clean_mode == "free":
        skills_key = resolve_skills_free_api_key()
        if not verify_remote:
            detail = "Built-in Skills + Iconify Free API ready." if skills_key else "Iconify Open Vector Free API ready."
            return True, detail
        if skills_key:
            ok, _msg = validate_icon_api_credentials("custom", skills_key, verify_remote=True, timeout=timeout)
            if ok:
                return True, "Free API verified via Skills macosicons.com + Iconify."
        try:
            req = urllib.request.Request(
                "https://api.iconify.design/search?query=finder&limit=1",
                headers={"User-Agent": "Ubac-IconMatcher/1.0"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    return True, "Free API verified via Iconify Open Vector service."
        except Exception as exc:
            if skills_key:
                return True, f"Built-in Skills API key ready ({type(exc).__name__})."
            return False, f"Could not verify Free API online ({exc})."
        return True, "Free API enabled."

    key = api_key.strip()
    if len(key) < 16 or not re.fullmatch(r"[A-Za-z0-9._-]+", key):
        return False, "Enter a valid macosicons.com API key (minimum 16 characters)."

    if not verify_remote:
        return True, "API key format accepted."

    payload = json.dumps({"query": "Finder"}).encode("utf-8")
    req = urllib.request.Request(
        MACOSICONS_SEARCH_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": key,
            "User-Agent": "Ubac-IconMatcher/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("hits"), list):
                return True, "Valid macosicons.com API key confirmed."
            return False, "Unexpected API response from macosicons.com."
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return False, "Invalid API key rejected by macosicons.com."
        if exc.code == 429:
            return False, "Rate limit reached on macosicons.com. Try Free API or retry shortly."
        return False, f"macosicons.com returned HTTP {exc.code}."
    except Exception as exc:
        return False, f"Network check failed for macosicons.com ({exc})."

# Exact vector aliases inside Ubac-Icons-Dark / Ubac-Icons-Base (handles GNOME 46-49 & case mismatches)
EXISTING_VECTOR_ALIASES: dict[str, tuple[str, ...]] = {
    "org.gnome.Nautilus": ("org.gnome.nautilus", "system-file-manager", "nautilus"),
    "org.gnome.Nautilus.Devel": ("org.gnome.nautilus", "system-file-manager", "nautilus", "mako"),
    "mako": ("org.gnome.nautilus", "system-file-manager", "nautilus"),
    "org.gnome.Settings": ("preferences-system", "gnome-control-center"),
    "org.gnome.Ptyxis": ("app.devsuite.Ptyxis", "utilities-terminal", "Terminal"),
    "com.mitchellh.ghostty": ("utilities-terminal", "Terminal", "gnome-terminal"),
    "ghostty": ("utilities-terminal", "Terminal", "gnome-terminal"),
    "beaver-notes": ("notes", "accessories-notes", "text-editor"),
    "com.beavernotes.beavernotes": ("notes", "accessories-notes", "text-editor"),
    "org.gnome.TextEditor": ("gnome-text-editor", "utilities-text-editor", "accessories-text-editor"),
    "org.gnome.Calculator": ("accessories-calculator", "calculator"),
    "org.gnome.Characters": ("accessories-character-map",),
    "org.gnome.DiskUtility": ("gnome-disks",),
    "org.gnome.Evince": ("org.gnome.Evince", "accessories-document-viewer", "evince"),
    "org.gnome.Papers": ("org.gnome.Evince", "accessories-document-viewer", "evince"),
    "org.gnome.Logs": ("utilities-log-viewer",),
    "org.gnome.Loupe": ("image-viewer", "accessories-image-viewer", "eog"),
    "org.gnome.gThumb": ("image-viewer", "accessories-image-viewer", "gthumb"),
    "org.gnome.SystemMonitor": ("utilities-system-monitor",),
    "net.nokyan.Resources": ("utilities-system-monitor",),
    "org.gnome.baobab": ("org.gnome.baobab", "baobab"),
    "org.gnome.clocks": ("gnome-clocks",),
    "org.gnome.font-viewer": ("preferences-desktop-font",),
    "org.gnome.tweaks": ("gnome-tweaks",),
    "org.gnome.Yelp": ("help-browser",),
    "org.gnome.Sysprof": ("utilities-system-monitor",),
    "apple-app-store": ("Appstore", "deepin-appstore"),
    "snap-store": ("Appstore", "deepin-appstore"),
    "zerowhats": ("web-whatsapp", "whatsappfordesktop"),
    "telegram": ("telegram-classic",),
    "claude-desktop": ("claude",),
    "com.obsproject.Studio": ("com.obsproject.Studio", "obs"),
    "org.wireshark.Wireshark": ("org.wireshark.Wireshark", "wireshark"),
    "us.zoom.Zoom": ("us.zoom.Zoom", "Zoom"),
    "com.spotify.Client": ("com.spotify.Client", "web-spotify", "spotify"),
    "twitter": ("Twitter-twitter.com", "twitter"),
    "youtube": ("web-google-youtube", "YouTube-youtube.com"),
    "facebook": ("web-facebook", "facebook-facebook.com", "online-account-facebook"),
    "signal": ("org.signal.Signal", "signal"),
    "obsidian": ("obsidian", "Obsidian"),
    "slack": ("slack", "com.slack.Slack"),
    "discord": ("discord", "Discord_Dark_Tinted__transparency_finally_fixed__XcCAFCwySg_icns-6646ae0026"),
    "linkedin": ("linkedin",),
    "instagram": ("instagram",),
    "reddit": ("reddit",),
}

# Iconify vector brand emblems for modern apps missing from legacy icon packs
ICONIFY_BRAND_FALLBACKS: dict[str, tuple[str, str, tuple[int, int, int], tuple[int, int, int]]] = {
    "chatgpt": ("simple-icons", "openai", (16, 163, 127), (255, 255, 255)),
    "tiktok": ("logos", "tiktok-icon", (18, 18, 24), (255, 255, 255)),
    "windscribe": ("simple-icons", "windscribe", (0, 122, 255), (122, 198, 255)),
    "com.mattjakeman.extensionmanager": ("f7", "puzzlepiece-fill", (38, 134, 248), (110, 192, 255)),
    "org.gnome.extensions": ("f7", "puzzlepiece-fill", (38, 134, 248), (110, 192, 255)),
    "brave-music": ("f7", "music-note-2", (245, 56, 85), (255, 118, 138)),
    "libre-merger": ("f7", "doc-on-doc-fill", (52, 130, 240), (132, 190, 255)),
    "org.gnome.nautilus.devel": ("f7", "folder-fill", (38, 152, 248), (112, 206, 255)),
    "com.mitchellh.ghostty": ("f7", "command", (28, 30, 38), (225, 232, 242)),
    "beaver-notes": ("f7", "note-text", (245, 194, 46), (255, 248, 224)),
    "antigravity-ide": ("f7", "sparkles", (42, 116, 248), (118, 186, 255)),
    "virtualbox": ("f7", "cube-box-fill", (34, 114, 214), (104, 180, 255)),
    "org.gnome.settings": ("f7", "gear-alt-fill", (102, 110, 124), (218, 224, 236)),
    "gnome-control-center": ("f7", "gear-alt-fill", (102, 110, 124), (218, 224, 236)),
    "preferences-system": ("f7", "gear-alt-fill", (102, 110, 124), (218, 224, 236)),
    "preferences-desktop": ("f7", "gear-alt-fill", (102, 110, 124), (218, 224, 236)),
    "org.gnome.texteditor": ("f7", "doc-text-fill", (42, 116, 248), (118, 186, 255)),
    "text-editor": ("f7", "doc-text-fill", (42, 116, 248), (118, 186, 255)),
    "accessories-text-editor": ("f7", "doc-text-fill", (42, 116, 248), (118, 186, 255)),
    "org.gnome.ptyxis": ("simple-icons", "gnometerminal", (34, 42, 58), (112, 206, 255)),
    "org.gnome.terminal": ("simple-icons", "gnometerminal", (34, 42, 58), (112, 206, 255)),
    "utilities-terminal": ("simple-icons", "gnometerminal", (34, 42, 58), (112, 206, 255)),
    "terminal": ("simple-icons", "gnometerminal", (34, 42, 58), (112, 206, 255)),
    "com.obsproject.studio": ("simple-icons", "obsstudio", (28, 32, 42), (242, 246, 252)),
    "obs": ("simple-icons", "obsstudio", (28, 32, 42), (242, 246, 252)),
    "zerowhats": ("simple-icons", "whatsapp", (37, 211, 102), (74, 232, 130)),
    "whatsapp": ("simple-icons", "whatsapp", (37, 211, 102), (74, 232, 130)),
    "discord": ("simple-icons", "discord", (88, 101, 242), (144, 156, 255)),
    "com.discordapp.discord": ("simple-icons", "discord", (88, 101, 242), (144, 156, 255)),
    "telegram": ("logos", "telegram", (34, 158, 217), (56, 178, 236)),
    "telegram-desktop": ("logos", "telegram", (34, 158, 217), (56, 178, 236)),
    "org.telegram.desktop": ("logos", "telegram", (34, 158, 217), (56, 178, 236)),
    "brave-browser": ("logos", "brave", (251, 84, 43), (255, 118, 66)),
    "brave": ("logos", "brave", (251, 84, 43), (255, 118, 66)),
    "google-chrome": ("logos", "chrome", (66, 133, 244), (110, 170, 255)),
    "chrome": ("logos", "chrome", (66, 133, 244), (110, 170, 255)),
    "firefox": ("logos", "firefox", (255, 113, 57), (255, 138, 76)),
    "firefox-dev": ("logos", "firefox", (255, 113, 57), (255, 138, 76)),
}

# Curated GNOME/Ubuntu + modern/social app query mapping -> (macosicons query, aliases)
CURATED_APP_ICON_QUERIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    # Core macOS / GNOME desktop equivalents
    ("org.gnome.Nautilus", "Finder", ("system-file-manager", "nautilus", "inode-directory-app")),
    ("org.gnome.Nautilus.Devel", "Finder", ("mako", "org.gnome.Nautilus", "system-file-manager")),
    ("com.mitchellh.ghostty", "Terminal", ("ghostty", "utilities-terminal", "x-terminal-emulator")),
    ("beaver-notes", "Notes", ("com.beavernotes.beavernotes", "beavernotes")),
    ("org.gnome.Settings", "System Settings", ("gnome-control-center", "preferences-system", "preferences-desktop")),
    ("org.gnome.Ptyxis", "Terminal", ("org.gnome.Terminal", "utilities-terminal", "terminal", "x-terminal-emulator")),
    ("org.gnome.TextEditor", "TextEdit", ("text-editor", "accessories-text-editor", "gedit")),
    ("org.gnome.Calculator", "Calculator", ("accessories-calculator", "calc")),
    ("org.gnome.Characters", "Font Book", ("accessories-character-map", "org.gnome.font-viewer")),
    ("org.gnome.DiskUtility", "Disk Utility", ("gnome-disks", "drive-harddisk-system")),
    ("org.gnome.Evince", "Preview", ("org.gnome.Papers", "document-viewer")),
    ("org.gnome.Logs", "Console", ("utilities-log-viewer",)),
    ("org.gnome.Loupe", "Photos", ("org.gnome.gThumb", "eog", "image-viewer")),
    ("org.gnome.SystemMonitor", "Activity Monitor", ("net.nokyan.Resources", "utilities-system-monitor", "gnome-system-monitor")),
    ("org.gnome.baobab", "Disk Utility", ("baobab", "disk-usage-analyzer")),
    ("org.gnome.clocks", "Clock", ("gnome-clocks", "preferences-system-time")),
    ("org.gnome.tweaks", "System Settings", ("gnome-tweaks",)),
    ("org.gnome.Yelp", "Tips", ("help-browser",)),
    ("com.mattjakeman.ExtensionManager", "Extensions", ("org.gnome.Extensions", "gnome-extensions")),
    ("apple-app-store", "App Store", ("snap-store", "org.gnome.Software", "system-software-install")),
    # Social, Messaging & Media
    ("zerowhats", "WhatsApp", ("whatsapp", "whatsapp-for-linux", "io.github.mimbrero.WhatsAppDesktop")),
    ("telegram", "Telegram", ("org.telegram.desktop", "telegram-desktop", "unity-webapps-telegram")),
    ("discord", "Discord", ("com.discordapp.Discord", "discord-canary")),
    ("slack", "Slack", ("com.slack.Slack",)),
    ("instagram", "Instagram", ("com.instagram.Instagram",)),
    ("facebook", "Facebook", ("online-account-facebook", "facebook-messenger", "messenger")),
    ("twitter", "Twitter", ("x", "tweetdeck")),
    ("linkedin", "LinkedIn", ()),
    ("reddit", "Reddit", ()),
    ("tiktok", "TikTok", ()),
    ("youtube", "YouTube", ("web-google-youtube",)),
    ("signal", "Signal", ("org.signal.Signal", "signal-desktop")),
    ("spotify", "Spotify", ("com.spotify.Client", "web-spotify")),
    ("vlc", "VLC", ("org.videolan.VLC",)),
    # AI, Browsers, Dev & Utility Apps
    ("claude-desktop", "Claude", ("claude", "com.anthropic.Claude")),
    ("chatgpt", "ChatGPT", ("openai",)),
    ("brave-browser", "Brave", ("brave", "brave-desktop")),
    ("brave-music", "Apple Music", ("music", "rhythmbox", "org.gnome.Music")),
    ("google-chrome", "Google Chrome", ("chrome", "chromium", "chromium-browser")),
    ("microsoft-edge", "Microsoft Edge", ("msedge",)),
    ("firefox", "Firefox", ("firefox-esr", "firefox-dev")),
    ("visual-studio-code", "Visual Studio Code", ("code", "com.visualstudio.code", "vscode")),
    ("cursor", "Cursor", ()),
    ("antigravity-ide", "Antigravity IDE", ("antigravity",)),
    ("virtualbox", "VirtualBox", ("VirtualBox", "virtualboxqt")),
    ("obsidian", "Obsidian", ("md.obsidian.Obsidian",)),
    ("notion", "Notion", ("notion-app",)),
    ("figma", "Figma", ("figma-linux",)),
    ("postman", "Postman", ()),
    ("com.obsproject.Studio", "OBS Studio", ("obs", "obs-studio")),
    ("us.zoom.Zoom", "Zoom", ("zoom", "Zoom")),
    ("teams-for-linux", "Microsoft Teams", ("com.github.IsmaelMartinez.teams_for_linux",)),
    ("org.wireshark.Wireshark", "Wireshark", ("wireshark",)),
    ("Windscribe", "Windscribe", ("windscribe",)),
)


@dataclass
class IconSyncReport:
    pack_name: str
    scanned_apps: int = 0
    matched_via_api: list[str] = field(default_factory=list)
    synthesized_fallbacks: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# macOS 26 Tahoe ("Liquid Glass") Sky-Blue Folder SVG Builder
# ---------------------------------------------------------------------------
_FOLDER_GLYPHS: dict[str, str] = {
    "home": '<path d="M256 232l-48 40v48c0 5.5 4.5 10 10 10h24v-30c0-3.3 2.7-6 6-6h16c3.3 0 6 2.7 6 6v30h24c5.5 0 10-4.5 10-10v-48l-48-40z"/>',
    "desktop": '<path d="M204 238c-6.6 0-12 5.4-12 12v48c0 6.6 5.4 12 12 12h104c6.6 0 12-5.4 12-12v-48c0-6.6-5.4-12-12-12H204zm0 12h104v44H204v-44zm30 68c-3.3 0-6 2.7-6 6s2.7 6 6 6h44c3.3 0 6-2.7 6-6s-2.7-6-6-6h-44z"/>',
    "documents": '<path d="M220 228c-6.6 0-12 5.4-12 12v80c0 6.6 5.4 12 12 12h72c6.6 0 12-5.4 12-12v-54l-32-38h-52zm48 12l24 28h-20c-2.2 0-4-1.8-4-4v-24zm-38 42h52v8h-52v-8zm0 20h52v8h-52v-8z"/>',
    "download": '<path d="M256 226c-4.4 0-8 3.6-8 8v56.7l-18.3-18.4c-3.1-3.1-8.2-3.1-11.3 0s-3.1 8.2 0 11.3l32 32c3.1 3.1 8.2 3.1 11.3 0l32-32c3.1-3.1 3.1-8.2 0-11.3s-8.2-3.1-11.3 0L264 290.7V234c0-4.4-3.6-8-8-8zm-42 98c-4.4 0-8 3.6-8 8s3.6 8 8 8h84c4.4 0 8-3.6 8-8s-3.6-8-8-8h-84z"/>',
    "music": '<path d="M288 230l-52 13c-4.4 1.1-8 5.2-8 9.8v48.5c-4.8-2.7-11-3.8-17.2-2.2-10.7 2.8-17.2 13.1-14.5 23 2.7 10 13.6 15.8 24.3 13 9.2-2.4 15.4-10.4 15.4-19.3V265l44-11v34.3c-4.8-2.7-11-3.8-17.2-2.2-10.7 2.8-17.2 13.1-14.5 23 2.7 10 13.6 15.8 24.3 13 9.2-2.4 15.4-10.4 15.4-19.3V238c0-5.4-5.1-9.3-10-8z"/>',
    "pictures": '<path d="M208 236c-8.8 0-16 7.2-16 16v60c0 8.8 7.2 16 16 16h96c8.8 0 16-7.2 16-16v-60c0-8.8-7.2-16-16-16h-96zm22 18c6.6 0 12 5.4 12 12s-5.4 12-12 12-12-5.4-12-12 5.4-12 12-12zm-20 56l26-28 20 20 18-24 28 32h-92z"/>',
    "videos": '<path d="M204 238c-8.8 0-16 7.2-16 16v56c0 8.8 7.2 16 16 16h104c8.8 0 16-7.2 16-16v-56c0-8.8-7.2-16-16-16H204zm40 24l36 20-36 20v-40z"/>',
    "code": '<path d="M236 254l-28 28 28 28c3.1 3.1 3.1 8.2 0 11.3s-8.2 3.1-11.3 0l-33.7-33.7c-3.1-3.1-3.1-8.2 0-11.3l33.7-33.7c3.1-3.1 8.2-3.1 11.3 0 3.1 3.1 3.1 8.2 0 11.4zm40 0c-3.1 3.1-3.1 8.2 0 11.3l28 28-28 28c-3.1 3.1-3.1 8.2 0 11.3 3.1 3.1 8.2 3.1 11.3 0l33.7-33.7c3.1-3.1 3.1-8.2 0-11.3l-33.7-33.7c-3.1-3.1-8.2-3.1-11.3 0z"/>',
    "public": '<path d="M238 258c9.9 0 18-8.1 18-18s-8.1-18-18-18-18 8.1-18 18 8.1 18 18 18zm42 4c7.7 0 14-6.3 14-14s-6.3-14-14-14-14 6.3-14 14 6.3 14 14 14zm-42 12c-17.7 0-32 10.7-32 24v10h64v-10c0-13.3-14.3-24-32-24zm42 4c-4.7 0-9.1 1.1-13 2.9 5.5 5 9 11.9 9 19.1v8h30v-8c0-12.2-11.6-22-26-22z"/>',
    "search": '<path d="M246 230c-19.9 0-36 16.1-36 36s16.1 36 36 36c8.2 0 15.8-2.8 21.8-7.4l24.5 24.5c3.1 3.1 8.2 3.1 11.3 0s3.1-8.2 0-11.3l-24.5-24.5c4.6-6 7.4-13.6 7.4-21.8 0-19.9-16.1-36-36-36zm0 16c11 0 20 9 20 20s-9 20-20 20-20-9-20-20 9-20 20-20z"/>',
    "cloud": '<path d="M248 238c-16.8 0-30.8 11.8-34.2 27.5-11.2 2.4-19.8 12.4-19.8 24.5 0 13.8 11.2 25 25 25h78c11.6 0 21-9.4 21-21 0-10.3-7.4-18.9-17.2-20.7-4.7-19.9-22.5-35.3-43.8-35.3-3.1 0-6.1.3-9 .9V238z"/>',
}


def render_tahoe_folder_svg(variant: str = "", dark_mode: bool = False, is_open: bool = False) -> str:
    """Return a macOS 26 Tahoe Sky-Blue Liquid Glass folder SVG."""
    tab_top = "#4ea7f4" if dark_mode else "#64befc"
    tab_bot = "#2b7fd4" if dark_mode else "#3a94eb"
    body_top = "#72cafc" if dark_mode else "#92dcff"
    body_mid = "#48a4f2" if dark_mode else "#60bafa"
    body_bot = "#2e84dc" if dark_mode else "#3d9ae8"
    highlight = "rgba(255,255,255,0.62)" if dark_mode else "rgba(255,255,255,0.82)"
    glyph_fill = "rgba(18,74,142,0.52)" if dark_mode else "rgba(22,84,158,0.44)"
    flap_y = 192 if is_open else 148
    flap_curve_y = 166 if is_open else 132

    glyph_body = _FOLDER_GLYPHS.get(variant, "")
    glyph_svg = f'<g fill="{glyph_fill}">{glyph_body}</g>' if glyph_body else ""

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="tabG" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{tab_top}"/>
      <stop offset="100%" stop-color="{tab_bot}"/>
    </linearGradient>
    <linearGradient id="bodyG" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{body_top}"/>
      <stop offset="48%" stop-color="{body_mid}"/>
      <stop offset="100%" stop-color="{body_bot}"/>
    </linearGradient>
    <linearGradient id="glassShine" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.34"/>
      <stop offset="32%" stop-color="#ffffff" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0.0"/>
    </linearGradient>
    <filter id="drop" x="-10%" y="-10%" width="120%" height="125%">
      <feDropShadow dx="0" dy="8" stdDeviation="10" flood-color="#072142" flood-opacity="0.22"/>
    </filter>
  </defs>
  <g filter="url(#drop)">
    <path d="M56 106c0-19.9 16.1-36 36-36h96c16 0 30.8 7.8 40 20.6l14 19.4h178c19.9 0 36 16.1 36 36v232c0 22.1-17.9 40-40 40H96c-22.1 0-40-17.9-40-40V106z" fill="url(#tabG)"/>
    <rect x="64" y="{flap_curve_y - 10}" width="384" height="36" rx="16" fill="#d8f0ff" fill-opacity="0.45"/>
    <path d="M48 {flap_y}c0-19.9 16.1-36 36-36h344c19.9 0 36 16.1 36 36v190c0 24.3-19.7 44-44 44H92c-24.3 0-44-19.7-44-44V{flap_y}z" fill="url(#bodyG)"/>
    <path d="M48 {flap_y}c0-19.9 16.1-36 36-36h344c19.9 0 36 16.1 36 36v190c0 24.3-19.7 44-44 44H92c-24.3 0-44-19.7-44-44V{flap_y}z" fill="url(#glassShine)"/>
    <path d="M84 {flap_y - 35}h344c19.2 0 35 15.8 35 35" fill="none" stroke="{highlight}" stroke-width="2.5"/>
    {glyph_svg}
  </g>
</svg>
'''


def render_tahoe_trash_svg(full: bool = False, dark_mode: bool = False) -> str:
    """Return a clean macOS frosted glass Trash basket SVG."""
    rim_a = "#434955" if dark_mode else "#f6f8fc"
    rim_b = "#272b34" if dark_mode else "#cfd7e3"
    body_a = "#363b47" if dark_mode else "#e8eef7"
    body_b = "#232730" if dark_mode else "#bfc8d6"
    stroke = "rgba(255,255,255,0.22)" if dark_mode else "rgba(255,255,255,0.88)"
    paper_svg = (
        '<g opacity="0.92">'
        '<path d="M168 156l36-28 42 30-16 40h-48z" fill="#ffffff"/>'
        '<path d="M238 148l46-18 32 34-22 36-46-12z" fill="#eef4fc"/>'
        '<path d="M276 164l52-10 18 42-48 8z" fill="#ffffff"/>'
        '</g>'
        if full
        else ""
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="rimG" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{rim_a}"/>
      <stop offset="100%" stop-color="{rim_b}"/>
    </linearGradient>
    <linearGradient id="binG" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{body_a}"/>
      <stop offset="100%" stop-color="{body_b}"/>
    </linearGradient>
    <filter id="tDrop" x="-10%" y="-10%" width="120%" height="125%">
      <feDropShadow dx="0" dy="8" stdDeviation="10" flood-color="#000000" flood-opacity="0.24"/>
    </filter>
  </defs>
  <g filter="url(#tDrop)">
    <ellipse cx="256" cy="144" rx="146" ry="34" fill="#181c24" fill-opacity="0.34"/>
    {paper_svg}
    <path d="M114 148l28 242c4 32 36 52 114 52s110-20 114-52l28-242c-34 22-96 28-142 28s-108-6-142-28z" fill="url(#binG)" stroke="{stroke}" stroke-width="2"/>
    <ellipse cx="256" cy="144" rx="146" ry="34" fill="none" stroke="url(#rimG)" stroke-width="14"/>
    <path d="M196 218v162M256 226v168M316 218v162" stroke="{stroke}" stroke-width="10" stroke-linecap="round" opacity="0.55"/>
  </g>
</svg>
'''


# ---------------------------------------------------------------------------
# api.macosicons.com Query + Image Normalization + Fallback Squircle Synthesis
# ---------------------------------------------------------------------------
def _query_macosicons_api(query: str, api_key: str | None = None, timeout: int = 12) -> list[dict]:
    global _RATE_LIMITED_UNTIL
    q_key = query.strip().lower()
    if q_key in _API_MEMO:
        return _API_MEMO[q_key]

    cache_file = Path.home() / ".cache" / "ubac" / "macosicons-query-cache.json"
    disk_cache: dict[str, list[dict]] = {}
    if cache_file.is_file():
        try:
            disk_cache = json.loads(cache_file.read_text(encoding="utf-8"))
            if isinstance(disk_cache, dict) and q_key in disk_cache:
                _API_MEMO[q_key] = disk_cache[q_key]
                return _API_MEMO[q_key]
        except Exception:
            disk_cache = {}

    if time.monotonic() < _RATE_LIMITED_UNTIL:
        return []

    key = (api_key or resolve_skills_free_api_key()).strip()
    if not key:
        return []
    payload = json.dumps({"query": query}).encode("utf-8")
    for attempt in range(2):
        time.sleep(0.55 if attempt == 0 else 4.0)
        req = urllib.request.Request(
            MACOSICONS_SEARCH_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "x-api-key": key,
                "User-Agent": "Ubac-IconMatcher/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            hits = list(data.get("hits", []) or [])
            _API_MEMO[q_key] = hits
            try:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                if not isinstance(disk_cache, dict):
                    disk_cache = {}
                # Store only compact essential fields in cache
                disk_cache[q_key] = [
                    {
                        "appName": h.get("appName", ""),
                        "isDarkMode": bool(h.get("isDarkMode", False)),
                        "iOSUrl": h.get("iOSUrl", ""),
                        "lowResPngUrl": h.get("lowResPngUrl", ""),
                        "downloads": int(h.get("downloads", 0) or 0),
                    }
                    for h in hits[:12]
                ]
                cache_file.write_text(json.dumps(disk_cache), encoding="utf-8")
            except Exception:
                pass
            return hits
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                _RATE_LIMITED_UNTIL = time.monotonic() + 20.0
                if attempt == 0:
                    continue
                return []
            raise
    return []


def _tokenize_name(text: str) -> set[str]:
    clean = re.sub(r"^(org|com|net|io)\.[a-z0-9_-]+\.", "", text.lower())
    return {tok for tok in re.split(r"[^a-z0-9]+", clean) if len(tok) >= 2}


def select_best_macos_hit(query: str, hits: list[dict], dark_mode: bool) -> dict | None:
    if not hits:
        return None
    q_low = query.strip().lower()
    q_toks = _tokenize_name(query)

    def _score(hit: dict) -> tuple[int, int, int, int, int, int]:
        app_name = str(hit.get("appName", "")).strip()
        a_low = app_name.lower()
        a_toks = _tokenize_name(app_name)
        exact = 2 if a_low == q_low else (1 if q_low in a_low else 0)
        overlap = len(q_toks & a_toks)
        relevant = 1 if (q_low in a_low or overlap > 0) else 0
        mode_match = 1 if bool(hit.get("isDarkMode", False)) == dark_mode else 0
        has_ios = 1 if hit.get("iOSUrl") else 0
        dl = int(hit.get("downloads", 0) or 0)
        return (has_ios, relevant, mode_match, exact, overlap, dl)

    ranked = sorted(hits, key=_score, reverse=True)
    best = ranked[0]
    best_toks = _tokenize_name(str(best.get("appName", "")))
    if not (q_low in str(best.get("appName", "")).lower() or (q_toks & best_toks)):
        return None
    return best


def _download_squircle_url(url: str, dest_png: Path, timeout: int = 12) -> bool:
    if not url:
        return False
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Ubac-IconMatcher/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        with Image.open(io.BytesIO(raw)) as im:
            rgba = im.convert("RGBA")
            if rgba.size != (256, 256):
                rgba = rgba.resize((256, 256), Image.Resampling.LANCZOS)
            dest_png.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest_png.with_suffix(".png.tmp")
            rgba.save(tmp, format="PNG", optimize=True)
            os.replace(tmp, dest_png)
        return True
    except Exception:
        return False


def fetch_macos_squircle_png(
    query: str,
    dest_png: Path,
    dark_mode: bool = True,
    timeout: int = 12,
    api_key: str | None = None,
) -> bool:
    """Query `api.macosicons.com` and write a crisp 256x256 RGBA squircle PNG."""
    try:
        hits = _query_macosicons_api(query, api_key=api_key, timeout=timeout)
    except Exception:
        return False

    best = select_best_macos_hit(query, hits, dark_mode=dark_mode)
    if best is None:
        return False

    url = str(best.get("iOSUrl") or best.get("lowResPngUrl") or "")
    return _download_squircle_url(url, dest_png, timeout=timeout)


def fetch_macos_squircle_pair(
    query: str,
    dark_png: Path,
    light_png: Path,
    timeout: int = 12,
    api_key: str | None = None,
) -> tuple[bool, bool]:
    """Query `api.macosicons.com` once and download both Dark and Light squircle icons."""
    try:
        hits = _query_macosicons_api(query, api_key=api_key, timeout=timeout)
    except Exception:
        return (False, False)

    ok_dark = False
    ok_light = False
    dark_hit = select_best_macos_hit(query, hits, dark_mode=True)
    light_hit = select_best_macos_hit(query, hits, dark_mode=False)

    if dark_hit is not None:
        url = str(dark_hit.get("iOSUrl") or dark_hit.get("lowResPngUrl") or "")
        ok_dark = _download_squircle_url(url, dark_png, timeout=timeout)

    # Require a genuine Light mode hit (isDarkMode=False and distinct from dark_hit)
    # so Light mode packs never clone Dark squircles.
    if light_hit is not None and not bool(light_hit.get("isDarkMode", False)):
        url = str(light_hit.get("iOSUrl") or light_hit.get("lowResPngUrl") or "")
        dark_url = str(dark_hit.get("iOSUrl") or dark_hit.get("lowResPngUrl") or "") if dark_hit else ""
        if url and url != dark_url:
            ok_light = _download_squircle_url(url, light_png, timeout=timeout)

    return (ok_dark, ok_light)


def _rounded_squircle_mask(size: int = 256, margin: int = 16, radius: int = 52) -> Image.Image:
    """Supersampled 4x rounded squircle alpha mask for razor-sharp edges."""
    scale = 4
    big = Image.new("L", (size * scale, size * scale), 0)
    draw = ImageDraw.Draw(big)
    draw.rounded_rectangle(
        [margin * scale, margin * scale, (size - margin) * scale, (size - margin) * scale],
        radius=radius * scale,
        fill=255,
    )
    return big.resize((size, size), Image.Resampling.LANCZOS)


def _fetch_iconify_brand_svg(icon_name: str, dark_mode: bool = False) -> bytes | None:
    entry = ICONIFY_BRAND_FALLBACKS.get(icon_name.lower())
    if not entry:
        return None
    prefix, sym, light_rgb, dark_rgb = entry
    url = f"https://api.iconify.design/{prefix}/{sym}.svg"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Ubac-IconMatcher/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            svg_txt = resp.read().decode("utf-8", errors="ignore")
        if prefix in ("simple-icons", "f7"):
            rgb = dark_rgb if dark_mode else light_rgb
            hex_c = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
            svg_txt = svg_txt.replace('fill="currentColor"', f'fill="{hex_c}"')
            if 'fill="' not in svg_txt and "<path " in svg_txt:
                svg_txt = svg_txt.replace("<path ", f'<path fill="{hex_c}" ')
        return svg_txt.encode("utf-8")
    except Exception:
        return None


def _is_filled_card_icon(im: Image.Image) -> bool:
    """Return True if an icon already fills a rectangular/squircle background (avoid nesting boxes)."""
    w, h = im.size
    if w < 16 or h < 16:
        return False
    rgba = im.convert("RGBA")
    # Sample inner quadrant pixels (~20% inset from corners) to detect solid card icons
    samples = [
        rgba.getpixel((int(w * 0.22), int(h * 0.22)))[3],
        rgba.getpixel((int(w * 0.78), int(h * 0.22)))[3],
        rgba.getpixel((int(w * 0.22), int(h * 0.78)))[3],
        rgba.getpixel((int(w * 0.78), int(h * 0.78)))[3],
    ]
    return all(a > 200 for a in samples)


def _rasterize_svg_bytes(svg_bytes: bytes, size: int = 144) -> Image.Image | None:
    try:
        import gi

        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf

        loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
        loader.set_size(size, size)
        loader.write(svg_bytes)
        loader.close()
        pb = loader.get_pixbuf()
        if pb is None:
            return None
        ok, buf = pb.save_to_bufferv("png", [], [])
        if ok:
            with Image.open(io.BytesIO(buf)) as im:
                return im.convert("RGBA")
    except Exception:
        return None
    return None


def _find_os_source_icon(
    icon_name: str,
    extra_icon_dirs: list[Path] | None = None,
    include_ubac_packs: bool = False,
) -> Path | None:
    """Locate an app's existing icon on the host system (or bundled Ubac vector packs)."""
    cand_path = Path(icon_name)
    if cand_path.is_absolute() and cand_path.is_file():
        return cand_path

    candidate_names = [icon_name]
    alias_hits = EXISTING_VECTOR_ALIASES.get(icon_name) or EXISTING_VECTOR_ALIASES.get(icon_name.lower())
    if alias_hits:
        candidate_names.extend(alias_hits)

    ubac_roots = (
        [
            Path.home() / ".local/share/icons/Ubac-Icons-Dark",
            Path.home() / ".local/share/icons/Ubac-Icons-Base",
        ]
        if include_ubac_packs
        else []
    )
    roots = [
        *(extra_icon_dirs or []),
        *ubac_roots,
        Path.home() / ".local/share/icons/hicolor",
        Path("/usr/share/icons/hicolor"),
        Path("/usr/share/icons/Yaru"),
        Path("/usr/share/icons/Adwaita"),
        Path("/usr/share/pixmaps"),
        Path("/var/lib/snapd/desktop/icons"),
    ]
    preferred_subdirs = (
        "apps/scalable",
        "apps/256",
        "256x256/apps",
        "scalable/apps",
        "128x128/apps",
        "64x64/apps",
        "48x48/apps",
        "apps/128",
        "apps/48",
    )
    for cname in candidate_names:
        low_cname = cname.lower()
        for r in roots:
            if not r.is_dir():
                continue
            if r.name == "pixmaps":
                for ext in (".png", ".svg", ".xpm"):
                    p = r / f"{cname}{ext}"
                    if p.is_file():
                        return p
                continue
            for sub in preferred_subdirs:
                sdir = r / sub
                if not sdir.is_dir():
                    continue
                for ext in (".svg", ".png"):
                    p = sdir / f"{cname}{ext}"
                    if p.is_file():
                        return p
                # Case-insensitive fallback scan inside directory
                try:
                    for item in sdir.iterdir():
                        if item.stem.lower() == low_cname and item.suffix.lower() in (".svg", ".png"):
                            return item
                except OSError:
                    pass
    return None


def _load_source_icon_rgba(src_path: Path, size: int = 144) -> Image.Image | None:
    """Rasterize SVG or load PNG/XPM cleanly into RGBA at `size`."""
    try:
        if src_path.suffix.lower() == ".svg":
            return _rasterize_svg_bytes(src_path.read_bytes(), size=size)
        with Image.open(src_path) as im:
            rgba = im.convert("RGBA")
            rgba.thumbnail((size, size), Image.Resampling.LANCZOS)
            return rgba
    except Exception:
        return None


def synthesize_squircle_icon(
    app_name: str,
    icon_name: str,
    dest_png: Path,
    dark_mode: bool = True,
    extra_icon_dirs: list[Path] | None = None,
) -> Path:
    """Generate a smooth 4x-antialiased macOS 26 Tahoe squircle icon without double borders."""
    size = 256
    margin = 16
    radius = 52
    scale = 4
    inner_size = size - 2 * margin

    # Brand emblems from Iconify always render centered inside our Light/Dark squircle card
    fg_img: Image.Image | None = None
    from_brand_emblem = False
    brand_svg = _fetch_iconify_brand_svg(icon_name, dark_mode=dark_mode)
    if brand_svg:
        fg_img = _rasterize_svg_bytes(brand_svg, size=144)
        from_brand_emblem = fg_img is not None
    if fg_img is None:
        src_path = _find_os_source_icon(
            icon_name,
            extra_icon_dirs=extra_icon_dirs if dark_mode else None,
            include_ubac_packs=dark_mode,
        )
        if src_path is not None:
            fg_img = _load_source_icon_rgba(src_path, size=224)

    mask = _rounded_squircle_mask(size, margin, radius)

    # Only fill edge-to-edge from non-brand OS icons that already ship as square/squircle cards
    if fg_img is not None and not from_brand_emblem and _is_filled_card_icon(fg_img):
        full_fg = fg_img.resize((inner_size, inner_size), Image.Resampling.LANCZOS)
        padded = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        padded.paste(full_fg, (margin, margin))
        clipped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        clipped.paste(padded, (0, 0), mask)
    else:
        bg_big = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
        draw = ImageDraw.Draw(bg_big)
        top_rgb = (42, 46, 56) if dark_mode else (255, 255, 255)
        bot_rgb = (22, 25, 32) if dark_mode else (232, 238, 248)
        for y in range(margin * scale, (size - margin) * scale):
            t = (y - margin * scale) / max(1, (size - 2 * margin) * scale)
            r = round(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * t)
            g = round(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * t)
            b = round(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * t)
            draw.line([(margin * scale, y), ((size - margin) * scale, y)], fill=(r, g, b, 255))

        tile = bg_big.resize((size, size), Image.Resampling.LANCZOS)
        clipped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        clipped.paste(tile, (0, 0), mask)

        if fg_img is not None:
            fg_thumb = fg_img.copy()
            fg_thumb.thumbnail((148, 148), Image.Resampling.LANCZOS)
            ox = (size - fg_thumb.width) // 2
            oy = (size - fg_thumb.height) // 2
            clipped.alpha_composite(fg_thumb, dest=(ox, oy))
        else:
            draw_sm = ImageDraw.Draw(clipped)
            letter = (re.sub(r"[^A-Za-z0-9]", "", app_name or icon_name or "U")[:1] or "U").upper()
            font = None
            for fp in (
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ):
                if Path(fp).is_file():
                    try:
                        font = ImageFont.truetype(fp, 108)
                        break
                    except OSError:
                        pass
            if font is None:
                font = ImageFont.load_default()
            txt_col = (240, 244, 252, 235) if dark_mode else (28, 104, 224, 240)
            bbox = draw_sm.textbbox((0, 0), letter, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            draw_sm.text(
                ((size - tw) / 2 - bbox[0], (size - th) / 2 - bbox[1]),
                letter,
                fill=txt_col,
                font=font,
            )

    # Crisp inset specular rim strictly inside mask so zero edge fringe appears
    rim_big = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    rim_draw = ImageDraw.Draw(rim_big)
    rim_color = (255, 255, 255, 44) if dark_mode else (15, 23, 42, 24)
    inset = (margin + 1) * scale
    rim_draw.rounded_rectangle(
        [inset, inset, size * scale - inset, size * scale - inset],
        radius=max(4, radius - 1) * scale,
        outline=rim_color,
        width=2 * scale,
    )
    rim_sm = rim_big.resize((size, size), Image.Resampling.LANCZOS)
    rim_clipped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rim_clipped.paste(rim_sm, (0, 0), mask)
    clipped = Image.alpha_composite(clipped, rim_clipped)

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest_png.with_suffix(".png.tmp")
    clipped.save(tmp, format="PNG", optimize=True)
    os.replace(tmp, dest_png)
    return dest_png


# ---------------------------------------------------------------------------
# Icon Theme Directory & Desktop Sync Helpers
# ---------------------------------------------------------------------------
def ensure_pack_directories_indexed(pack_dir: Path) -> None:
    """Ensure `apps/256`, `apps/scalable`, `places/scalable`, `status/symbolic` exist in index.theme."""
    idx = pack_dir / "index.theme"
    if not idx.is_file():
        return
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    cp.optionxform = str  # type: ignore[assignment]
    cp.read(idx, encoding="utf-8")
    if not cp.has_section("Icon Theme"):
        return

    dirs = [d.strip() for d in cp.get("Icon Theme", "Directories", fallback="").split(",") if d.strip()]
    needed_order = ("apps/256", "apps/scalable", "places/scalable", "status/symbolic")
    changed = False
    for d in needed_order:
        if d not in dirs:
            dirs.append(d)
            changed = True
    if changed:
        cp.set("Icon Theme", "Directories", ",".join(dirs))

    section_defs = {
        "apps/256": {"Size": "256", "Context": "Applications", "MinSize": "16", "MaxSize": "512", "Type": "Scalable"},
        "apps/scalable": {"Size": "64", "Context": "Applications", "MinSize": "16", "MaxSize": "512", "Type": "Scalable"},
        "places/scalable": {"Size": "64", "Context": "Places", "MinSize": "16", "MaxSize": "512", "Type": "Scalable"},
        "status/symbolic": {"Size": "16", "Context": "Status", "MinSize": "16", "MaxSize": "512", "Type": "Scalable"},
    }
    for sec, vals in section_defs.items():
        if not cp.has_section(sec):
            cp.add_section(sec)
            changed = True
        for k, v in vals.items():
            if cp.get(sec, k, fallback="") != v:
                cp.set(sec, k, v)
                changed = True

    if changed:
        with idx.open("w", encoding="utf-8") as fh:
            cp.write(fh, space_around_delimiters=False)


def refresh_gtk_icon_cache(pack_dir: Path) -> None:
    tool = shutil.which("gtk-update-icon-cache") or shutil.which("gtk4-update-icon-cache")
    if tool and (pack_dir / "index.theme").is_file():
        subprocess.run([tool, "-q", "-f", "-t", str(pack_dir)], check=False, capture_output=True, timeout=10)


def _clean_icon_stem(icon_name: str) -> str:
    """Return lowercase icon ID without image extension, preserving dotted reverse-DNS IDs."""
    return re.sub(r"\.(png|svg|xpm|ico)$", "", icon_name.strip(), flags=re.IGNORECASE).lower()


def collect_pack_icon_stems(pack_dir: Path, sibling_dirs: list[Path] | None = None) -> set[str]:
    stems: set[str] = set()
    for root in [pack_dir, *(sibling_dirs or [])]:
        if not root.is_dir():
            continue
        for sub in ("apps/256", "apps/scalable", "apps/128", "apps/64", "apps/48"):
            d = root / sub
            if not d.is_dir():
                continue
            for f in d.iterdir():
                if f.suffix.lower() in (".png", ".svg"):
                    stems.add(f.stem.lower())
    return stems


def scan_visible_desktop_entries() -> list[tuple[str, str]]:
    """Return `(App Display Name, Icon name)` for all visible installed desktop entries."""
    seen_icons: set[str] = set()
    results: list[tuple[str, str]] = []
    app_dirs = [
        Path.home() / ".local/share/applications",
        Path("/var/lib/snapd/desktop/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
        Path("/usr/share/applications"),
    ]
    for ad in app_dirs:
        if not ad.is_dir():
            continue
        for df in sorted(ad.glob("*.desktop")):
            cp = configparser.RawConfigParser(interpolation=None, strict=False)
            try:
                cp.read(df, encoding="utf-8")
            except Exception:
                continue
            if cp.get("Desktop Entry", "NoDisplay", fallback="").strip().lower() == "true":
                continue
            name = cp.get("Desktop Entry", "Name", fallback=df.stem).strip()
            icon = cp.get("Desktop Entry", "Icon", fallback="").strip()
            if not icon or icon.startswith("/"):
                continue
            low = icon.lower()
            if low in seen_icons:
                continue
            seen_icons.add(low)
            results.append((name, icon))
    return results


def install_vector_aliases(pack_dir: Path, source_roots: list[Path]) -> int:
    """Resolve case-sensitive GNOME 47+ & modern social/app icon IDs using bundled vectors."""
    dst_dir = pack_dir / "apps" / "scalable"
    dst_dir.mkdir(parents=True, exist_ok=True)
    installed = 0
    for target_name, candidates in EXISTING_VECTOR_ALIASES.items():
        target_svg = dst_dir / f"{target_name}.svg"
        if target_svg.is_file():
            continue
        found = None
        for cand in candidates:
            found = _find_os_source_icon(cand, extra_icon_dirs=source_roots, include_ubac_packs=True)
            if found is not None and found.suffix.lower() == ".svg":
                break
            found = None
        if found is not None:
            shutil.copy2(found, target_svg)
            installed += 1
    return installed


def sync_missing_icons_for_pack(
    pack_dir: Path,
    dark_mode: bool,
    sibling_dirs: list[Path] | None = None,
    use_api: bool = True,
    api_key: str | None = None,
    max_api_queries: int = 25,
    force_rematch: bool = False,
    on_progress: Callable[[str], None] | None = None,
) -> IconSyncReport:
    """Match missing installed `.desktop` app icons via `api.macosicons.com` or squircle fallback."""
    report = IconSyncReport(pack_name=pack_dir.name)
    apps_dir = pack_dir / "apps" / "256"
    apps_dir.mkdir(parents=True, exist_ok=True)
    ensure_pack_directories_indexed(pack_dir)
    if dark_mode:
        install_vector_aliases(pack_dir, [pack_dir, *(sibling_dirs or [])])

    have = collect_pack_icon_stems(pack_dir, sibling_dirs=sibling_dirs)
    entries = scan_visible_desktop_entries()
    report.scanned_apps = len(entries)

    api_budget = max(0, int(max_api_queries))
    for app_name, icon_name in entries:
        stem = _clean_icon_stem(icon_name)
        dest_png = apps_dir / f"{icon_name}.png"
        if not force_rematch and (stem in have or dest_png.is_file()):
            continue

        if on_progress is not None:
            on_progress(f"Analyzing & matching icon for {app_name}...")

        matched = False
        if use_api and api_budget > 0:
            api_budget -= 1
            query = app_name if len(app_name) >= 2 else icon_name.replace("-", " ").replace(".", " ")
            if fetch_macos_squircle_png(query, dest_png, dark_mode=dark_mode, api_key=api_key):
                report.matched_via_api.append(icon_name)
                matched = True

        if not matched and not (stem in have or dest_png.is_file()):
            try:
                synthesize_squircle_icon(
                    app_name,
                    icon_name,
                    dest_png,
                    dark_mode=dark_mode,
                    extra_icon_dirs=[pack_dir, *(sibling_dirs or [])] if dark_mode else None,
                )
                report.synthesized_fallbacks.append(icon_name)
            except Exception:
                report.failed.append(icon_name)

        have.add(stem)

    if not dark_mode:
        l_scal = pack_dir / "apps" / "scalable"
        if l_scal.is_dir():
            for l_svg in list(l_scal.glob("*.svg")):
                if (apps_dir / f"{l_svg.stem}.png").is_file():
                    l_svg.unlink(missing_ok=True)

    refresh_gtk_icon_cache(pack_dir)
    return report


def _parse_hex_rgb(hex_str: str, fallback: tuple[int, int, int] = (0, 122, 255)) -> tuple[int, int, int]:
    cleaned = hex_str.strip().lstrip("#")
    if len(cleaned) >= 6:
        try:
            return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
        except ValueError:
            pass
    return fallback


def _render_glass_variant_png(
    src_img: Image.Image,
    dest_png: Path,
    style_slug: str,
    accent_rgb: tuple[int, int, int],
) -> None:
    """Transform a source icon into a macOS 26 Clear (frosted white) or Tinted glass squircle."""
    size = 256
    margin = 16
    radius = 52
    inner = size - 2 * margin
    mask = _rounded_squircle_mask(size, margin, radius)

    # Desaturate foreground glyph smoothly so Clear reads pure frosted silver and Tinted reads accent ink
    src = src_img.convert("RGBA").resize((inner, inner), Image.Resampling.LANCZOS)
    luma = src.convert("L")
    alpha = src.getchannel("A")

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if style_slug == "clear":
        base_fill = Image.new("RGBA", (size, size), (242, 246, 252, 184))
        rim_col = (255, 255, 255, 196)
        glyph_tint = Image.new("RGBA", (inner, inner), (28, 34, 46, 232))
    else:
        ar, ag, ab = accent_rgb
        base_fill = Image.new(
            "RGBA",
            (size, size),
            (max(12, round(ar * 0.24)), max(14, round(ag * 0.24)), max(22, round(ab * 0.28)), 228),
        )
        rim_col = (min(255, ar + 70), min(255, ag + 70), min(255, ab + 70), 170)
        glyph_tint = Image.new(
            "RGBA",
            (inner, inner),
            (min(255, ar + 135), min(255, ag + 135), min(255, ab + 135), 245),
        )

    canvas.paste(base_fill, (0, 0), mask)

    # Preserve internal shading contrast from source icon luminance
    fg_alpha = Image.eval(alpha, lambda a: min(255, int(a * 0.92)))
    # Modulate alpha slightly by source luminance edges so filled card icons still show inner symbol detail
    shaded = Image.composite(glyph_tint, src, luma)
    shaded.putalpha(fg_alpha)
    fg_padded = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    fg_padded.paste(shaded, (margin, margin))
    fg_clipped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    fg_clipped.paste(fg_padded, (0, 0), mask)
    canvas = Image.alpha_composite(canvas, fg_clipped)

    rim = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rim_draw = ImageDraw.Draw(rim)
    rim_draw.rounded_rectangle(
        [margin + 1, margin + 1, size - margin - 1, size - margin - 1],
        radius=max(4, radius - 1),
        outline=rim_col,
        width=3,
    )
    rim_clipped = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rim_clipped.paste(rim, (0, 0), mask)
    canvas = Image.alpha_composite(canvas, rim_clipped)

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest_png.with_suffix(".png.tmp")
    canvas.save(tmp, format="PNG", optimize=True)
    os.replace(tmp, dest_png)


def build_glass_icon_pack_variant(
    source_dir: Path,
    dest_dir: Path,
    pack_name: str,
    style_slug: str,
    accent_hex: str = "#007aff",
) -> Path:
    """Create or refresh `Ubac-Icons-Clear` or `Ubac-Icons-Tinted` from `Ubac-Icons-Dark`."""
    is_clear = style_slug == "clear"
    inherits = "Ubac-Icons-Light,Ubac-Icons-Dark,Ubac-Icons-Base,Adwaita,hicolor" if is_clear else "Ubac-Icons-Dark,Ubac-Icons-Base,Adwaita,hicolor"
    comment = "Ubac macOS Icon Pack (Clear Glass Mode)" if is_clear else "Ubac macOS Icon Pack (Tinted Glass Mode)"

    (dest_dir / "apps" / "256").mkdir(parents=True, exist_ok=True)
    (dest_dir / "apps" / "scalable").mkdir(parents=True, exist_ok=True)
    (dest_dir / "places" / "scalable").mkdir(parents=True, exist_ok=True)

    (dest_dir / "index.theme").write_text(
        "[Icon Theme]\n"
        f"Name={pack_name}\n"
        f"Comment={comment}\n"
        f"Inherits={inherits}\n"
        "Example=folder\n"
        "Directories=apps/256,apps/scalable,places/scalable\n\n"
        "[apps/256]\n"
        "Size=256\n"
        "Context=Applications\n"
        "Type=Fixed\n\n"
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
        "MaxSize=512\n",
        encoding="utf-8",
    )

    accent_rgb = _parse_hex_rgb(accent_hex)
    src_256 = source_dir / "apps" / "256"
    if src_256.is_dir():
        for src_png in sorted(src_256.glob("*.png")):
            dest_png = dest_dir / "apps" / "256" / src_png.name
            try:
                with Image.open(src_png) as im:
                    _render_glass_variant_png(im, dest_png, style_slug, accent_rgb)
            except Exception:
                continue

    # Ensure core preview icons always exist in apps/256 or places/scalable
    for key_icon in ("preferences-system", "application-x-executable", "folder", "user-home"):
        sub = "places" if key_icon in ("folder", "user-home") else "apps"
        dest_png = dest_dir / sub / "256" / f"{key_icon}.png"
        if sub == "places":
            dest_png = dest_dir / "apps" / "256" / f"{key_icon}.png"
        if not dest_png.is_file():
            src_cand = _find_os_source_icon(key_icon, extra_icon_dirs=[source_dir])
            if src_cand is not None:
                im = _load_source_icon_rgba(src_cand, size=224)
                if im is not None:
                    _render_glass_variant_png(im, dest_png, style_slug, accent_rgb)

    refresh_gtk_icon_cache(dest_dir)
    return dest_dir
