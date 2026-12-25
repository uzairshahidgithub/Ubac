"""Operational preferences, first-run state markers, and XDG/installed asset resolution.

IMPORTANT INVARIANT: This module NEVER stores appearance settings (GTK theme,
icon theme, accent color, color scheme, wallpaper, or animation state). All
appearance state lives exclusively in authoritative GNOME GSettings/dconf keys.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import shutil
from typing import Any

HICOLOR_SIZES: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256, 512)


def get_xdg_config_home() -> Path:
    env = os.environ.get("XDG_CONFIG_HOME")
    return Path(env) if env else (Path.home() / ".config")


def get_xdg_data_home() -> Path:
    env = os.environ.get("XDG_DATA_HOME")
    return Path(env) if env else (Path.home() / ".local" / "share")


def get_xdg_cache_home() -> Path:
    env = os.environ.get("XDG_CACHE_HOME")
    return Path(env) if env else (Path.home() / ".cache")


def get_ubac_config_dir() -> Path:
    return get_xdg_config_home() / "ubac"


def get_ubac_data_dir() -> Path:
    return get_xdg_data_home() / "ubac"


def get_ubac_cache_dir() -> Path:
    return get_xdg_cache_home() / "ubac"


def get_restore_points_dir() -> Path:
    return get_ubac_data_dir() / "restore-points"


def get_cas_dir() -> Path:
    return get_ubac_data_dir() / "cas"


def get_wizard_applied_marker() -> Path:
    """Marker written after Wizard transaction succeeds (triggers Get Started screen)."""
    return get_ubac_data_dir() / "wizard-applied.marker"


def get_first_run_complete_marker() -> Path:
    """Crash-safe marker written ONLY after Get Started transitions into the Dashboard."""
    return get_ubac_data_dir() / "first-run-complete.marker"


def asset_path(relative: str) -> Path:
    """Single runtime helper resolving Ubac bundled assets (installed path first, then source tree).

    Order of precedence (Addendum v2 §A.5 & §C.2):
    1. Explicit `UBAC_ASSETS_DIR` override (used in isolated test harnesses).
    2. Installed `/usr/share/ubac/assets/<relative>` and `/usr/share/ubac/<relative>`.
    3. In-tree `<repo>/assets/<relative>`.
    """
    rel = relative.lstrip("/")
    override = os.environ.get("UBAC_ASSETS_DIR")
    if override:
        cand = Path(override) / rel
        if cand.exists():
            return cand

    for installed_base in (Path("/usr/share/ubac/assets"), Path("/usr/share/ubac")):
        cand = installed_base / rel
        if cand.exists():
            return cand

    source_base = Path(__file__).resolve().parent.parent / "assets"
    return source_base / rel


def resolve_assets_root() -> Path:
    """Resolve root bundled assets directory (installed first, then source tree)."""
    override = os.environ.get("UBAC_ASSETS_DIR")
    if override:
        p = Path(override)
        if p.is_dir():
            return p

    pkg_assets = Path("/usr/share/ubac/assets")
    if pkg_assets.is_dir():
        return pkg_assets

    return Path(__file__).resolve().parent.parent / "assets"


def ensure_user_hicolor_icons() -> Path | None:
    """Install `~/.local/share/icons/hicolor/.../apps/ubac.png` fallback when system hicolor is absent."""
    sys_icon = Path("/usr/share/icons/hicolor/128x128/apps/ubac.png")
    if sys_icon.is_file() and not os.environ.get("UBAC_FORCE_USER_HICOLOR"):
        return sys_icon

    src_png = asset_path("icons/ubac.png")
    if not src_png.is_file():
        return None

    user_hicolor = get_xdg_data_home() / "icons" / "hicolor"
    sentinel = user_hicolor / "128x128" / "apps" / "ubac.png"
    if sentinel.is_file() and (user_hicolor / "scalable" / "apps" / "ubac.png").is_file():
        return sentinel

    try:
        import gi

        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf

        for size in HICOLOR_SIZES:
            out_dir = user_hicolor / f"{size}x{size}" / "apps"
            out_dir.mkdir(parents=True, exist_ok=True)
            out_file = out_dir / "ubac.png"
            if not out_file.is_file():
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(src_png), size, size, True)
                if pb is not None:
                    pb.savev(str(out_file), "png", [], [])

        scalable_dir = user_hicolor / "scalable" / "apps"
        scalable_dir.mkdir(parents=True, exist_ok=True)
        largest = user_hicolor / "512x512" / "apps" / "ubac.png"
        if largest.is_file():
            shutil.copy2(largest, scalable_dir / "ubac.png")
        else:
            shutil.copy2(src_png, scalable_dir / "ubac.png")
        return sentinel
    except Exception:
        return None


def resolve_helper_path() -> Path:
    """Resolve the Polkit privileged helper script path."""
    override = os.environ.get("UBAC_PRIVILEGED_HELPER")
    if override:
        return Path(override)
    installed = Path("/usr/libexec/ubac/ubac-privileged-helper")
    if installed.exists():
        return installed
    return Path(__file__).resolve().parent.parent / "system-integration" / "ubac-privileged-helper"


@dataclass
class UbacPreferences:
    """Strictly operational preferences (zero shadow appearance state)."""

    schema_version: int = 1
    wizard_completed: bool = False
    get_started_completed: bool = False
    max_restore_points: int = 5
    keep_only_latest_restore_point: bool = False
    create_restore_before_next_change: bool = True
    pair_wallpapers_with_mode: bool = True
    use_single_wallpaper_both_modes: bool = True
    watch_external_changes: bool = False
    active_profile_hint: str = "balanced"
    icon_api_enabled: bool = False
    icon_api_mode: str = "custom"
    icon_api_key: str = ""

    @property
    def effective_retention_limit(self) -> int:
        if self.keep_only_latest_restore_point:
            return 1
        return max(1, min(50, int(self.max_restore_points)))


class PreferencesStore:
    """Atomic JSON persistence + crash-safe marker files for first-run onboarding."""

    def __init__(self, config_path: Path | None = None) -> None:
        self._custom_path = config_path

    @property
    def path(self) -> Path:
        if self._custom_path is not None:
            return self._custom_path
        return get_ubac_config_dir() / "preferences.json"

    @property
    def _marker_dir(self) -> Path:
        if self._custom_path is not None:
            return self._custom_path.parent
        return get_ubac_data_dir()

    @property
    def wizard_marker_path(self) -> Path:
        return self._marker_dir / "wizard-applied.marker"

    @property
    def complete_marker_path(self) -> Path:
        return self._marker_dir / "first-run-complete.marker"

    def get_onboarding_stage(self) -> str:
        """Return `'wizard'`, `'get_started'`, or `'dashboard'`.

        Crash-safe ordering:
        - `'dashboard'` ONLY if `first-run-complete.marker` exists (or `get_started_completed` is True).
        - `'get_started'` if wizard apply succeeded (`wizard-applied.marker` or `wizard_completed`)
          but Get Started has not yet completed its transition into the dashboard.
        - `'wizard'` on fresh install or after `--reset-wizard`.
        """
        prefs = self.load()
        if self.complete_marker_path.is_file() or prefs.get_started_completed:
            return "dashboard"
        if self.wizard_marker_path.is_file() or prefs.wizard_completed:
            return "get_started"
        return "wizard"

    def mark_wizard_applied(self, create_restore_next_time: bool = True, profile: str = "balanced") -> None:
        self._marker_dir.mkdir(parents=True, exist_ok=True)
        self.wizard_marker_path.write_text("applied\n", encoding="utf-8")
        prefs = self.load()
        prefs.wizard_completed = True
        prefs.get_started_completed = False
        prefs.active_profile_hint = profile
        prefs.create_restore_before_next_change = create_restore_next_time
        self.save(prefs)
        self.complete_marker_path.unlink(missing_ok=True)

    def mark_get_started_completed(self) -> None:
        """Called ONLY after the dashboard transition has completed and dashboard is visible."""
        self._marker_dir.mkdir(parents=True, exist_ok=True)
        self.complete_marker_path.write_text("completed\n", encoding="utf-8")
        prefs = self.load()
        prefs.wizard_completed = True
        prefs.get_started_completed = True
        self.save(prefs)

    def reset_onboarding(self) -> None:
        self.wizard_marker_path.unlink(missing_ok=True)
        self.complete_marker_path.unlink(missing_ok=True)
        prefs = self.load()
        prefs.wizard_completed = False
        prefs.get_started_completed = False
        self.save(prefs)

    def load(self) -> UbacPreferences:
        p = self.path
        if not p.is_file():
            return UbacPreferences()
        try:
            raw: dict[str, Any] = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return UbacPreferences()
        valid_fields = {f for f in UbacPreferences.__dataclass_fields__}
        filtered = {k: v for k, v in raw.items() if k in valid_fields}
        return UbacPreferences(**filtered)

    def save(self, prefs: UbacPreferences) -> None:
        p = self.path
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        payload = json.dumps(asdict(prefs), indent=2, sort_keys=True) + "\n"
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, p)
