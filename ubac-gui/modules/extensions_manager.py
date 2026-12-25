"""Ubac Extensions Manager: manages ONLY the GNOME Shell extensions required by Ubac
and exposes each extension's authentic, runtime-discovered GSettings schema controls."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

from modules.backup import BackupManager, RestorePoint  # noqa: E402
from prefs import asset_path, get_xdg_config_home, get_xdg_data_home  # noqa: E402
from system.dbus_theme import GnomeShellDBusClient  # noqa: E402
from system.gsettings_ctl import SCHEMA_SHELL, GSettingsController, WriteResult  # noqa: E402


@dataclass(frozen=True)
class UbacExtensionSpec:
    uuid: str
    display_name: str
    role: str
    schema_candidates: tuple[str, ...]


UBAC_REQUIRED_EXTENSIONS: tuple[UbacExtensionSpec, ...] = (
    UbacExtensionSpec(
        uuid="macos-control-center@keyunge.dev",
        display_name="macOS Control Center",
        role="Liquid Glass Control Center, Notification Center, and compact top bar.",
        schema_candidates=(
            "org.gnome.shell.extensions.macos-control-center",
            "org.gnome.shell.extensions.macos-control-center.glass",
        ),
    ),
    UbacExtensionSpec(
        uuid="dock@niro.local",
        display_name="Niro Dock",
        role="Floating macOS dock with magnification, genie minimize, and Stacks.",
        schema_candidates=("org.gnome.shell.extensions.dock",),
    ),
    UbacExtensionSpec(
        uuid="kiwi@kemma",
        display_name="Kiwi (is not Apple)",
        role="Window title in top bar, notification tweaks, and macOS polish.",
        schema_candidates=("org.gnome.shell.extensions.kiwi",),
    ),
    UbacExtensionSpec(
        uuid="clipboard-indicator@tudmotu.com",
        display_name="Clipboard Indicator",
        role="Menu bar clipboard history with pinning and sensitive app exclusion.",
        schema_candidates=("org.gnome.shell.extensions.clipboard-indicator",),
    ),
    UbacExtensionSpec(
        uuid="system-monitor@gnome-shell-extensions.gcampax.github.com",
        display_name="System Monitor",
        role="Official GNOME CPU, memory, swap, and network usage in the top bar.",
        schema_candidates=("org.gnome.shell.extensions.system-monitor",),
    ),
    UbacExtensionSpec(
        uuid="snaptile@muse83",
        display_name="SnapTile",
        role="Rectangle-style edge snapping and remembered window positions.",
        schema_candidates=("org.gnome.shell.extensions.snaptile",),
    ),
    UbacExtensionSpec(
        uuid="user-theme@gnome-shell-extensions.gcampax.github.com",
        display_name="User Themes",
        role="Loads the Ubac shell theme for the top bar and system menus.",
        schema_candidates=("org.gnome.shell.extensions.user-theme",),
    ),
    UbacExtensionSpec(
        uuid="blur-my-shell@aunetx",
        display_name="Blur my Shell",
        role="Frosted Liquid Glass blur behind panel, Control Center, folders, and Dock.",
        schema_candidates=("org.gnome.shell.extensions.blur-my-shell",),
    ),
    UbacExtensionSpec(
        uuid="ubuntu-appindicators@ubuntu.com",
        display_name="AppIndicators",
        role="Menu bar status and tray icons.",
        schema_candidates=("org.gnome.shell.extensions.appindicator",),
    ),
    UbacExtensionSpec(
        uuid="emoji-copy@felipeftn",
        display_name="Emoji Copy",
        role="Menu bar and shortcut emoji selector.",
        schema_candidates=("org.gnome.shell.extensions.emoji-copy",),
    ),
)

UBAC_OBSOLETE_EXTENSIONS: tuple[str, ...] = (
    "ubuntu-dock@ubuntu.com",
    "gnome-clipboard@b00f.github.io",
    "notification-banner-re-reloaded@chrhuang",
    "grid-desktop@pelach.github.com",
    "just-perfection-desktop@just-perfection",
    "global-menu@unmade.space",
    "ripple@nick-redwill",
    "kiwimenu@kemma",
    "tiling-assistant@ubuntu.com",
)

UBAC_EXTENSION_BY_UUID: dict[str, UbacExtensionSpec] = {
    spec.uuid: spec for spec in UBAC_REQUIRED_EXTENSIONS
}


@dataclass(frozen=True)
class ExtensionSchemaKey:
    schema_id: str
    name: str
    value_type: str  # "b" | "i" | "d" | "s" | "as"
    summary: str
    description: str
    current_value: Any
    range_kind: str = ""
    range_values: Any = None


@dataclass
class UbacExtensionState:
    spec: UbacExtensionSpec
    installed: bool
    enabled: bool
    has_prefs: bool
    install_dir: Path | None
    schema_id: str
    keys: list[ExtensionSchemaKey] = field(default_factory=list)
    available_ripple_effects: list[str] = field(default_factory=list)


@dataclass
class ExtensionMutationResult:
    uuid: str
    schema_id: str
    key: str
    write_result: WriteResult
    reloaded: bool
    restore_point: RestorePoint | None


class ExtensionsManager:
    """Manages strictly Ubac's required extensions and their real GSettings schemas."""

    def __init__(
        self,
        gsettings_ctl: GSettingsController,
        dbus_client: GnomeShellDBusClient,
        backup_mgr: BackupManager,
    ) -> None:
        self._gs = gsettings_ctl
        self._dbus = dbus_client
        self._backup = backup_mgr

    @property
    def user_extensions_dir(self) -> Path:
        return get_xdg_data_home() / "gnome-shell" / "extensions"

    def _find_extension_dir(self, uuid: str) -> Path | None:
        for root in (
            self.user_extensions_dir,
            Path("/usr/share/gnome-shell/extensions"),
        ):
            cand = root / uuid
            if cand.is_dir():
                return cand
        return None

    def _resolve_schema_id(self, spec: UbacExtensionSpec, ext_dir: Path | None) -> str:
        # 1. Read metadata.json settings-schema if installed
        if ext_dir is not None:
            meta_file = ext_dir / "metadata.json"
            if meta_file.is_file():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    declared = str(meta.get("settings-schema", "")).strip()
                    if declared and self._gs.has_schema(declared):
                        return declared
                except (OSError, json.JSONDecodeError):
                    pass

        for sid in spec.schema_candidates:
            if self._gs.has_schema(sid):
                return sid
        return ""

    def _read_schema_keys(self, schema_id: str) -> list[ExtensionSchemaKey]:
        if not schema_id:
            return []
        found = self._gs.find_schema(schema_id)
        if found is None:
            return []
        schema, _src = found
        settings = Gio.Settings.new_full(schema, None, None)

        keys: list[ExtensionSchemaKey] = []
        for key_name in sorted(schema.list_keys()):
            # Skip internal scratch keys or multi-KB JSON widget blobs not meant for direct row edit
            if key_name in ("preview-name", "widgets", "settings-version", "grid-migrated-v2"):
                continue
            skey = schema.get_key(key_name)
            vtype = skey.get_value_type().dup_string()
            if vtype not in ("b", "i", "d", "s", "as"):
                continue

            rng_kind, rng_vals = skey.get_range().unpack()
            summary = (skey.get_summary() or key_name.replace("-", " ").title()).strip()
            desc = (skey.get_description() or "").strip()

            if vtype == "b":
                cur: Any = settings.get_boolean(key_name)
            elif vtype == "i":
                cur = settings.get_int(key_name)
            elif vtype == "d":
                cur = settings.get_double(key_name)
            elif vtype == "s":
                cur = settings.get_string(key_name)
            else:
                cur = list(settings.get_strv(key_name))

            keys.append(
                ExtensionSchemaKey(
                    schema_id=schema_id,
                    name=key_name,
                    value_type=vtype,
                    summary=summary,
                    description=desc,
                    current_value=cur,
                    range_kind=str(rng_kind),
                    range_values=rng_vals,
                )
            )
        return keys

    @staticmethod
    def _discover_ripple_effects(ext_dir: Path | None) -> list[str]:
        names: set[str] = set()
        dirs: list[Path] = []
        if ext_dir is not None:
            dirs.append(ext_dir / "assets" / "defaults")
        dirs.append(get_xdg_config_home() / "ripple_effects")
        for d in dirs:
            if not d.is_dir():
                continue
            for f in d.iterdir():
                if f.is_file() and f.suffix == ".ripple":
                    names.add(f.stem)
        return sorted(names, key=str.lower)

    def list_ubac_extensions(self, include_schema_keys: bool = True) -> list[UbacExtensionState]:
        """List ONLY the extensions required by Ubac with live state and authentic schema keys."""
        dbus_exts = self._dbus.list_extensions()
        enabled_strv = (
            set(self._gs.get_strv(SCHEMA_SHELL, "enabled-extensions"))
            if self._gs.has_schema(SCHEMA_SHELL, "enabled-extensions")
            else set()
        )

        states: list[UbacExtensionState] = []
        for spec in UBAC_REQUIRED_EXTENSIONS:
            ext_dir = self._find_extension_dir(spec.uuid)
            d_info = dbus_exts.get(spec.uuid, {})
            installed = bool(ext_dir is not None or d_info)
            if d_info:
                enabled = d_info.get("state") == 1
                has_prefs = bool(d_info.get("hasPrefs", False))
            else:
                enabled = spec.uuid in enabled_strv
                has_prefs = bool(ext_dir is not None and (ext_dir / "prefs.js").is_file())

            schema_id = self._resolve_schema_id(spec, ext_dir)
            keys = self._read_schema_keys(schema_id) if (include_schema_keys and schema_id) else []
            states.append(
                UbacExtensionState(
                    spec=spec,
                    installed=installed,
                    enabled=enabled,
                    has_prefs=has_prefs,
                    install_dir=ext_dir,
                    schema_id=schema_id,
                    keys=keys,
                    available_ripple_effects=[],
                )
            )
        return states

    def get_extension_state(self, uuid: str) -> UbacExtensionState | None:
        for st in self.list_ubac_extensions(include_schema_keys=True):
            if st.spec.uuid == uuid:
                return st
        return None

    # ------------------------------------------------------------------
    # Install / Enable / Disable / Open Native Prefs / Modify Real Keys
    # ------------------------------------------------------------------
    def _find_bundled_extension_source(self, uuid: str) -> Path | None:
        candidates = [
            asset_path(f"extensions/{uuid}"),
            Path(__file__).resolve().parent.parent.parent / "Ubac-backup" / "extensions" / uuid,
        ]
        for c in candidates:
            if c.is_dir():
                return c
        return None

    def install_extension(self, uuid: str, enable_after: bool = True) -> tuple[bool, str]:
        if uuid not in UBAC_EXTENSION_BY_UUID:
            return False, f"'{uuid}' is not a Ubac-managed extension."

        src = self._find_bundled_extension_source(uuid)
        if src is not None:
            self.user_extensions_dir.mkdir(parents=True, exist_ok=True)
            dest = self.user_extensions_dir / uuid
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(src, dest, symlinks=True)

            # Compile extension schemas locally if XML exists
            sdir = dest / "schemas"
            if sdir.is_dir() and any(sdir.glob("*.gschema.xml")):
                glib_compile = shutil.which("glib-compile-schemas")
                if glib_compile:
                    subprocess.run([glib_compile, str(sdir)], check=False, capture_output=True, timeout=10)

            if enable_after:
                self._dbus.enable_extension(uuid, self._gs)
            return True, f"Installed '{UBAC_EXTENSION_BY_UUID[uuid].display_name}' from Ubac bundle."

        ok, msg = self._dbus.install_remote_extension(uuid)
        if ok and enable_after:
            self._dbus.enable_extension(uuid, self._gs)
            return True, f"Installed '{UBAC_EXTENSION_BY_UUID[uuid].display_name}'."
        return False, f"Extension '{uuid}' is not bundled and remote install failed ({msg})."

    def cleanup_replaced_extensions(self) -> int:
        """Disable and remove superseded extensions so recommended picks never conflict."""
        cleaned = 0
        for old_uuid in UBAC_OBSOLETE_EXTENSIONS:
            self._dbus.disable_extension(old_uuid, self._gs)
            user_old = self.user_extensions_dir / old_uuid
            if user_old.exists():
                shutil.rmtree(user_old, ignore_errors=True)
                cleaned += 1
        return cleaned

    def install_missing_ubac_extensions(self) -> tuple[int, list[str]]:
        installed_count = 0
        messages: list[str] = []
        self.cleanup_replaced_extensions()
        for st in self.list_ubac_extensions(include_schema_keys=False):
            if not st.installed:
                ok, msg = self.install_extension(st.spec.uuid, enable_after=True)
                if ok:
                    installed_count += 1
                messages.append(msg)
            elif not st.enabled:
                self._dbus.enable_extension(st.spec.uuid, self._gs)
        return installed_count, messages

    def set_extension_enabled(self, uuid: str, enabled: bool) -> bool:
        if uuid not in UBAC_EXTENSION_BY_UUID:
            return False
        if enabled:
            return self._dbus.enable_extension(uuid, self._gs)
        return self._dbus.disable_extension(uuid, self._gs)

    def open_extension_prefs(self, uuid: str) -> tuple[bool, str]:
        return self._dbus.launch_extension_prefs(uuid)

    def set_extension_key(
        self,
        uuid: str,
        schema_id: str,
        key_name: str,
        new_value: Any,
    ) -> ExtensionMutationResult:
        """Write an authentic extension GSettings key inside a restore-point transaction."""
        found = self._gs.find_schema(schema_id)
        if found is None or not found[0].has_key(key_name):
            raise KeyError(f"Key '{schema_id}:{key_name}' is unavailable.")

        vtype = found[0].get_key(key_name).get_value_type().dup_string()

        def _op(rp: RestorePoint) -> ExtensionMutationResult:
            if vtype == "b":
                wr = self._gs.set_boolean(schema_id, key_name, bool(new_value))
            elif vtype == "i":
                wr = self._gs.set_int(schema_id, key_name, int(new_value))
            elif vtype == "d":
                wr = self._gs.set_double(schema_id, key_name, float(new_value))
            elif vtype == "s":
                wr = self._gs.set_string(schema_id, key_name, str(new_value))
            elif vtype == "as":
                vals = [str(v) for v in new_value] if isinstance(new_value, (list, tuple)) else [str(new_value)]
                wr = self._gs.set_strv(schema_id, key_name, vals)
            else:
                raise ValueError(f"Unsupported GSettings type {vtype!r}")

            reloaded, _msg = self._dbus.reload_extension(uuid)
            return ExtensionMutationResult(
                uuid=uuid,
                schema_id=schema_id,
                key=key_name,
                write_result=wr,
                reloaded=reloaded,
                restore_point=rp,
            )

        _rp, res = self._backup.run_transaction(
            trigger="extension",
            description=f"{UBAC_EXTENSION_BY_UUID.get(uuid, UbacExtensionSpec(uuid, uuid, '', ())).display_name}: {key_name} = {new_value!r}",
            operation=_op,
            always_create_point=True,
        )
        return res
