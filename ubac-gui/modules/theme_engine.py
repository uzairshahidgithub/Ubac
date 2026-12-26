"""Theme orchestration: GTK3/GTK4/Shell theme installation, accent color
synchronization (with automatic fixed-variant switching), and light/dark mode."""

from __future__ import annotations

import configparser
from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
from typing import TYPE_CHECKING
import uuid

from modules.backup import BackupManager, RestorePoint
from modules.desktop_skin import DesktopSkinManager
from prefs import get_xdg_data_home, resolve_assets_root
from system.dbus_theme import GnomeShellDBusClient, ShellReloadResult
from system.dconf_backup import DconfController
from system.gsettings_ctl import (
    SCHEMA_INTERFACE,
    STANDARD_ACCENT_PALETTE,
    GSettingsController,
    WriteResult,
)

if TYPE_CHECKING:
    from modules.wallpaper_manager import WallpaperManager

KNOWN_ACCENT_SLUGS: tuple[str, ...] = tuple(slug for slug, _, _ in STANDARD_ACCENT_PALETTE)


@dataclass
class ThemeInfo:
    name: str
    display_name: str
    source_path: Path
    scope: str  # "bundled" | "user" | "system"
    has_gtk3: bool
    has_gtk4: bool
    has_shell: bool
    is_solid: bool
    mode: str  # "dark" | "light" | "adaptive"
    supports_dynamic_accent: bool
    family_base: str
    fixed_accent: str = ""
    comment: str = ""


@dataclass
class ThemeApplyResult:
    theme_name: str
    installed_path: Path | None
    gtk_write: WriteResult
    shell_result: ShellReloadResult | None
    restore_point: RestorePoint | None
    warnings: list[str] = field(default_factory=list)


@dataclass
class AccentApplyResult:
    accent: str
    accent_write: WriteResult | None
    variant_adjusted: bool
    previous_gtk_theme: str
    adjusted_gtk_theme: str
    gtk_write: WriteResult | None
    adjustment_notice: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass
class ColorSchemeApplyResult:
    color_scheme: str
    scheme_write: WriteResult
    wallpaper_synced: bool = False
    warnings: list[str] = field(default_factory=list)


def _split_fixed_accent(theme_name: str) -> tuple[str, str]:
    lower = theme_name.lower()
    for slug in KNOWN_ACCENT_SLUGS:
        suffix = f"-{slug}"
        if lower.endswith(suffix) and len(theme_name) > len(suffix):
            return theme_name[: -len(suffix)], slug
    return theme_name, ""


def _detect_dynamic_accent(theme_dir: Path, fixed_accent: str, meta: configparser.RawConfigParser) -> bool:
    if meta.has_option("X-GNOME-Metatheme", "X-Ubac-Dynamic-Accent"):
        val = meta.get("X-GNOME-Metatheme", "X-Ubac-Dynamic-Accent").strip().lower()
        return val in ("true", "1", "yes")
    if meta.has_option("Desktop Entry", "X-Ubac-Dynamic-Accent"):
        val = meta.get("Desktop Entry", "X-Ubac-Dynamic-Accent").strip().lower()
        return val in ("true", "1", "yes")
    if fixed_accent:
        return False

    for rel in ("gtk-4.0/gtk.css", "gtk-3.0/gtk.css"):
        css_file = theme_dir / rel
        if css_file.is_file():
            try:
                head = css_file.read_text(encoding="utf-8", errors="ignore")[:65536]
                if "@accent_bg_color" in head or "--accent-bg-color" in head:
                    return True
            except OSError:
                continue
    return False


class ThemeEngine:
    """Discovers, installs, and applies GTK/Shell themes, accents, and color schemes."""

    def __init__(
        self,
        gsettings_ctl: GSettingsController,
        dconf_ctl: DconfController,
        dbus_client: GnomeShellDBusClient,
        backup_mgr: BackupManager,
        icon_mgr: object | None = None,
    ) -> None:
        self._gs = gsettings_ctl
        self._dconf = dconf_ctl
        self._dbus = dbus_client
        self._backup = backup_mgr
        self._icons = icon_mgr
        self._skin = DesktopSkinManager(gsettings_ctl)

    @property
    def user_themes_dir(self) -> Path:
        return get_xdg_data_home() / "themes"

    def _inspect_theme_dir(self, theme_dir: Path, scope: str) -> ThemeInfo | None:
        if not theme_dir.is_dir() or theme_dir.name.startswith("."):
            return None
        has_gtk3 = (theme_dir / "gtk-3.0").is_dir()
        has_gtk4 = (theme_dir / "gtk-4.0").is_dir()
        has_shell = (theme_dir / "gnome-shell").is_dir()
        if not (has_gtk3 or has_gtk4 or has_shell):
            return None

        meta = configparser.RawConfigParser(interpolation=None, strict=False)
        idx = theme_dir / "index.theme"
        if idx.is_file():
            try:
                meta.read(idx, encoding="utf-8")
            except configparser.Error:
                pass

        display_name = theme_dir.name
        comment = ""
        for section in ("Desktop Entry", "X-GNOME-Metatheme"):
            if meta.has_option(section, "Name"):
                display_name = meta.get(section, "Name").strip() or display_name
            if meta.has_option(section, "Comment") and not comment:
                comment = meta.get(section, "Comment").strip()

        family_base, fixed_accent = _split_fixed_accent(theme_dir.name)
        dynamic = _detect_dynamic_accent(theme_dir, fixed_accent, meta)
        lower_name = theme_dir.name.lower()
        is_solid = "solid" in lower_name
        if "dark" in lower_name:
            mode = "dark"
        elif "light" in lower_name:
            mode = "light"
        else:
            mode = "adaptive"

        return ThemeInfo(
            name=theme_dir.name,
            display_name=display_name,
            source_path=theme_dir,
            scope=scope,
            has_gtk3=has_gtk3,
            has_gtk4=has_gtk4,
            has_shell=has_shell,
            is_solid=is_solid,
            mode=mode,
            supports_dynamic_accent=dynamic,
            family_base=family_base,
            fixed_accent=fixed_accent,
            comment=comment,
        )

    def list_themes(self) -> list[ThemeInfo]:
        """Discover bundled Ubac theme and installed GTK/Shell themes."""
        found: dict[str, ThemeInfo] = {}
        search_order: list[tuple[Path, str]] = [
            (Path("/usr/share/themes"), "system"),
            (Path.home() / ".themes", "user"),
            (self.user_themes_dir, "user"),
            (resolve_assets_root() / "themes", "bundled"),
        ]
        for root, scope in search_order:
            if not root.is_dir():
                continue
            for child in sorted(root.iterdir()):
                info = self._inspect_theme_dir(child, scope)
                if info is None:
                    continue
                if info.name in found and found[info.name].scope in ("user", "system") and scope == "bundled":
                    continue
                found[info.name] = info

        return sorted(
            found.values(),
            key=lambda t: (0 if t.name == "Ubac" else 1, t.name.lower()),
        )

    def get_ubac_theme(self) -> ThemeInfo | None:
        """Return the canonical Ubac theme (from bundled assets or installed user/system path)."""
        bundled = resolve_assets_root() / "themes" / "Ubac"
        user_dir = self.user_themes_dir / "Ubac"
        legacy_dir = Path.home() / ".themes" / "Ubac"
        if bundled.is_dir():
            scope = "user" if user_dir.is_dir() else "bundled"
            return self._inspect_theme_dir(user_dir if user_dir.is_dir() else bundled, scope)
        for cand, sc in ((user_dir, "user"), (legacy_dir, "user")):
            if cand.is_dir():
                return self._inspect_theme_dir(cand, sc)
        return self.get_theme("Ubac")

    def get_theme(self, theme_name: str) -> ThemeInfo | None:
        for t in self.list_themes():
            if t.name == theme_name:
                return t
        return None

    def _ensure_theme_installed_user_scope(self, theme_name: str) -> tuple[ThemeInfo | None, Path | None]:
        """Copy bundled theme into ~/.local/share/themes/<theme_name> (and ~/.themes fallback)."""
        sys_dir = Path("/usr/share/themes") / theme_name
        user_dir = self.user_themes_dir / theme_name
        bundled_dir = resolve_assets_root() / "themes" / theme_name

        if bundled_dir.is_dir():
            self.user_themes_dir.mkdir(parents=True, exist_ok=True)
            need_sync = not user_dir.is_dir()
            if not need_sync:
                b_css = bundled_dir / "gnome-shell" / "gnome-shell.css"
                u_css = user_dir / "gnome-shell" / "gnome-shell.css"
                if b_css.is_file() and (
                    not u_css.is_file()
                    or b_css.stat().st_size != u_css.stat().st_size
                    or b_css.stat().st_mtime_ns != u_css.stat().st_mtime_ns
                ):
                    need_sync = True
            if need_sync:
                staging = self.user_themes_dir / f".staging-{theme_name}-{uuid.uuid4().hex[:6]}"
                shutil.copytree(bundled_dir, staging, symlinks=True)
                if user_dir.exists() or user_dir.is_symlink():
                    if user_dir.is_symlink():
                        user_dir.unlink()
                    else:
                        shutil.rmtree(user_dir)
                os.replace(staging, user_dir)
            # Also mirror into ~/.themes/<theme_name> for legacy GTK3/Shell lookups if missing
            legacy_root = Path.home() / ".themes"
            legacy_target = legacy_root / theme_name
            if not legacy_target.exists():
                legacy_root.mkdir(parents=True, exist_ok=True)
                try:
                    legacy_target.symlink_to(user_dir)
                except OSError:
                    pass
            return self._inspect_theme_dir(user_dir, "user"), user_dir

        if user_dir.is_dir():
            return self._inspect_theme_dir(user_dir, "user"), user_dir
        if sys_dir.is_dir():
            return self._inspect_theme_dir(sys_dir, "system"), sys_dir

        legacy_dir = Path.home() / ".themes" / theme_name
        if legacy_dir.is_dir():
            return self._inspect_theme_dir(legacy_dir, "user"), legacy_dir
        return None, None

    def resolve_accent_variant(self, current_theme_name: str, target_accent: str) -> str | None:
        """If `current_theme_name` uses fixed accent variants, return matching `<Base>-<Accent>` theme name."""
        themes_by_name = {t.name: t for t in self.list_themes()}
        lower_map = {name.lower(): name for name in themes_by_name}

        current_info = themes_by_name.get(current_theme_name)
        if current_info is not None and current_info.supports_dynamic_accent:
            return None

        base = current_info.family_base if current_info else _split_fixed_accent(current_theme_name)[0]
        candidate_lower = f"{base}-{target_accent}".lower()
        if candidate_lower in lower_map:
            resolved = lower_map[candidate_lower]
            if resolved != current_theme_name:
                return resolved
        return None

    # ------------------------------------------------------------------
    # Mutations (Authoritative GSettings writes + Failure Isolation)
    # ------------------------------------------------------------------
    def apply_theme(
        self,
        theme_name: str,
        create_snapshot: bool = True,
        apply_shell: bool = True,
        strict: bool = False,
    ) -> ThemeApplyResult:
        user_target = self.user_themes_dir / theme_name
        target_dirs = [("themes", theme_name, user_target)]

        def _op(rp: RestorePoint | None) -> ThemeApplyResult:
            info, installed_path = self._ensure_theme_installed_user_scope(theme_name)
            warnings: list[str] = []

            gtk_write = self._gs.set_string(SCHEMA_INTERFACE, "gtk-theme", theme_name, strict=strict)
            if not gtk_write.matched:
                warnings.append(gtk_write.warning)

            if theme_name == "Ubac":
                cur_scheme = self._gs.get_string(SCHEMA_INTERFACE, "color-scheme", "prefer-dark")
                self._skin.sync_user_gtk_config(cur_scheme)

            shell_res: ShellReloadResult | None = None
            if apply_shell and (info is None or info.has_shell):
                # Failure isolation: shell theme reload issues NEVER revert GTK theme changes
                shell_res = self._dbus.apply_shell_theme(theme_name, self._gs, self._dconf)
                if not shell_res.live_reloaded:
                    warnings.append(shell_res.message)

            return ThemeApplyResult(
                theme_name=theme_name,
                installed_path=installed_path,
                gtk_write=gtk_write,
                shell_result=shell_res,
                restore_point=rp,
                warnings=warnings,
            )

        if create_snapshot:
            _rp, res = self._backup.run_transaction(
                trigger="theme",
                description=f"Apply theme '{theme_name}'",
                operation=_op,
                target_directories=target_dirs,
                always_create_point=True,
            )
            return res
        return _op(None)

    def apply_accent_color(
        self,
        accent: str,
        create_snapshot: bool = False,
        strict: bool = False,
    ) -> AccentApplyResult:
        accent_slug = accent.strip().lower()
        previous_gtk = self._gs.get_string(SCHEMA_INTERFACE, "gtk-theme")
        matching_variant = self.resolve_accent_variant(previous_gtk, accent_slug)

        target_dirs: list[tuple[str, str, Path]] = []
        if matching_variant:
            target_dirs.append(("themes", matching_variant, self.user_themes_dir / matching_variant))

        def _op(_rp: RestorePoint | None) -> AccentApplyResult:
            warnings: list[str] = []
            accent_write: WriteResult | None = None

            if self._gs.supports_accent_color() and self._gs.is_accent_value_valid(accent_slug):
                accent_write = self._gs.set_string(
                    SCHEMA_INTERFACE, "accent-color", accent_slug, strict=strict
                )
                if not accent_write.matched:
                    warnings.append(accent_write.warning)
            elif not self._gs.supports_accent_color():
                warnings.append(
                    "GNOME schema pre-47 does not expose 'accent-color'; using GTK theme accent variants."
                )

            gtk_write: WriteResult | None = None
            adjusted = False
            adjusted_name = previous_gtk
            notice = ""

            if matching_variant:
                self._ensure_theme_installed_user_scope(matching_variant)
                gtk_write = self._gs.set_string(
                    SCHEMA_INTERFACE, "gtk-theme", matching_variant, strict=strict
                )
                if not gtk_write.matched:
                    warnings.append(gtk_write.warning)
                adjusted = True
                adjusted_name = matching_variant
                notice = (
                    f"GTK theme variant automatically adjusted from '{previous_gtk}' "
                    f"to '{matching_variant}' to match the {accent_slug.title()} accent."
                )

            return AccentApplyResult(
                accent=accent_slug,
                accent_write=accent_write,
                variant_adjusted=adjusted,
                previous_gtk_theme=previous_gtk,
                adjusted_gtk_theme=adjusted_name,
                gtk_write=gtk_write,
                adjustment_notice=notice,
                warnings=warnings,
            )

        if create_snapshot:
            _rp, res = self._backup.run_transaction(
                trigger="theme",
                description=f"Change accent color to '{accent_slug}'",
                operation=_op,
                target_directories=target_dirs,
                always_create_point=True,
            )
            return res
        return _op(None)

    def apply_color_scheme(
        self,
        scheme: str,
        wallpaper_mgr: WallpaperManager | None = None,
        pair_wallpapers: bool = False,
        strict: bool = False,
    ) -> ColorSchemeApplyResult:
        if scheme not in ("prefer-light", "prefer-dark", "default"):
            raise ValueError(f"Invalid color-scheme: {scheme!r}")
        wr = self._gs.set_string(SCHEMA_INTERFACE, "color-scheme", scheme, strict=strict)
        warnings: list[str] = []
        if not wr.matched:
            warnings.append(wr.warning)

        if self._gs.get_string(SCHEMA_INTERFACE, "gtk-theme", "") == "Ubac":
            self._skin.sync_user_gtk_config(scheme)
            is_dark_mode = scheme == "prefer-dark"
            self._skin.configure_dock(
                is_dark=is_dark_mode,
                enable_blur=True,
            )

        # Synchronize Dark/Light Ubac icon theme automatically when switching mode
        cur_icon = self._gs.get_string(SCHEMA_INTERFACE, "icon-theme", "")
        if cur_icon.startswith("Ubac-Icons") or self._gs.get_string(SCHEMA_INTERFACE, "gtk-theme", "") == "Ubac":
            target_icon_pack = "Ubac-Icons-Dark" if scheme == "prefer-dark" else "Ubac-Icons-Light"
            icon_mgr = self._icons
            if icon_mgr is None:
                from modules.icon_manager import IconManager

                icon_mgr = IconManager(self._gs, self._backup)
            try:
                icon_mgr.apply_icon_theme(target_icon_pack, create_snapshot=False)
                if self._gs.has_schema("org.gnome.shell.extensions.dock", "icon-style"):
                    self._gs.set_string(
                        "org.gnome.shell.extensions.dock",
                        "icon-style",
                        "dark" if scheme == "prefer-dark" else "default",
                        strict=False,
                    )
            except Exception:
                pass

        synced = False
        if pair_wallpapers and wallpaper_mgr is not None:
            synced = wallpaper_mgr.sync_for_color_scheme(scheme)

        return ColorSchemeApplyResult(
            color_scheme=scheme,
            scheme_write=wr,
            wallpaper_synced=synced,
            warnings=warnings,
        )
