#!/usr/bin/env python3
"""JSON-RPC + local loopback asset-streaming bridge for Ubac's Tauri 2 desktop UI.

Exposes the existing UbacController, GNOME GSettings/dconf adapters, atomic
restore points, wallpaper fetcher, and UnifiedFontCompiler over:
1. Newline-delimited stdio JSON-RPC (default mode, supervised by Rust/Tauri 2)
2. Local HTTP server (`--http-server --port <N>`) for Vite dev and Playwright E2E

All font files and image thumbnails are streamed strictly from allow-listed
directories on 127.0.0.1. Never embeds raw sudo. Strictly ASCII punctuation.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from typing import Any, Callable
import urllib.error
from urllib.parse import parse_qs, quote, urlparse
import urllib.request

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from controller import UbacController, WizardSelection  # noqa: E402
from errors import MissingDirectoryWarning, UbacError  # noqa: E402
from modules.font_compiler import COMPILED_MONO_FAMILY, COMPILED_SANS_FAMILY, COMPILED_SERIF_FAMILY  # noqa: E402
from modules.font_manager import (  # noqa: E402
    FONT_ANTIALIASING_OPTIONS,
    FONT_HINTING_OPTIONS,
    LANGUAGE_CATALOG,
    LanguageFontRule,
)
from modules.icon_manager import PREVIEW_ICON_NAMES  # noqa: E402
from modules.performance import PROFILES  # noqa: E402
from modules.wallpaper_manager import PICTURE_OPTIONS  # noqa: E402
from prefs import (  # noqa: E402
    PreferencesStore,
    asset_path,
    ensure_user_hicolor_icons,
    get_ubac_cache_dir,
    get_ubac_data_dir,
    get_xdg_data_home,
    resolve_assets_root,
)
from system.gsettings_ctl import (  # noqa: E402
    SCHEMA_INTERFACE,
    STANDARD_ACCENT_PALETTE,
)
from system.privileged import schedule_package_uninstall_async  # noqa: E402
from system.session_ctl import request_session_logout  # noqa: E402
from system.sysinfo import probe_about_info, probe_system  # noqa: E402

VERSION = "1.0.0"
GITHUB_PROFILE_URL = "https://github.com/uzairshahidgithub"
GITHUB_REPO_URL = "https://github.com/uzairshahidgithub/Ubac"
SUPPORT_EMAIL = "iuztech@proton.me"


def _parse_semver(tag: str) -> tuple[int, ...]:
    nums: list[int] = []
    for part in tag.lstrip("vV").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        if digits:
            nums.append(int(digits))
        else:
            break
    return tuple(nums) or (0,)


def _check_github_updates(current_version: str = VERSION) -> dict[str, Any]:
    checked_at = datetime.now(timezone.utc).isoformat()
    releases_url = f"{GITHUB_REPO_URL}/releases"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"Ubac/{current_version} (+{GITHUB_REPO_URL})",
    }
    try:
        req = urllib.request.Request(
            "https://api.github.com/repos/uzairshahidgithub/Ubac/releases/latest",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        tag = str(payload.get("tag_name") or current_version)
        latest_ver = tag.lstrip("vV")
        is_newer = _parse_semver(latest_ver) > _parse_semver(current_version)
        deb_url = ""
        for asset in payload.get("assets") or []:
            name = str(asset.get("name") or "")
            if name.endswith(".deb"):
                deb_url = str(asset.get("browser_download_url") or "")
                break
        return {
            "status": "update_available" if is_newer else "up_to_date",
            "currentVersion": current_version,
            "latestVersion": latest_ver,
            "updateAvailable": is_newer,
            "releaseUrl": str(payload.get("html_url") or releases_url),
            "downloadUrl": deb_url,
            "releaseNotes": str(payload.get("body") or "").strip()[:800],
            "checkedAt": checked_at,
            "note": (
                f"Ubac {latest_ver} is ready to download."
                if is_newer
                else f"Ubac {current_version} is the newest release."
            ),
        }
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {
                "status": "up_to_date",
                "currentVersion": current_version,
                "latestVersion": current_version,
                "updateAvailable": False,
                "releaseUrl": releases_url,
                "downloadUrl": "",
                "releaseNotes": "",
                "checkedAt": checked_at,
                "note": f"Ubac {current_version} is up to date (no newer GitHub release yet).",
            }
        return {
            "status": "error",
            "currentVersion": current_version,
            "latestVersion": None,
            "updateAvailable": False,
            "releaseUrl": releases_url,
            "downloadUrl": "",
            "releaseNotes": "",
            "checkedAt": checked_at,
            "note": f"GitHub update check returned HTTP {exc.code}.",
        }
    except Exception:
        return {
            "status": "offline",
            "currentVersion": current_version,
            "latestVersion": None,
            "updateAvailable": False,
            "releaseUrl": releases_url,
            "downloadUrl": "",
            "releaseNotes": "",
            "checkedAt": checked_at,
            "note": "Could not reach GitHub right now. Check your internet connection or open the repository directly.",
        }

_EXTENSION_CATEGORIES: dict[str, tuple[str, str]] = {
    "user-theme@gnome-shell-extensions.gcampax.github.com": ("Appearance", "Loads Ubac's macOS top bar and menu styles"),
    "dash-to-dock@micxgx.gmail.com": ("Dock & Launcher", "macOS bottom dock with magnification and glass background"),
    "ubuntu-dock@ubuntu.com": ("Dock & Launcher", "Centered macOS-style dock with smart hide and running dots"),
    "blur-my-shell@aunetx": ("Menu Bar & Glass", "Translucent blur for overview, dock, top bar, and popups"),
    "compiz-alike-magic-lamp-effect@hermes83.github.com": ("Motion & Effects", "Smooth genie minimize animation into the dock"),
    "rounded-window-corners@fxgn": ("Appearance", "Consistent rounded bottom corners on every app window"),
    "openbar@neuromorph": ("Menu Bar & Glass", "Frosted floating macOS top bar styling"),
    "arcmenu@arcmenu.com": ("Dock & Launcher", "Clean app launcher menu with Apple-style categories"),
    "global-menu@unmade.space": ("Menu Bar & Glass", "Shows application menus cleanly in the top menu bar"),
    "kiwimenu@kemma": ("Menu Bar & Glass", "Top-left Apple-style desktop system menu"),
    "just-perfection-desktop@just-perfection": ("Menu Bar & Glass", "Adjust top bar size, clock position, and overview spacing"),
    "grid-desktop@pelach.github.com": ("Appearance", "Desktop icon grid with snap alignment and widgets"),
    "notification-banner-re-reloaded@chrhuang": ("Menu Bar & Glass", "macOS-style notification banner placement and framing"),
    "ubuntu-appindicators@ubuntu.com": ("Menu Bar & Glass", "System tray status icons in the top menu bar"),
    "ripple@nick-redwill": ("Motion & Effects", "Smooth animations for menus, popups, and lock screens"),
    "gnome-clipboard@b00f.github.io": ("Clipboard & Emoji", "Clipboard history manager right in your menu bar"),
    "emoji-copy@felipeftn": ("Clipboard & Emoji", "Quick emoji picker shortcut and search bar"),
}

_FONT_MIME_MAP: dict[str, str] = {
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".ttc": "font/collection",
    ".otc": "font/collection",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}

_IMAGE_MIME_MAP: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".gif": "image/gif",
}


def _to_json_safe(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, set):
        return sorted(_to_json_safe(v) for v in value)
    if isinstance(value, tuple):
        return [_to_json_safe(v) for v in value]
    if isinstance(value, list):
        return [_to_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _to_json_safe(v) for k, v in value.items()}
    return value


def _is_within_any(target: Path, roots: list[Path]) -> bool:
    try:
        resolved = target.resolve(strict=False)
    except OSError:
        return False
    for root in roots:
        try:
            resolved.relative_to(root.resolve(strict=False))
            return True
        except ValueError:
            continue
    return False


class UbacAssetServer:
    """Loopback-only HTTP server streaming local fonts, icons, thumbnails, and optional /rpc."""

    def __init__(self, bridge: "UbacRpcBridge", host: str = "127.0.0.1", port: int = 0) -> None:
        self._bridge = bridge
        self._host = host
        self._port = port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        assert self._httpd is not None
        actual_port = self._httpd.server_address[1]
        return f"http://{self._host}:{actual_port}"

    def start(self) -> str:
        bridge = self._bridge

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt: str, *_args: Any) -> None:
                return

            def _send_cors(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")

            def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self._send_cors()
                self.end_headers()
                self.wfile.write(body)

            def _stream_file(self, fpath: Path, mime: str, cache_sec: int = 3600) -> None:
                if not fpath.is_file():
                    self._send_json({"error": "Asset not found"}, status=HTTPStatus.NOT_FOUND)
                    return
                try:
                    data = fpath.read_bytes()
                except OSError as exc:
                    self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                    return
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", f"public, max-age={cache_sec}")
                self._send_cors()
                self.end_headers()
                self.wfile.write(data)

            def do_OPTIONS(self) -> None:  # noqa: N802
                self.send_response(HTTPStatus.NO_CONTENT)
                self._send_cors()
                self.end_headers()

            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                qs = parse_qs(parsed.query)

                if parsed.path == "/health":
                    self._send_json({"ok": True, "version": VERSION})
                    return

                if parsed.path == "/asset/font":
                    raw = (qs.get("path") or [""])[0]
                    if not raw:
                        self._send_json({"error": "Missing path"}, status=HTTPStatus.BAD_REQUEST)
                        return
                    fpath = Path(raw)
                    ext = fpath.suffix.lower()
                    if ext not in _FONT_MIME_MAP:
                        self._send_json({"error": "Unsupported font type"}, status=HTTPStatus.FORBIDDEN)
                        return
                    if not _is_within_any(fpath, bridge.allowed_font_roots()):
                        self._send_json({"error": "Font path not allowed"}, status=HTTPStatus.FORBIDDEN)
                        return
                    self._stream_file(fpath, _FONT_MIME_MAP[ext], cache_sec=86400)
                    return

                if parsed.path == "/asset/image":
                    raw = (qs.get("path") or [""])[0]
                    want_thumb = (qs.get("thumb") or ["0"])[0] == "1"
                    if not raw:
                        self._send_json({"error": "Missing path"}, status=HTTPStatus.BAD_REQUEST)
                        return
                    fpath = Path(raw)
                    ext = fpath.suffix.lower()
                    if ext not in _IMAGE_MIME_MAP:
                        self._send_json({"error": "Unsupported image type"}, status=HTTPStatus.FORBIDDEN)
                        return
                    if not _is_within_any(fpath, bridge.allowed_image_roots()):
                        self._send_json({"error": "Image path not allowed"}, status=HTTPStatus.FORBIDDEN)
                        return
                    if want_thumb and ext != ".svg" and fpath.is_file():
                        try:
                            w = max(80, min(960, int((qs.get("w") or ["420"])[0])))
                            h = max(48, min(540, int((qs.get("h") or ["236"])[0])))
                            thumb_path = bridge.ctl.wallpapers.get_or_create_thumbnail(fpath, width=w, height=h)
                            if thumb_path.is_file():
                                self._stream_file(
                                    thumb_path,
                                    _IMAGE_MIME_MAP.get(thumb_path.suffix.lower(), "image/png"),
                                    cache_sec=86400,
                                )
                                return
                        except Exception:
                            pass
                    mime = _IMAGE_MIME_MAP.get(ext) or mimetypes.guess_type(str(fpath))[0] or "application/octet-stream"
                    self._stream_file(fpath, mime, cache_sec=3600)
                    return

                self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

            def do_POST(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path != "/rpc":
                    self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = 0
                raw_body = self.rfile.read(max(0, min(length, 4 * 1024 * 1024)))
                try:
                    req = json.loads(raw_body.decode("utf-8"))
                except Exception:
                    self._send_json({"id": None, "ok": False, "error": {"code": "UBAC-RPC-PARSE", "message": "Invalid JSON"}}, status=400)
                    return

                req_id = req.get("id")
                method = str(req.get("method", ""))
                params = req.get("params") or {}
                progress_events: list[dict[str, Any]] = []

                def _collect_prog(frac: float, msg: str) -> None:
                    progress_events.append({"fraction": float(frac), "message": str(msg)})

                try:
                    result = bridge.dispatch(method, params, on_progress=_collect_prog)
                    self._send_json({"id": req_id, "ok": True, "result": _to_json_safe(result), "progress": progress_events})
                except MissingDirectoryWarning as exc:
                    self._send_json(
                        {"id": req_id, "ok": False, "error": {"code": exc.code, "message": exc.message, "details": exc.details}},
                        status=200,
                    )
                except UbacError as exc:
                    self._send_json(
                        {"id": req_id, "ok": False, "error": {"code": exc.code, "message": exc.message, "details": exc.details}},
                        status=200,
                    )
                except Exception as exc:
                    self._send_json(
                        {"id": req_id, "ok": False, "error": {"code": "UBAC-RPC-ERR", "message": str(exc), "details": traceback.format_exc()}},
                        status=200,
                    )

        self._httpd = ThreadingHTTPServer((self._host, self._port), _Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.base_url

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None


class UbacRpcBridge:
    """Method router exposing UbacController functionality to Tauri 2 and HTTP dev clients."""

    def __init__(self, controller: UbacController | None = None) -> None:
        ensure_user_hicolor_icons()
        self.ctl = controller or UbacController()
        self.asset_base_url = ""
        self._lock = threading.RLock()
        self._last_logout_hook_fired: list[dict[str, Any]] = []

    def allowed_font_roots(self) -> list[Path]:
        roots = [
            Path("/usr/share/fonts"),
            Path("/usr/local/share/fonts"),
            Path.home() / ".local" / "share" / "fonts",
            Path.home() / ".fonts",
            get_xdg_data_home() / "fonts",
            resolve_assets_root() / "fonts",
            Path("/usr/share/ubac/assets/fonts"),
            APP_DIR.parent / "assets" / "fonts",
        ]
        return [r for r in roots if r.exists() or str(r).startswith(str(get_xdg_data_home()))]

    def allowed_image_roots(self) -> list[Path]:
        roots = [
            resolve_assets_root(),
            Path("/usr/share/ubac"),
            APP_DIR.parent / "assets",
            get_xdg_data_home() / "ubac",
            get_xdg_data_home() / "icons",
            get_ubac_data_dir(),
            get_ubac_cache_dir(),
            Path.home() / ".local" / "share" / "icons",
            Path.home() / ".icons",
            Path("/usr/share/icons"),
            Path("/usr/share/backgrounds"),
        ]
        return roots

    def _pick_web_font_file(self, sample_file: Path | None, file_paths: list[Path] | None = None) -> Path | None:
        candidates: list[Path] = []
        if file_paths:
            candidates.extend(file_paths)
        if sample_file is not None and sample_file not in candidates:
            candidates.append(sample_file)
        valid = [c for c in candidates if c.is_file() and c.suffix.lower() in _FONT_MIME_MAP]
        if not valid:
            return None

        def _rank(p: Path) -> tuple[int, int, int, int, int, str]:
            stem = p.stem.lower()
            ext = p.suffix.lower()
            is_italic = (
                1
                if ("italic" in stem or "oblique" in stem or stem.endswith(("-ri", "-bi", "-mi", "-li")))
                else 0
            )
            is_regular = 0 if ("regular" in stem or stem.endswith("-r") or "[" in stem) else 1
            is_non_default_weight = (
                1
                if any(w in stem for w in ("bold", "black", "thin", "light", "heavy", "condensed", "medium"))
                else 0
            )
            ext_rank = 0 if ext in (".ttf", ".otf", ".woff2") else (1 if ext == ".woff" else 2)
            return (is_italic, is_non_default_weight, is_regular, ext_rank, len(stem), stem)

        return min(valid, key=_rank)

    def _font_url(self, p: Path | None) -> str:
        if not p or not p.is_file() or not self.asset_base_url:
            return ""
        if p.suffix.lower() not in _FONT_MIME_MAP:
            return ""
        return f"{self.asset_base_url}/asset/font?path={quote(str(p), safe='')}"

    def _image_url(self, p: Path | None, thumb: bool = False, w: int = 420, h: int = 236) -> str:
        if not p or not p.is_file() or not self.asset_base_url:
            return ""
        extra = f"&thumb=1&w={w}&h={h}" if thumb else ""
        return f"{self.asset_base_url}/asset/image?path={quote(str(p), safe='')}{extra}"

    def _serialize_appearance_state(self) -> dict[str, Any]:
        live = self.ctl.gsettings.snapshot_live_appearance()
        suite = self.ctl.get_suite_modification_status()
        ubac_theme = self.ctl.themes.get_ubac_theme()
        icon_packs = []
        for pack in self.ctl.icons.list_ubac_icon_packs():
            previews = self.ctl.icons.resolve_preview_icons(pack)
            icon_packs.append(
                {
                    "internalName": pack.internal_name,
                    "folderName": pack.folder_name,
                    "label": "Dark Icons" if pack.internal_name.endswith("Dark") else (
                        "Light Icons" if pack.internal_name.endswith("Light") else pack.internal_name
                    ),
                    "active": live.get("icon_theme") == pack.internal_name,
                    "previewUrls": {
                        name: self._image_url(previews.get(name))
                        for name in PREVIEW_ICON_NAMES
                    },
                }
            )
        prev_icon_rp = self.ctl.backup.get_previous_icon_restore_point()
        active_wp = self.ctl.wallpapers.find_active_wallpaper()
        slideshow = self.ctl.wallpapers.get_active_slideshow_folder()
        cur_light, cur_dark = self.ctl.wallpapers.get_current_uris()
        allowed_accents = set(self.ctl.gsettings.supported_accent_colors())
        palette = [
            {"slug": slug, "name": name, "hex": hx}
            for slug, name, hx in STANDARD_ACCENT_PALETTE
            if not allowed_accents or slug in allowed_accents
        ]

        return {
            "liveAppearance": live,
            "suiteStatus": {
                "coreApplied": suite.core_applied,
                "allApplied": suite.all_applied,
                "items": [asdict(item) for item in suite.items],
            },
            "ubacThemeName": ubac_theme.name if ubac_theme else "Ubac",
            "accentPalette": palette,
            "supportsAccentColor": self.ctl.gsettings.supports_accent_color(),
            "iconPacks": icon_packs,
            "previousIconRestore": (
                {
                    "id": prev_icon_rp.id,
                    "previousIconTheme": prev_icon_rp.icon_state.get("previous_icon_theme", "previous"),
                }
                if prev_icon_rp is not None
                else None
            ),
            "wallpaperSummary": {
                "activeTitle": (
                    f"Slideshow: {slideshow}"
                    if slideshow
                    else (active_wp.title if active_wp else (Path(cur_light.replace("file://", "")).name or "Default"))
                ),
                "activeSlideshowFolder": slideshow,
                "activeThumbUrl": self._image_url(active_wp.light_path, thumb=True, w=240, h=136) if active_wp else "",
                "activeLightUri": cur_light,
                "activeDarkUri": cur_dark,
                "pictureOptions": self.ctl.wallpapers.get_picture_options(),
                "availableOptions": list(PICTURE_OPTIONS),
            },
        }

    def _serialize_wallpaper_groups(self) -> list[dict[str, Any]]:
        active_wp = self.ctl.wallpapers.find_active_wallpaper()
        active_slideshow = self.ctl.wallpapers.get_active_slideshow_folder()
        out: list[dict[str, Any]] = []
        for grp in self.ctl.wallpapers.list_wallpaper_groups():
            items_out = []
            for item in grp.items:
                items_out.append(
                    {
                        "id": item.id,
                        "title": item.title,
                        "folderName": item.folder_name,
                        "scope": item.scope,
                        "subtitle": item.collection_subtitle,
                        "lightPath": str(item.light_path),
                        "darkPath": str(item.effective_dark_path),
                        "isPaired": item.dark_path is not None and item.dark_path != item.light_path,
                        "thumbUrl": self._image_url(item.light_path, thumb=True, w=420, h=236),
                        "fullUrl": self._image_url(item.light_path, thumb=False),
                        "active": active_wp is not None and active_wp.id == item.id and not active_slideshow,
                    }
                )
            cover_url = items_out[0]["thumbUrl"] if items_out else ""
            out.append(
                {
                    "folderName": grp.folder_name,
                    "folderPath": str(grp.folder_path),
                    "scope": grp.scope,
                    "itemCount": len(items_out),
                    "coverUrl": cover_url,
                    "hasCredits": bool(grp.credits_text.strip()),
                    "creditsText": grp.credits_text,
                    "sourceUrl": grp.source_url,
                    "commitSha": grp.commit_sha,
                    "isSlideshowActive": active_slideshow == grp.folder_name,
                    "items": items_out,
                }
            )
        return out

    def _serialize_fonts_workspace(self) -> dict[str, Any]:
        profile = self.ctl.fonts.get_system_font_profile()
        compile_status = self.ctl.fonts.get_compile_status()
        installed = self.ctl.fonts.list_installed_fonts()
        installed_emoji = self.ctl.fonts.list_installed_emoji_fonts()
        rules = self.ctl.fonts.load_language_rules()
        chromes, ffs = self.ctl.fonts.discover_browser_targets()

        installed_out = []
        for f in installed:
            web_file = self._pick_web_font_file(f.sample_file, f.file_paths)
            installed_out.append(
                {
                    "family": f.family,
                    "slug": f.slug,
                    "styles": list(f.styles),
                    "source": f.source,
                    "category": f.category,
                    "langs": sorted(f.langs),
                    "sampleFile": str(web_file or f.sample_file),
                    "fontUrl": self._font_url(web_file),
                }
            )

        emoji_installed_out = []
        for ef in installed_emoji:
            web_ef = self._pick_web_font_file(ef.sample_file, ef.file_paths)
            emoji_installed_out.append(
                {
                    "family": ef.family,
                    "slug": ef.slug,
                    "styles": list(ef.styles),
                    "source": ef.source,
                    "category": ef.category,
                    "langs": sorted(ef.langs),
                    "sampleFile": str(web_ef or ef.sample_file),
                    "fontUrl": self._font_url(web_ef),
                }
            )

        emoji_lower = {f.family.lower() for f in installed_emoji}
        all_lower = {f.family.lower() for f in installed} | emoji_lower
        emoji_packs_out = []
        for pk in self.ctl.fonts.list_emoji_packs():
            is_inst = pk.family.lower() in all_lower
            match_obj = next((e for e in installed_emoji if e.family.lower() == pk.family.lower()), None)
            emoji_packs_out.append(
                {
                    "id": pk.id,
                    "family": pk.family,
                    "license": pk.license,
                    "sourceKind": pk.source_kind,
                    "description": pk.description,
                    "sampleEmojis": pk.sample_emojis,
                    "installed": is_inst,
                    "active": profile.emoji_family.lower() == pk.family.lower(),
                    "fontUrl": self._font_url(match_obj.sample_file) if match_obj else "",
                }
            )

        open_fonts_out = [
            {
                "id": e.id,
                "family": e.family,
                "category": e.category,
                "license": e.license,
                "subsets": list(e.subsets),
                "weights": list(e.weights),
                "variable": e.variable,
                "description": e.description,
                "installed": e.family.lower() in all_lower,
            }
            for e in self.ctl.fonts.list_open_fonts(use_cache_only=True)
        ]

        return {
            "profile": asdict(profile),
            "compiledFamilies": {
                "sans": COMPILED_SANS_FAMILY,
                "serif": COMPILED_SERIF_FAMILY,
                "mono": COMPILED_MONO_FAMILY,
            },
            "compileStatus": asdict(compile_status),
            "antialiasingOptions": list(FONT_ANTIALIASING_OPTIONS),
            "hintingOptions": list(FONT_HINTING_OPTIONS),
            "installedFonts": installed_out,
            "installedEmojiFonts": emoji_installed_out,
            "languageCatalog": [asdict(lp) for lp in LANGUAGE_CATALOG],
            "languageRules": [asdict(r) for r in rules],
            "emojiPacks": emoji_packs_out,
            "openFonts": open_fonts_out,
            "browserTargets": {
                "chromiumCount": len(chromes),
                "firefoxCount": len(ffs),
                "chromiumProfiles": [str(p) for p in chromes],
                "firefoxProfiles": [str(p) for p in ffs],
            },
        }

    def _serialize_extensions(self) -> list[dict[str, Any]]:
        out = []
        for st in self.ctl.extensions.list_ubac_extensions(include_schema_keys=True):
            category, friendly_desc = _EXTENSION_CATEGORIES.get(
                st.spec.uuid,
                ("Desktop Features", st.spec.role),
            )
            out.append(
                {
                    "uuid": st.spec.uuid,
                    "displayName": st.spec.display_name,
                    "role": friendly_desc,
                    "category": category,
                    "installed": st.installed,
                    "enabled": st.enabled,
                    "hasPrefs": st.has_prefs,
                    "schemaId": st.schema_id,
                    "availableRippleEffects": list(st.available_ripple_effects),
                    "keys": [asdict(k) for k in st.keys],
                }
            )
        return out

    def _serialize_performance(self) -> dict[str, Any]:
        prefs = self.ctl.prefs_store.load()
        return {
            "activeProfile": prefs.active_profile_hint,
            "animationsEnabled": self.ctl.performance.get_animations_enabled(),
            "profiles": [
                {
                    "slug": slug,
                    "title": prof.title,
                    "subtitle": prof.subtitle,
                    "enableAnimations": prof.enable_animations,
                    "disableHeavyExtensions": prof.disable_heavy_ubac_extensions,
                    "touchShellExtensions": prof.touch_shell_extensions,
                }
                for slug, prof in PROFILES.items()
            ],
            "journal": [asdict(e) for e in self.ctl.performance.list_journal()[:20]],
        }

    def _serialize_backups(self) -> dict[str, Any]:
        prefs = self.ctl.prefs_store.load()
        return {
            "maxRetention": prefs.effective_retention_limit,
            "keepOnlyLatest": prefs.keep_only_latest_restore_point,
            "points": [asdict(rp) for rp in self.ctl.backup.list_restore_points()],
        }

    def dispatch(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        on_progress: Callable[[float, str], None] | None = None,
    ) -> Any:
        p = params or {}
        emit = on_progress or (lambda _f, _m: None)

        with self._lock:
            if method == "app.bootstrap":
                rep = probe_system(self.ctl.dbus)
                prefs = self.ctl.prefs_store.load()
                stage = self.ctl.prefs_store.get_onboarding_stage()
                icon_file = asset_path("icons/ubac.png")
                return {
                    "version": VERSION,
                    "stage": stage,
                    "assetBaseUrl": self.asset_base_url,
                    "ubacIconUrl": self._image_url(icon_file),
                    "sysInfo": asdict(rep),
                    "preferences": asdict(prefs),
                    "appearance": self._serialize_appearance_state(),
                }

            if method == "onboarding.executeWizard":
                sel = WizardSelection(
                    profile=str(p.get("profile") or "balanced"),
                    color_scheme=str(p.get("colorScheme") or "prefer-dark"),
                    accent_color=str(p.get("accentColor") or "blue"),
                    theme_name=str(p.get("themeName") or "Ubac"),
                    icon_theme=str(p.get("iconTheme") or "Ubac-Icons-Dark"),
                    skip_icons=bool(p.get("skipIcons", False)),
                    wallpaper_id=str(p.get("wallpaperId") or ""),
                    skip_wallpaper=bool(p.get("skipWallpaper", False)),
                    create_restore_next_time=bool(p.get("createRestoreNextTime", True)),
                )
                res = self.ctl.execute_wizard(sel, on_progress=emit, mark_wizard_applied=True)
                return {
                    "restorePointId": res.restore_point.id,
                    "appliedSteps": res.applied_steps,
                    "warnings": res.warnings,
                    "stage": self.ctl.prefs_store.get_onboarding_stage(),
                    "shouldLogout": True,
                }

            if method == "onboarding.completeWelcome":
                self.ctl.prefs_store.mark_get_started_completed()
                return {"stage": self.ctl.prefs_store.get_onboarding_stage()}

            if method == "onboarding.reset":
                self.ctl.prefs_store.reset_onboarding()
                return {"stage": self.ctl.prefs_store.get_onboarding_stage()}

            if method == "session.logout":
                delay_ms = int(p.get("delayMs", 350))
                ok, how = request_session_logout(delay_ms=delay_ms)
                return {"triggered": ok, "method": how}

            if method == "appearance.getState":
                return self._serialize_appearance_state()

            if method == "appearance.applySuite":
                was_first_time = self.ctl.prefs_store.get_onboarding_stage() == "wizard"
                res = self.ctl.apply_full_ubac_suite(on_progress=emit)
                return {
                    "warnings": res.warnings,
                    "appliedSteps": res.applied_steps,
                    "shouldLogout": was_first_time,
                    "state": self._serialize_appearance_state(),
                }

            if method == "appearance.setColorScheme":
                scheme = str(p.get("scheme") or "prefer-dark")
                res = self.ctl.themes.apply_color_scheme(scheme)
                return {
                    "matched": res.scheme_write.matched,
                    "actual": res.scheme_write.actual,
                    "state": self._serialize_appearance_state(),
                }

            if method == "appearance.setAccentColor":
                accent = str(p.get("accent") or "blue")
                res = self.ctl.themes.apply_accent_color(accent)
                return {
                    "variantAdjusted": res.variant_adjusted,
                    "notice": res.adjustment_notice,
                    "state": self._serialize_appearance_state(),
                }

            if method == "appearance.applyIconPack":
                name = str(p.get("iconTheme") or "Ubac-Icons-Dark")
                res = self.ctl.icons.apply_icon_theme(name)
                return {"warnings": res.warnings, "state": self._serialize_appearance_state()}

            if method == "appearance.restorePreviousIcons":
                rp = self.ctl.icons.restore_previous_icons()
                return {"restoredId": rp.id if rp else None, "state": self._serialize_appearance_state()}

            if method == "appearance.resetToUbuntuDefaults":
                use_polkit = bool(p.get("uninstallPackage", False))
                if use_polkit:
                    done = threading.Event()
                    outcome: dict[str, Any] = {"ok": False, "message": "Authorization timed out"}

                    def _cb(ok: bool, msg: str) -> None:
                        outcome["ok"] = ok
                        outcome["message"] = msg
                        done.set()

                    schedule_package_uninstall_async(_cb)
                    done.wait(timeout=120)
                    if not outcome["ok"]:
                        return {"ok": False, "message": outcome["message"], "actions": []}
                actions = self.ctl.reset_to_ubuntu_defaults()
                return {"ok": True, "message": "Ubuntu defaults restored", "actions": actions}

            if method == "wallpapers.listGroups":
                return {"groups": self._serialize_wallpaper_groups()}

            if method == "wallpapers.applyWallpaper":
                wp_id = str(p.get("id") or "")
                found = next((w for w in self.ctl.wallpapers.list_wallpapers() if w.id == wp_id), None)
                if found is None:
                    raise UbacError("UBAC-E310", f"Wallpaper '{wp_id}' not found")
                res = self.ctl.wallpapers.apply_wallpaper(found, use_for_both_modes=True)
                return {
                    "lightUri": res.light_uri,
                    "darkUri": res.dark_uri,
                    "state": self._serialize_appearance_state(),
                    "groups": self._serialize_wallpaper_groups(),
                }

            if method == "wallpapers.applySlideshow":
                folder = str(p.get("folderName") or "")
                grp = next((g for g in self.ctl.wallpapers.list_wallpaper_groups() if g.folder_name == folder), None)
                if grp is None:
                    raise UbacError("UBAC-E311", f"Wallpaper folder '{folder}' not found")
                secs = float(p.get("intervalSeconds", 300.0))
                self.ctl.wallpapers.apply_group_slideshow(grp, static_seconds=secs)
                return {
                    "state": self._serialize_appearance_state(),
                    "groups": self._serialize_wallpaper_groups(),
                }

            if method == "wallpapers.setPictureOptions":
                opt = str(p.get("option") or "zoom")
                wr = self.ctl.wallpapers.set_picture_options(opt)
                return {"matched": wr.matched, "actual": wr.actual, "state": self._serialize_appearance_state()}

            if method == "wallpapers.addLocalGroup":
                folder_path = Path(str(p.get("path") or ""))
                grp = self.ctl.wallpapers.add_local_wallpaper_group(folder_path)
                return {"folderName": grp.folder_name, "groups": self._serialize_wallpaper_groups()}

            if method == "wallpapers.fetchRepoGroups":
                url = str(p.get("url") or "").strip()
                emit(0.15, f"Fetching wallpaper folders from {url}...")
                groups = self.ctl.wallpapers.fetch_repo_wallpaper_groups(url, on_progress=lambda m: emit(0.55, m))
                emit(1.0, f"Added {len(groups)} wallpaper folder(s)")
                return {"addedFolders": [g.folder_name for g in groups], "groups": self._serialize_wallpaper_groups()}

            if method == "fonts.getWorkspace":
                return self._serialize_fonts_workspace()

            if method == "fonts.applyDraft":
                prev_rules = self.ctl.fonts.load_language_rules()
                prev_emoji = self.ctl.fonts.load_emoji_family()
                if "languageRules" in p and isinstance(p["languageRules"], list):
                    new_rules = [
                        LanguageFontRule(
                            lang_code=str(r.get("lang_code") or r.get("langCode") or ""),
                            sans_family=str(r.get("sans_family") or r.get("sansFamily") or ""),
                            serif_family=str(r.get("serif_family") or r.get("serifFamily") or ""),
                            mono_family=str(r.get("mono_family") or r.get("monoFamily") or ""),
                        )
                        for r in p["languageRules"]
                        if (r.get("lang_code") or r.get("langCode"))
                    ]
                    self.ctl.fonts.save_language_rules(new_rules)

                try:
                    if any(k in p for k in ("antialiasing", "hinting", "scalingFactor")):
                        self.ctl.fonts.set_text_scaling_and_rendering(
                            antialiasing=p.get("antialiasing"),
                            hinting=p.get("hinting"),
                            scaling_factor=float(p["scalingFactor"]) if p.get("scalingFactor") is not None else None,
                        )
                    res = self.ctl.fonts.apply_system_fonts(
                        interface_family=p.get("interfaceFamily"),
                        interface_size=float(p["interfaceSize"]) if p.get("interfaceSize") is not None else None,
                        document_family=p.get("documentFamily"),
                        document_size=float(p["documentSize"]) if p.get("documentSize") is not None else None,
                        monospace_family=p.get("monospaceFamily"),
                        monospace_size=float(p["monospaceSize"]) if p.get("monospaceSize") is not None else None,
                        emoji_family=p.get("emojiFamily"),
                        sync_browsers=bool(p.get("syncBrowsers", True)),
                        create_snapshot=True,
                        compile_unified=bool(p.get("compileUnified", True)),
                        on_progress=lambda msg: emit(0.5, msg),
                    )
                    emit(1.0, "Fonts applied system-wide")
                    return {
                        "warnings": res.warnings,
                        "glyphCount": res.compile_report.glyph_count if res.compile_report else 0,
                        "workspace": self._serialize_fonts_workspace(),
                    }
                except Exception:
                    self.ctl.fonts.save_language_rules(prev_rules)
                    self.ctl.fonts.save_emoji_family(prev_emoji)
                    raise

            if method == "fonts.applyUbacDefaults":
                emit(0.25, "Applying Ubac 25-entry macOS Font & Emoji Library...")
                res = self.ctl.fonts.apply_ubac_default_font_library(
                    sync_browsers=bool(p.get("syncBrowsers", True)),
                    create_snapshot=True,
                )
                emit(1.0, "Default Ubac fonts applied")
                return {"warnings": res.warnings, "workspace": self._serialize_fonts_workspace()}

            if method == "fonts.resetDefaults":
                actions = self.ctl.fonts.reset_all_to_defaults(remove_custom_fonts=bool(p.get("removeCustom", False)))
                return {"actions": actions, "workspace": self._serialize_fonts_workspace()}

            if method == "fonts.importCustomFiles":
                raw_paths = [Path(str(x)) for x in (p.get("paths") or [])]
                added = self.ctl.fonts.add_custom_font_files(raw_paths)
                return {
                    "addedFamilies": [f.family for f in added],
                    "workspace": self._serialize_fonts_workspace(),
                }

            if method == "fonts.removeCustomFont":
                slug = str(p.get("slug") or "")
                removed = self.ctl.fonts.remove_custom_font_family(slug)
                return {"removed": removed, "workspace": self._serialize_fonts_workspace()}

            if method == "fonts.syncOpenCatalog":
                entries, status_msg = self.ctl.fonts.refresh_open_fonts_from_network()
                all_lower = {f.family.lower() for f in self.ctl.fonts.list_installed_fonts()}
                return {
                    "statusMessage": status_msg,
                    "openFonts": [
                        {
                            "id": e.id,
                            "family": e.family,
                            "category": e.category,
                            "license": e.license,
                            "subsets": list(e.subsets),
                            "weights": list(e.weights),
                            "variable": e.variable,
                            "description": e.description,
                            "installed": e.family.lower() in all_lower,
                        }
                        for e in entries
                    ],
                }

            if method == "fonts.installOpenFont":
                font_id = str(p.get("id") or "")
                catalog = self.ctl.fonts.list_open_fonts(use_cache_only=False)
                entry = next((e for e in catalog if e.id == font_id or e.family.lower() == font_id.lower()), None)
                if entry is None:
                    raise UbacError("UBAC-E340", f"Open font '{font_id}' not found in catalog")
                fam, _dir = self.ctl.fonts.download_and_install_open_font(entry, on_progress=lambda m: emit(0.5, m))
                return {"installedFamily": fam.family, "workspace": self._serialize_fonts_workspace()}

            if method == "fonts.installEmojiPack":
                pack_id = str(p.get("id") or "")
                pack = next((pk for pk in self.ctl.fonts.list_emoji_packs() if pk.id == pack_id), None)
                if pack is None:
                    raise UbacError("UBAC-E341", f"Emoji pack '{pack_id}' not found")
                fam, _dir = self.ctl.fonts.download_and_install_emoji_pack(pack, on_progress=lambda m: emit(0.5, m))
                return {"installedFamily": fam.family, "workspace": self._serialize_fonts_workspace()}

            if method == "extensions.list":
                return {"extensions": self._serialize_extensions()}

            if method == "extensions.installAll":
                cnt, msgs = self.ctl.extensions.install_missing_ubac_extensions()
                return {"installedCount": cnt, "messages": msgs, "extensions": self._serialize_extensions()}

            if method == "extensions.installOne":
                uuid = str(p.get("uuid") or "")
                ok, msg = self.ctl.extensions.install_extension(uuid, enable_after=True)
                return {"ok": ok, "message": msg, "extensions": self._serialize_extensions()}

            if method == "extensions.setEnabled":
                uuid = str(p.get("uuid") or "")
                enabled = bool(p.get("enabled", True))
                ok = self.ctl.extensions.set_extension_enabled(uuid, enabled)
                return {"ok": ok, "extensions": self._serialize_extensions()}

            if method == "extensions.setKey":
                uuid = str(p.get("uuid") or "")
                schema_id = str(p.get("schemaId") or "")
                key_name = str(p.get("keyName") or "")
                val = p.get("value")
                res = self.ctl.extensions.set_extension_key(uuid, schema_id, key_name, val)
                return {
                    "matched": res.write_result.matched,
                    "actual": res.write_result.actual,
                    "warning": res.write_result.warning,
                    "extensions": self._serialize_extensions(),
                }

            if method == "extensions.openNativePrefs":
                uuid = str(p.get("uuid") or "")
                ok, msg = self.ctl.extensions.open_extension_prefs(uuid)
                return {"ok": ok, "message": msg}

            if method == "performance.getState":
                return self._serialize_performance()

            if method == "performance.applyProfile":
                slug = str(p.get("profile") or "balanced")
                rep = self.ctl.performance.apply_profile(slug, theme_engine=self.ctl.themes)
                return {
                    "warnings": rep.warnings,
                    "actionsApplied": rep.actions_applied,
                    "performance": self._serialize_performance(),
                }

            if method == "performance.setAnimations":
                enabled = bool(p.get("enabled", True))
                self.ctl.performance.set_animations_enabled(enabled)
                return {"performance": self._serialize_performance()}

            if method == "performance.undoEntry":
                eid = str(p.get("entryId") or "")
                ok = self.ctl.performance.undo_journal_entry(eid, theme_engine=self.ctl.themes)
                return {"ok": ok, "performance": self._serialize_performance()}

            if method == "backups.list":
                return self._serialize_backups()

            if method == "backups.create":
                desc = str(p.get("description") or "Manual snapshot")
                rp = self.ctl.backup.create_restore_point(trigger="manual", description=desc)
                return {"point": asdict(rp), "backups": self._serialize_backups()}

            if method == "backups.restore":
                pid = str(p.get("id") or "")
                keys_only = bool(p.get("keysOnly", False))
                rp = self.ctl.backup.restore(pid, keys_only=keys_only)
                return {"restoredId": rp.id, "backups": self._serialize_backups(), "appearance": self._serialize_appearance_state()}

            if method == "backups.setPinned":
                pid = str(p.get("id") or "")
                pinned = bool(p.get("pinned", False))
                self.ctl.backup.set_pinned(pid, pinned)
                return {"backups": self._serialize_backups()}

            if method == "backups.delete":
                pid = str(p.get("id") or "")
                self.ctl.backup.delete_restore_point(pid)
                return {"backups": self._serialize_backups()}

            if method == "backups.exportArchive":
                pid = str(p.get("id") or "")
                out_path = Path(str(p.get("outputPath") or ""))
                saved = self.ctl.backup.export_archive(pid, out_path)
                return {"path": str(saved)}

            if method == "backups.importArchive":
                archive_path = Path(str(p.get("archivePath") or ""))
                rp = self.ctl.backup.import_archive(archive_path)
                return {"point": asdict(rp), "backups": self._serialize_backups()}

            if method == "prefs.update":
                prefs = self.ctl.prefs_store.load()
                if "maxRestorePoints" in p:
                    prefs.max_restore_points = max(1, min(50, int(p["maxRestorePoints"])))
                if "keepOnlyLatest" in p:
                    prefs.keep_only_latest_restore_point = bool(p["keepOnlyLatest"])
                if "watchExternalChanges" in p:
                    prefs.watch_external_changes = bool(p["watchExternalChanges"])
                self.ctl.prefs_store.save(prefs)
                return {"preferences": asdict(prefs)}

            if method == "system.getAbout":
                live = self.ctl.gsettings.snapshot_live_appearance()
                return {
                    "system": probe_about_info(self.ctl.dbus),
                    "app": {
                        "name": "Ubac",
                        "version": VERSION,
                        "edition": "macOS Desktop Experience for Ubuntu",
                        "license": "GNU GPL v3.0+",
                        "engine": "Tauri 2, React, and Python GNOME Engine",
                        "activeTheme": live.get("gtk_theme", "Adwaita"),
                        "activeIcons": live.get("icon_theme", "Adwaita"),
                        "activeScheme": live.get("color_scheme", "prefer-dark"),
                    },
                    "developer": {
                        "name": "Muhammad Uzair",
                        "handle": "@uzairshahidgithub",
                        "profileUrl": GITHUB_PROFILE_URL,
                        "repoUrl": GITHUB_REPO_URL,
                        "issuesUrl": f"{GITHUB_REPO_URL}/issues",
                        "releasesUrl": f"{GITHUB_REPO_URL}/releases",
                        "email": SUPPORT_EMAIL,
                        "creditNote": "Created for Ubuntu users who want a clean, fast Mac-style desktop without fighting manual configs.",
                    },
                }

            if method == "system.checkUpdate":
                return _check_github_updates(VERSION)

            if method == "system.openUrl":
                raw_url = str(p.get("url") or "").strip()
                if not raw_url.startswith(("https://", "http://", "mailto:")):
                    raise UbacError("UBAC-E102", "Only web links and mailto addresses can be opened.")
                opener = shutil.which("xdg-open") or shutil.which("gio")
                if opener and not os.environ.get("UBAC_DISABLE_OPEN_URL"):
                    cmd = [opener, "open", raw_url] if Path(opener).name == "gio" else [opener, raw_url]
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return {"opened": True, "url": raw_url}
                return {"opened": False, "url": raw_url}

            raise UbacError("UBAC-RPC-UNKNOWN", f"Unknown RPC method: {method}")


def _run_self_check() -> int:
    import time

    t0 = time.perf_counter()
    ctl = UbacController()
    rep = probe_system(ctl.dbus)
    ubac_th = ctl.themes.get_ubac_theme()
    icons = ctl.icons.list_ubac_icon_packs()
    wallpapers = ctl.wallpapers.list_wallpapers()
    exts = ctl.extensions.list_ubac_extensions(include_schema_keys=False)
    ubac_icon = asset_path("icons/ubac.png")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(f"Ubac {VERSION} self-check completed in {elapsed_ms:.1f} ms")
    print(f"  OS / GNOME / Session : {rep.distro_name} / {rep.gnome_version} / {rep.session_type}")
    print(f"  Canonical app icon   : {ubac_icon} (exists={ubac_icon.is_file()})")
    print(f"  Ubac theme           : {ubac_th.name if ubac_th else 'missing'}")
    print(f"  Ubac icon packs      : {[i.internal_name for i in icons]}")
    print(f"  MacOS-26 wallpapers  : {len(wallpapers)}")
    print(f"  Ubac extensions      : {sum(1 for e in exts if e.installed)}/{len(exts)} installed")
    return 0


def _serve_stdio(bridge: UbacRpcBridge) -> int:
    stdout_lock = threading.Lock()

    def _emit_line(payload: dict[str, Any]) -> None:
        line = json.dumps(_to_json_safe(payload))
        with stdout_lock:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    asset_srv = UbacAssetServer(bridge, host="127.0.0.1", port=0)
    base_url = asset_srv.start()
    bridge.asset_base_url = base_url
    _emit_line({"ready": True, "assetBaseUrl": base_url, "version": VERSION})

    try:
        for raw_line in sys.stdin:
            text = raw_line.strip()
            if not text:
                continue
            try:
                req = json.loads(text)
            except Exception:
                _emit_line({"id": None, "ok": False, "error": {"code": "UBAC-RPC-PARSE", "message": "Invalid JSON"}})
                continue

            req_id = req.get("id")
            method = str(req.get("method", ""))
            params = req.get("params") or {}

            def _handle_one(rid: Any = req_id, m: str = method, prm: dict[str, Any] = params) -> None:
                def _on_prog(frac: float, msg: str) -> None:
                    _emit_line({"event": "progress", "id": rid, "fraction": float(frac), "message": str(msg)})

                try:
                    result = bridge.dispatch(m, prm, on_progress=_on_prog)
                    _emit_line({"id": rid, "ok": True, "result": result})
                except UbacError as exc:
                    _emit_line({"id": rid, "ok": False, "error": {"code": exc.code, "message": exc.message, "details": exc.details}})
                except Exception as exc:
                    _emit_line({"id": rid, "ok": False, "error": {"code": "UBAC-RPC-ERR", "message": str(exc), "details": traceback.format_exc()}})

            threading.Thread(target=_handle_one, daemon=True).start()
    finally:
        asset_srv.stop()
    return 0


def _serve_http(port: int, sandbox: bool, initial_stage: str | None) -> int:
    sandbox_dir: str | None = None
    try:
        if sandbox:
            sandbox_dir = tempfile.mkdtemp(prefix="ubac-rpc-sandbox-")
            sp = Path(sandbox_dir)
            for sub in ("config", "data", "cache", "run"):
                (sp / sub).mkdir(parents=True, exist_ok=True)
            os.chmod(sp / "run", 0o700)
            os.environ["XDG_CONFIG_HOME"] = str(sp / "config")
            os.environ["XDG_DATA_HOME"] = str(sp / "data")
            os.environ["XDG_CACHE_HOME"] = str(sp / "cache")
            os.environ["XDG_RUNTIME_DIR"] = str(sp / "run")
            os.environ["GSETTINGS_BACKEND"] = "memory"
            os.environ["UBAC_DISABLE_LOGOUT"] = "1"
            ps = PreferencesStore(config_path=sp / "config" / "ubac" / "preferences.json")
            ctl = UbacController(prefs_store=ps)
        else:
            ctl = UbacController()

        if initial_stage == "wizard":
            ctl.prefs_store.reset_onboarding()
        elif initial_stage == "get_started":
            ctl.prefs_store.mark_wizard_applied()
        elif initial_stage == "dashboard":
            ctl.prefs_store.mark_get_started_completed()

        bridge = UbacRpcBridge(ctl)
        asset_srv = UbacAssetServer(bridge, host="127.0.0.1", port=port)
        base_url = asset_srv.start()
        bridge.asset_base_url = base_url
        print(json.dumps({"ready": True, "assetBaseUrl": base_url, "version": VERSION, "sandbox": sandbox}), flush=True)
        stop_ev = threading.Event()
        try:
            stop_ev.wait()
        except KeyboardInterrupt:
            pass
        finally:
            asset_srv.stop()
    finally:
        if sandbox_dir:
            shutil.rmtree(sandbox_dir, ignore_errors=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ubac-rpc-bridge")
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--http-server", action="store_true")
    parser.add_argument("--port", type=int, default=47821)
    parser.add_argument("--sandbox", action="store_true")
    parser.add_argument("--stage", choices=("wizard", "get_started", "dashboard"), default=None)
    args = parser.parse_args(argv)

    if args.self_check:
        return _run_self_check()
    if args.http_server:
        return _serve_http(args.port, args.sandbox, args.stage)
    return _serve_stdio(UbacRpcBridge())


if __name__ == "__main__":
    raise SystemExit(main())
