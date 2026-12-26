"""Ubac Icon Pack Manager: manages Ubac's Dark and Light icon packs exclusively
(`Ubac-Icons-Dark` and `Ubac-Icons-Light`, backed by `Ubac-Icons-Base`)."""

from __future__ import annotations

import configparser
from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import threading
from typing import Callable
import uuid

from errors import InvalidIconThemeError
from modules.backup import BackupManager, RestorePoint
from modules.macos_icon_matcher import (
    IconSyncReport,
    ensure_pack_directories_indexed,
    refresh_gtk_icon_cache,
    sync_missing_icons_for_pack,
    validate_icon_api_credentials,
)
from prefs import PreferencesStore, get_xdg_data_home, resolve_assets_root
from system.gsettings_ctl import SCHEMA_INTERFACE, GSettingsController, WriteResult

PREVIEW_ICON_NAMES: tuple[str, ...] = (
    "folder",
    "user-home",
    "application-x-executable",
    "preferences-system",
)

UBAC_ICON_PACKS: tuple[str, ...] = (
    "Ubac-Icons-Dark",
    "Ubac-Icons-Light",
)

_UBAC_DESKTOP_OVERRIDE_MARKER = "# UBAC-MANAGED-ICON-OVERRIDE"
_SNAP_ICON_STEM_MAP: dict[str, str] = {
    "telegram-desktop_telegram-desktop.desktop": "telegram",
    "discord_discord.desktop": "discord",
    "brave_brave.desktop": "brave-browser",
    "brave-music_brave-music.desktop": "brave-music",
    "snap-store_snap-store.desktop": "apple-app-store",
    "spotify_spotify.desktop": "spotify",
    "obsidian_obsidian.desktop": "obsidian",
    "slack_slack.desktop": "slack",
    "vlc_vlc.desktop": "vlc",
}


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
        prefs_store: PreferencesStore | None = None,
    ) -> None:
        self._gs = gsettings_ctl
        self._backup = backup_mgr
        self._prefs = prefs_store or getattr(backup_mgr, "_prefs", None) or PreferencesStore()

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
        """Return strictly the two Ubac Icon Packs (Dark and Light)."""
        packs: list[IconThemeInfo] = []
        bundled_root = resolve_assets_root() / "icons"

        for deprecated in ("Ubac-Icons-Clear", "Ubac-Icons-Tinted"):
            stale_dir = self.user_icons_dir / deprecated
            if stale_dir.is_symlink() or stale_dir.is_file():
                stale_dir.unlink(missing_ok=True)
            elif stale_dir.is_dir():
                shutil.rmtree(stale_dir, ignore_errors=True)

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

    def apply_icon_style(
        self,
        style_slug: str,
        accent_hex: str = "#007aff",
        create_snapshot: bool = True,
    ) -> IconApplyResult:
        """Apply Light or Dark Ubac icon pack and synchronize dock icon style."""
        slug = style_slug.strip().lower()
        pack_name = "Ubac-Icons-Light" if slug in ("light", "default") else "Ubac-Icons-Dark"
        res = self.apply_icon_theme(pack_name, create_snapshot=create_snapshot)
        if self._gs.has_schema("org.gnome.shell.extensions.dock", "icon-style"):
            dock_style = "default" if pack_name == "Ubac-Icons-Light" else "dark"
            self._gs.set_string("org.gnome.shell.extensions.dock", "icon-style", dock_style, strict=False)
            self._gs.set_string("org.gnome.shell.extensions.dock", "icon-color", accent_hex, strict=False)
        return res

    def normalize_desktop_icon_overrides(self, clean_only: bool = False) -> list[str]:
        """Repair stale hardcoded absolute Icon= paths and ensure Snap apps follow active icon-theme."""
        actions: list[str] = []
        apps_dir = get_xdg_data_home() / "applications"
        if not apps_dir.exists() and clean_only:
            return actions

        if apps_dir.is_dir():
            for df in list(apps_dir.glob("*.desktop")):
                try:
                    txt = df.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                if _UBAC_DESKTOP_OVERRIDE_MARKER in txt:
                    if clean_only:
                        df.unlink(missing_ok=True)
                        actions.append(f"removed {df}")
                    continue
                if clean_only:
                    continue
                # Repair third-party broken overrides pointing into MacOS-26-Glass-Clear or MacOS-Like-Dark
                if "/icons/MacOS-" in txt or "Icon=firefox-dev" in txt:
                    cp = configparser.RawConfigParser(interpolation=None, strict=False)
                    cp.optionxform = str  # type: ignore[assignment]
                    try:
                        cp.read_string(txt)
                    except configparser.Error:
                        continue
                    cur_icon = cp.get("Desktop Entry", "Icon", fallback="").strip()
                    replacement = ""
                    if df.name == "firefox_firefox.desktop" or cur_icon == "firefox-dev":
                        replacement = "firefox"
                    elif df.name in _SNAP_ICON_STEM_MAP:
                        replacement = _SNAP_ICON_STEM_MAP[df.name]
                    elif "/icons/MacOS-" in cur_icon:
                        sys_match = next(
                            (
                                cand
                                for cand in (
                                    Path("/usr/share/applications") / df.name,
                                    Path("/var/lib/snapd/desktop/applications") / df.name,
                                )
                                if cand.is_file()
                            ),
                            None,
                        )
                        if sys_match is not None:
                            scp = configparser.RawConfigParser(interpolation=None, strict=False)
                            try:
                                scp.read(sys_match, encoding="utf-8")
                                replacement = scp.get("Desktop Entry", "Icon", fallback="").strip()
                            except Exception:
                                pass
                        if not replacement or replacement.startswith("/"):
                            replacement = Path(cur_icon).stem if cur_icon else df.stem
                    if replacement and replacement != cur_icon:
                        new_lines: list[str] = []
                        for ln in txt.splitlines():
                            if ln.startswith("Icon=") and ("/icons/MacOS-" in ln or ln == "Icon=firefox-dev"):
                                new_lines.append(f"Icon={replacement}")
                            else:
                                new_lines.append(ln)
                        df.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
                        actions.append(f"repaired Icon={replacement} in {df.name}")

        if clean_only or os.environ.get("UBAC_TEST_ISOLATED") == "1":
            return actions

        snap_apps = Path("/var/lib/snapd/desktop/applications")
        if snap_apps.is_dir():
            apps_dir.mkdir(parents=True, exist_ok=True)
            for df_name, theme_icon in _SNAP_ICON_STEM_MAP.items():
                user_df = apps_dir / df_name
                src_df = snap_apps / df_name
                if not src_df.is_file():
                    continue
                if user_df.is_file():
                    existing_txt = user_df.read_text(encoding="utf-8", errors="ignore")
                    if _UBAC_DESKTOP_OVERRIDE_MARKER not in existing_txt:
                        continue
                src_txt = src_df.read_text(encoding="utf-8", errors="ignore")
                out_lines = [_UBAC_DESKTOP_OVERRIDE_MARKER]
                replaced_icon = False
                for ln in src_txt.splitlines():
                    if ln.startswith("Icon="):
                        out_lines.append(f"Icon={theme_icon}")
                        replaced_icon = True
                    else:
                        out_lines.append(ln)
                if replaced_icon:
                    content = "\n".join(out_lines) + "\n"
                    if not user_df.is_file() or user_df.read_text(encoding="utf-8", errors="ignore") != content:
                        user_df.write_text(content, encoding="utf-8")
                        actions.append(f"synced dynamic icon {theme_icon} for {df_name}")
        return actions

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
        elif not user_dest.is_symlink():
            # Refresh symbolic overrides, index.theme, and apps/256 when bundled pack changes
            probe_srcs = [
                bundled_src / "index.theme",
                bundled_src / "apps" / "symbolic" / "org.gnome.Settings-symbolic.svg",
                bundled_src / "tahoe_icons_manifest.json",
            ]
            need_sync = False
            try:
                for src_probe in probe_srcs:
                    if not src_probe.is_file():
                        continue
                    dst_probe = user_dest / src_probe.relative_to(bundled_src)
                    if not dst_probe.is_file():
                        need_sync = True
                        break
                    sst, dst_s = src_probe.stat(), dst_probe.stat()
                    if (sst.st_size != dst_s.st_size) or (sst.st_mtime_ns > dst_s.st_mtime_ns):
                        need_sync = True
                        break
            except OSError:
                need_sync = True
            if need_sync:
                idx_src = bundled_src / "index.theme"
                if idx_src.is_file():
                    shutil.copy2(idx_src, user_dest / "index.theme")
                for sub_glob in (
                    "places/**/start-here*.svg",
                    "status/**/start-here*.svg",
                    "status/symbolic/*.svg",
                    "apps/symbolic/*.svg",
                    "categories/symbolic/*.svg",
                    "apps/256/*.png",
                    "tahoe_icons_manifest.json",
                ):
                    for sfile in bundled_src.glob(sub_glob):
                        if sfile.is_file():
                            dfile = user_dest / sfile.relative_to(bundled_src)
                            if dfile.exists():
                                try:
                                    if os.path.samefile(sfile, dfile):
                                        continue
                                except OSError:
                                    pass
                            dfile.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(sfile, dfile)
                # Ensure Light scalable duplicates do not shadow updated Light 256 PNGs
                if pack_name == "Ubac-Icons-Light" and (user_dest / "apps" / "scalable").is_dir() and not (user_dest / "apps" / "scalable").is_symlink():
                    for png_f in (user_dest / "apps" / "256").glob("*.png"):
                        shadow = user_dest / "apps" / "scalable" / f"{png_f.stem}.svg"
                        shadow.unlink(missing_ok=True)
                refresh_gtk_icon_cache(user_dest)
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
            self.normalize_desktop_icon_overrides()
            installed_path = self._ensure_installed_for_gtk_lookup(info)
            if installed_path.is_dir():
                refresh_gtk_icon_cache(installed_path)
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

    def _ensure_writable_user_pack(self, pack_name: str) -> Path:
        """Ensure `~/.local/share/icons/<pack_name>` is user-writable (converting read-only symlinks cleanly)."""
        user_dest = self.user_icons_dir / pack_name
        bundled_src = resolve_assets_root() / "icons" / pack_name
        self.user_icons_dir.mkdir(parents=True, exist_ok=True)

        if user_dest.is_symlink():
            target = Path(os.path.realpath(user_dest))
            user_dest.unlink()
            user_dest.mkdir(parents=True, exist_ok=True)
            if target.is_dir():
                for child in target.iterdir():
                    dst_child = user_dest / child.name
                    if child.name in ("index.theme",):
                        shutil.copy2(child, dst_child)
                    elif child.name == "apps" and child.is_dir():
                        dst_child.mkdir(parents=True, exist_ok=True)
                        for sub in child.iterdir():
                            dsub = dst_child / sub.name
                            if sub.name == "256" and sub.is_dir():
                                shutil.copytree(sub, dsub, symlinks=True)
                            else:
                                dsub.symlink_to(sub)
                    else:
                        dst_child.symlink_to(child)
        elif not user_dest.exists() and bundled_src.is_dir():
            user_dest.mkdir(parents=True, exist_ok=True)
            for child in bundled_src.iterdir():
                dst_child = user_dest / child.name
                if child.name == "index.theme":
                    shutil.copy2(child, dst_child)
                elif child.name == "apps" and child.is_dir():
                    dst_child.mkdir(parents=True, exist_ok=True)
                    for sub in child.iterdir():
                        dsub = dst_child / sub.name
                        if sub.name == "256" and sub.is_dir():
                            shutil.copytree(sub, dsub, symlinks=True)
                        else:
                            dsub.symlink_to(sub)
                else:
                    dst_child.symlink_to(child)

        ensure_pack_directories_indexed(user_dest)
        return user_dest

    def get_icon_api_state(self) -> tuple[bool, str, str]:
        """Return (enabled, mode, api_key) for the live Icon Analyzer."""
        prefs = self._prefs.load()
        mode = "free" if prefs.icon_api_mode == "free" else "custom"
        return bool(prefs.icon_api_enabled), mode, str(prefs.icon_api_key or "")

    def configure_icon_api(
        self,
        mode: str,
        api_key: str = "",
        *,
        verify_remote: bool = True,
    ) -> tuple[bool, str]:
        """Validate Free or Custom macosicons.com API and persist enabled/disabled state."""
        clean_mode = "free" if mode == "free" else "custom"
        clean_key = api_key.strip() if clean_mode == "custom" else ""
        ok, msg = validate_icon_api_credentials(
            clean_mode,
            clean_key,
            verify_remote=verify_remote,
        )
        prefs = self._prefs.load()
        prefs.icon_api_mode = clean_mode
        if clean_mode == "custom":
            prefs.icon_api_key = clean_key
        prefs.icon_api_enabled = bool(ok)
        self._prefs.save(prefs)
        return ok, msg

    def disable_icon_api(self) -> None:
        """Disable live Icon Analyzer API access until re-confirmed."""
        prefs = self._prefs.load()
        prefs.icon_api_enabled = False
        self._prefs.save(prefs)

    def sync_missing_desktop_icons(
        self,
        pack_name: str = "Ubac-Icons-Dark",
        use_api: bool | None = None,
        api_key: str | None = None,
        max_api_queries: int = 20,
        force_rematch: bool = False,
        on_progress: Callable[[str], None] | None = None,
    ) -> IconSyncReport:
        """Match any un-themed installed apps via macosicons API or squircle fallback."""
        if pack_name not in UBAC_ICON_PACKS:
            return IconSyncReport(pack_name=pack_name)
        for dep in ("Ubac-Icons-Base", "Ubac-Icons-Dark"):
            if dep != pack_name:
                self._copy_bundled_pack_if_needed(dep)
        user_dest = self._ensure_writable_user_pack(pack_name)
        dark_mode = not pack_name.endswith("Light")

        prefs = self._prefs.load()
        effective_use_api = prefs.icon_api_enabled if use_api is None else bool(use_api)
        effective_key = api_key
        if effective_key is None and prefs.icon_api_enabled and prefs.icon_api_mode == "custom":
            effective_key = prefs.icon_api_key

        # Evaluate missing icons strictly within the active pack so Light never treats Dark as coverage
        rep = sync_missing_icons_for_pack(
            user_dest,
            dark_mode=dark_mode,
            sibling_dirs=[],
            use_api=effective_use_api,
            api_key=effective_key,
            max_api_queries=max_api_queries,
            force_rematch=force_rematch,
            on_progress=on_progress,
        )
        refresh_gtk_icon_cache(user_dest)
        return rep

    def sync_missing_desktop_icons_async(
        self,
        pack_name: str = "Ubac-Icons-Dark",
        use_api: bool | None = None,
        api_key: str | None = None,
        force_rematch: bool = False,
        on_done: Callable[[IconSyncReport | None], None] | None = None,
    ) -> None:
        """Run missing icon matching in a daemon thread so UI never blocks."""
        def _worker() -> None:
            rep: IconSyncReport | None = None
            try:
                rep = self.sync_missing_desktop_icons(
                    pack_name=pack_name,
                    use_api=use_api,
                    api_key=api_key,
                    max_api_queries=30 if force_rematch else 20,
                    force_rematch=force_rematch,
                )
            except Exception:
                rep = None
            if on_done is not None:
                try:
                    import gi

                    gi.require_version("GLib", "2.0")
                    from gi.repository import GLib

                    GLib.idle_add(lambda r=rep: (on_done(r), False)[1])
                except Exception:
                    on_done(rep)

        threading.Thread(target=_worker, daemon=True).start()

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
            "apps/256",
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
