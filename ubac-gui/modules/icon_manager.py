"""Ubac Icon Pack Manager: manages Ubac's Dark and Light icon packs exclusively
(`Ubac-Icons-Dark` and `Ubac-Icons-Light`, backed by `Ubac-Icons-Base`)."""

from __future__ import annotations

import configparser
from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import uuid

from errors import InvalidIconThemeError
from modules.backup import BackupManager, RestorePoint
from prefs import get_xdg_data_home, resolve_assets_root
from system.gsettings_ctl import SCHEMA_INTERFACE, GSettingsController, WriteResult

PREVIEW_ICON_NAMES: tuple[str, ...] = (
    "folder",
    "user-home",
    "application-x-executable",
    "preferences-system",
)

UBAC_ICON_PACKS: tuple[str, ...] = ("Ubac-Icons-Dark", "Ubac-Icons-Light")


@dataclass
class IconThemeInfo:
    folder_name: str
    internal_name: str  # Authoritative [Icon Theme] Name from index.theme
    comment: str
    source_path: Path
    scope: str  # "bundled" | "user" | "system"
    inherits: list[str] = field(default_factory=list)


@dataclass
class IconApplyResult:
    internal_name: str
    installed_path: Path
    icon_write: WriteResult
    restore_point: RestorePoint | None
    warnings: list[str] = field(default_factory=list)


def _has_places_or_apps_dir(folder: Path, declared_dirs: str = "") -> bool:
    """Verify at least one `places/` or `apps/` directory exists inside the icon theme in O(1) time."""
    if declared_dirs:
        for entry in declared_dirs.split(","):
            clean = entry.strip().strip("/")
            if not clean:
                continue
            parts = clean.split("/")
            if ("places" in parts or "apps" in parts) and (folder / clean).is_dir():
                return True

    for rel in (
        "places",
        "apps",
        "places/scalable",
        "apps/scalable",
        "scalable/places",
        "scalable/apps",
        "places/24",
        "apps/22",
        "48x48/places",
        "48x48/apps",
    ):
        if (folder / rel).is_dir():
            return True
    return False


class IconManager:
    """Manages Ubac's Dark & Light icon packs, validation, previews, and rollback."""

    def __init__(
        self,
        gsettings_ctl: GSettingsController,
        backup_mgr: BackupManager,
    ) -> None:
        self._gs = gsettings_ctl
        self._backup = backup_mgr

    @property
    def user_icons_dir(self) -> Path:
        return get_xdg_data_home() / "icons"

    @staticmethod
    def validate_icon_theme_dir(
        folder: Path,
        scope: str = "user",
        allow_hidden: bool = False,
    ) -> IconThemeInfo:
        """Validate `index.theme` and presence of `places/` or `apps/` directories."""
        if not folder.exists() or not folder.is_dir():
            raise InvalidIconThemeError(str(folder), "Selected path is not an existing directory.")

        index_file = folder / "index.theme"
        if not index_file.is_file():
            raise InvalidIconThemeError(str(folder), "Missing required 'index.theme' file.")

        parser = configparser.RawConfigParser(interpolation=None, strict=False)
        try:
            parser.read(index_file, encoding="utf-8")
        except (configparser.Error, OSError) as exc:
            raise InvalidIconThemeError(str(folder), f"Could not parse 'index.theme': {exc}") from exc

        if not parser.has_section("Icon Theme"):
            raise InvalidIconThemeError(str(folder), "'index.theme' lacks an '[Icon Theme]' section.")

        internal_name = parser.get("Icon Theme", "Name", fallback="").strip()
        if not internal_name:
            raise InvalidIconThemeError(str(folder), "'index.theme' is missing a non-empty 'Name=' key.")

        hidden = parser.get("Icon Theme", "Hidden", fallback="false").strip().lower() == "true"
        if hidden and not allow_hidden:
            raise InvalidIconThemeError(str(folder), "Theme declares Hidden=true in index.theme.")

        declared_dirs = parser.get("Icon Theme", "Directories", fallback="")
        if not _has_places_or_apps_dir(folder, declared_dirs):
            raise InvalidIconThemeError(
                str(folder),
                "Folder must contain at least one 'places/' or 'apps/' icon directory.",
            )

        comment = parser.get("Icon Theme", "Comment", fallback="").strip()
        inherits_raw = parser.get("Icon Theme", "Inherits", fallback="")
        inherits = [part.strip() for part in inherits_raw.split(",") if part.strip()]

        return IconThemeInfo(
            folder_name=folder.name,
            internal_name=internal_name,
            comment=comment,
            source_path=folder,
            scope=scope,
            inherits=inherits,
        )

    def list_ubac_icon_packs(self) -> list[IconThemeInfo]:
        """Return strictly the Ubac Icon Packs (Dark and Light Mode)."""
        packs: list[IconThemeInfo] = []
        bundled_root = resolve_assets_root() / "icons"

        for pack_name in UBAC_ICON_PACKS:
            user_dir = self.user_icons_dir / pack_name
            bundled_dir = bundled_root / pack_name
            if user_dir.is_dir():
                try:
                    packs.append(self.validate_icon_theme_dir(user_dir, scope="user"))
                    continue
                except InvalidIconThemeError:
                    pass
            if bundled_dir.is_dir():
                try:
                    packs.append(self.validate_icon_theme_dir(bundled_dir, scope="bundled"))
                except InvalidIconThemeError:
                    continue
        return packs

    def list_icon_themes(self) -> list[IconThemeInfo]:
        """Return Ubac icon packs (alias preserved for wizard/tests compatibility)."""
        return self.list_ubac_icon_packs()

    def import_icon_theme_folder(self, source_folder: Path) -> IconThemeInfo:
        """Validate a folder and install it under ~/.local/share/icons/<Name>."""
        info = self.validate_icon_theme_dir(source_folder, scope="user", allow_hidden=False)
        safe_dir_name = info.internal_name.replace("/", "-").replace("..", "").strip()
        if not safe_dir_name:
            raise InvalidIconThemeError(str(source_folder), "Resolved icon theme Name is unsafe.")

        self.user_icons_dir.mkdir(parents=True, exist_ok=True)
        dest = self.user_icons_dir / safe_dir_name
        if source_folder.resolve() != dest.resolve():
            staging = self.user_icons_dir / f".staging-{safe_dir_name}-{uuid.uuid4().hex[:6]}"
            shutil.copytree(source_folder, staging, symlinks=True)
            if dest.exists():
                if dest.is_symlink() or dest.is_file():
                    dest.unlink()
                else:
                    shutil.rmtree(dest)
            os.replace(staging, dest)

        return self.validate_icon_theme_dir(dest, scope="user", allow_hidden=False)

    def _copy_bundled_pack_if_needed(self, pack_name: str) -> Path | None:
        bundled_src = resolve_assets_root() / "icons" / pack_name
        user_dest = self.user_icons_dir / pack_name
        if not bundled_src.is_dir():
            return user_dest if user_dest.is_dir() else None
        if not user_dest.is_dir():
            self.user_icons_dir.mkdir(parents=True, exist_ok=True)
            staging = self.user_icons_dir / f".staging-{pack_name}-{uuid.uuid4().hex[:6]}"
            if staging.exists() or staging.is_symlink():
                staging.unlink()
            try:
                staging.symlink_to(bundled_src)
            except OSError:
                shutil.copytree(bundled_src, staging, symlinks=True)
            if user_dest.exists() or user_dest.is_symlink():
                if user_dest.is_symlink() or user_dest.is_file():
                    user_dest.unlink()
                else:
                    shutil.rmtree(user_dest)
            os.replace(staging, user_dest)
        return user_dest

    def _ensure_installed_for_gtk_lookup(self, info: IconThemeInfo) -> Path:
        """Install Ubac icon pack and all inherited Ubac sub-packs (Dark/Base) into ~/.local/share/icons."""
        safe_name = info.internal_name.replace("/", "-").strip()
        # Ensure Ubac-Icons-Base (and Ubac-Icons-Dark when Light inherits from Dark) are installed
        for dep in ("Ubac-Icons-Base", *info.inherits):
            if dep.startswith("Ubac-Icons-"):
                self._copy_bundled_pack_if_needed(dep)

        if info.scope == "bundled":
            installed = self._copy_bundled_pack_if_needed(info.folder_name)
            if installed is not None:
                return installed

        user_dest = self.user_icons_dir / safe_name
        if info.folder_name != safe_name and not user_dest.exists():
            self.user_icons_dir.mkdir(parents=True, exist_ok=True)
            try:
                user_dest.symlink_to(info.source_path)
            except OSError:
                pass
            return user_dest
        return info.source_path

    def apply_icon_theme(
        self,
        theme_or_name: IconThemeInfo | str,
        create_snapshot: bool = True,
        strict: bool = False,
    ) -> IconApplyResult:
        """Create an icon-scoped restore point and set `icon-theme` to `index.theme` Name."""
        if isinstance(theme_or_name, IconThemeInfo):
            info = theme_or_name
        else:
            matches = [
                t
                for t in self.list_ubac_icon_packs()
                if t.internal_name == theme_or_name or t.folder_name == theme_or_name
            ]
            if not matches:
                raise InvalidIconThemeError(
                    str(theme_or_name), f"Ubac icon pack '{theme_or_name}' was not found."
                )
            info = matches[0]

        safe_name = info.internal_name.replace("/", "-").strip()
        target_dir = self.user_icons_dir / safe_name
        target_dirs = [("icons", info.internal_name, target_dir)]

        def _op(rp: RestorePoint | None) -> IconApplyResult:
            installed_path = self._ensure_installed_for_gtk_lookup(info)
            wr = self._gs.set_string(
                SCHEMA_INTERFACE,
                "icon-theme",
                info.internal_name,
                strict=strict,
            )
            warnings = [wr.warning] if not wr.matched and wr.warning else []
            return IconApplyResult(
                internal_name=info.internal_name,
                installed_path=installed_path,
                icon_write=wr,
                restore_point=rp,
                warnings=warnings,
            )

        if create_snapshot:
            _rp, res = self._backup.run_transaction(
                trigger="icon",
                description=f"Apply Ubac icon pack '{info.internal_name}'",
                operation=_op,
                target_directories=target_dirs,
                record_user_icon_backup=True,
                always_create_point=True,
            )
            return res
        return _op(None)

    def has_previous_icon_restore_point(self) -> bool:
        return self._backup.get_previous_icon_restore_point() is not None

    def restore_previous_icons(self, keys_only: bool = False) -> RestorePoint | None:
        rp = self._backup.get_previous_icon_restore_point()
        if rp is None:
            return None
        return self._backup.restore(rp.id, keys_only=keys_only)

    @staticmethod
    def resolve_preview_icons(info: IconThemeInfo) -> dict[str, Path | None]:
        """Locate the 4 preview icon files inside an icon pack (searching Ubac-Icons-Dark/Base too)."""
        results: dict[str, Path | None] = {icon_name: None for icon_name in PREVIEW_ICON_NAMES}
        search_roots = [info.source_path]
        bundled_icons = resolve_assets_root() / "icons"
        for dep in ("Ubac-Icons-Dark", "Ubac-Icons-Base"):
            dep_dir = info.source_path.parent / dep
            if dep_dir.is_dir() and dep_dir not in search_roots:
                search_roots.append(dep_dir)
            b_dep = bundled_icons / dep
            if b_dep.is_dir() and b_dep not in search_roots:
                search_roots.append(b_dep)

        candidate_subdirs = (
            "places/scalable",
            "apps/scalable",
            "mimes/scalable",
            "preferences/32",
            "scalable/places",
            "scalable/apps",
            "places/24",
            "apps/22",
            "mimes/22",
            "places/48",
            "apps/48",
        )
        for icon_name in PREVIEW_ICON_NAMES:
            for root in search_roots:
                for sub in candidate_subdirs:
                    sdir = root / sub
                    if not sdir.is_dir():
                        continue
                    for ext in (".svg", ".png"):
                        cand = sdir / f"{icon_name}{ext}"
                        if cand.is_file():
                            results[icon_name] = cand
                            break
                    if results[icon_name] is not None:
                        break
                if results[icon_name] is not None:
                    break
        return results
