"""Ubac Extensions Manager: manages ONLY the GNOME Shell extensions required by Ubac
and exposes each extension's authentic, runtime-discovered GSettings schema controls."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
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
        uuid="ubuntu-dock@ubuntu.com",
        display_name="Ubuntu Dock (macOS 26)",
        role="Official Ubuntu Dock customized with macOS 26 floating glass, fullscreen intellihide, and fast motion.",
        schema_candidates=("org.gnome.shell.extensions.dash-to-dock",),
    ),
    UbacExtensionSpec(
        uuid="ubac-control-center@ubac.app",
        display_name="Ubac Control Center",
        role="macOS 26 Liquid Glass Control Center modifying native GNOME Quick Settings with Edit Mode, tile reordering, custom tabs, and Focus sync.",
        schema_candidates=("org.gnome.shell.extensions.ubac-control-center",),
    ),
    UbacExtensionSpec(
        uuid="logomenu@aryan_k",
        display_name="Logo Menu",
        role="macOS-style top-left Ubuntu logo system menu replacing the default Activities button.",
        schema_candidates=("org.gnome.shell.extensions.logo-menu",),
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
        uuid="user-theme@gnome-shell-extensions.gcampax.github.com",
        display_name="User Themes",
        role="Loads the Ubac shell theme for the top bar and system menus.",
        schema_candidates=("org.gnome.shell.extensions.user-theme",),
    ),
    UbacExtensionSpec(
        uuid="blur-my-shell@aunetx",
        display_name="Blur my Shell",
        role="Frosted Liquid Glass blur behind panel, Quick Settings, popups, folders, and Dock.",
        schema_candidates=(
            "org.gnome.shell.extensions.blur-my-shell",
            "org.gnome.shell.extensions.blur-my-shell.panel",
            "org.gnome.shell.extensions.blur-my-shell.dash-to-dock",
            "org.gnome.shell.extensions.blur-my-shell.appfolder",
            "org.gnome.shell.extensions.blur-my-shell.popup",
            "org.gnome.shell.extensions.blur-my-shell.applications",
        ),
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
    "dock@niro.local",
    "macos-control-center@keyunge.dev",
    "snaptile@muse83",
    "ding@rastersoft.com",
    "gnome-clipboard@b00f.github.io",
    "notification-banner-re-reloaded@chrhuang",
    "grid-desktop@pelach.github.com",
    "just-perfection-desktop@just-perfection",
    "global-menu@unmade.space",
    "globalmenu@ShiroOSL.github.io",
    "ripple@nick-redwill",
    "kiwimenu@kemma",
    "liquidglass-widgets@local",
    "spotlight@nin",
    "search-light@icedman.github.com",
    "dash2dock-lite@icedman.github.com",
    "silver-dock@simonlinuxcraft.github.io",
    "rounded-windows@marcosgt.github.io",
    "Rounded_Corners@lennart-k",
    "copyous@boerdereinar.dev",
    "BinaryClock@zdyb.tk",
    "updateindicator@aegirxx.googlemail.com",
    "gnomeglass-lockscreen@gnomeglass",
    "burn-my-windows@schneegans.github.com",
    "compiz-windows-effect@hermes83.github.com",
    "compiz-alike-magic-lamp-effect@hermes83.github.com",
    "disable-unredirect@exeos",
    "appindicatorsupport@rgcjonas.gmail.com",
    "display-color-correct@antoniopicone.it",
    "active-app-indicator@morhenac",
)

# Extensions shipped by Ubuntu packages in /usr/share/gnome-shell/extensions whose
# stale copies in ~/.local/share/gnome-shell/extensions cause runtime version errors.
_SYSTEM_SHADOWED_EXTENSIONS: tuple[str, ...] = (
    "ubuntu-dock@ubuntu.com",
    "ubuntu-appindicators@ubuntu.com",
    "user-theme@gnome-shell-extensions.gcampax.github.com",
)

_OBSOLETE_USER_SCHEMA_FILES: tuple[str, ...] = (
    "org.gnome.shell.extensions.global-menu.gschema.xml",
    "org.gnome.shell.extensions.grid-desktop.gschema.xml",
    "org.gnome.shell.extensions.just-perfection.gschema.xml",
    "org.gnome.shell.extensions.kiwimenu.gschema.xml",
    "org.gnome.shell.extensions.notification-banner-re-reloaded.gschema.xml",
    "org.gnome.shell.extensions.ripple.gschema.xml",
    "org.gnome.shell.extensions.dash-to-dock.gschema.xml",
    "org.gnome.shell.extensions.blur-my-shell.gschema.xml",
    "org.gnome.shell.extensions.appindicator.gschema.xml",
    "org.gnome.shell.extensions.user-theme.gschema.xml",
)

_INTERNAL_EXTENSION_KEYS: frozenset[str] = frozenset({
    "preview-name",
    "widgets",
    "settings-version",
    "grid-migrated-v2",
    "rounded-blur-notice-dismissed",
    "adopted-toggles",
    "custom-layout",
    "hidden-builtins",
    "builtin-control-sizes",
    "disabled-system-docks",
    "custom-css",
    "places",
    "recently-used",
    "import-history-from",
    "clear-history",
    "prev-entry",
    "next-entry",
    "toggle-menu",
    "private-mode-binding",
    "emoji-keybind",
    "excluded-apps",
    "whitelist",
    "blacklist",
    "debug",
    "layout-order",
    "hidden-items",
    "wide-items",
    "enabled-ubac-modules",
    "custom-tabs",
})

_SUBSCHEMA_PREFIX: dict[str, str] = {
    "org.gnome.shell.extensions.blur-my-shell.panel": "Panel",
    "org.gnome.shell.extensions.blur-my-shell.dash-to-dock": "Dock",
    "org.gnome.shell.extensions.blur-my-shell.appfolder": "Folders",
    "org.gnome.shell.extensions.blur-my-shell.popup": "Popups",
    "org.gnome.shell.extensions.blur-my-shell.applications": "Windows",
}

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
    runtime_state: str = "active"  # "active" | "relogin_required" | "error" | "disabled" | "missing"
    runtime_error: str = ""
    version_label: str = ""
    description: str = ""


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
        sys_ext = Path(os.environ.get("UBAC_SYSTEM_EXTENSIONS_DIR") or "/usr/share/gnome-shell/extensions")
        for root in (
            self.user_extensions_dir,
            sys_ext,
        ):
            cand = root / uuid
            if cand.is_dir():
                return cand
        return None

    def _resolve_schema_ids(self, spec: UbacExtensionSpec, ext_dir: Path | None) -> list[str]:
        found_ids: list[str] = []
        seen: set[str] = set()
        if ext_dir is not None:
            meta_file = ext_dir / "metadata.json"
            if meta_file.is_file():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    declared = str(meta.get("settings-schema", "")).strip()
                    if declared and self._gs.has_schema(declared):
                        found_ids.append(declared)
                        seen.add(declared)
                except (OSError, json.JSONDecodeError):
                    pass

        for sid in spec.schema_candidates:
            if sid not in seen and self._gs.has_schema(sid):
                found_ids.append(sid)
                seen.add(sid)
        return found_ids

    def _resolve_schema_id(self, spec: UbacExtensionSpec, ext_dir: Path | None) -> str:
        ids = self._resolve_schema_ids(spec, ext_dir)
        return ids[0] if ids else ""

    def _read_schema_keys(self, schema_id: str) -> list[ExtensionSchemaKey]:
        if not schema_id:
            return []
        found = self._gs.find_schema(schema_id)
        if found is None:
            return []
        schema, _src = found
        settings = Gio.Settings.new_full(schema, None, None)

        prefix = _SUBSCHEMA_PREFIX.get(schema_id, "")
        keys: list[ExtensionSchemaKey] = []
        for key_name in sorted(schema.list_keys()):
            if key_name in _INTERNAL_EXTENSION_KEYS or key_name.startswith("focus-app-"):
                continue
            skey = schema.get_key(key_name)
            vtype = skey.get_value_type().dup_string()
            if vtype not in ("b", "i", "d", "s", "as"):
                continue

            rng_kind, rng_vals = skey.get_range().unpack()
            raw_summary = (skey.get_summary() or key_name.replace("-", " ").title()).strip()
            summary = f"{prefix} · {raw_summary}" if prefix else raw_summary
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

    def _read_extension_metadata(self, ext_dir: Path | None) -> tuple[str, str]:
        if ext_dir is None:
            return "", ""
        meta_file = ext_dir / "metadata.json"
        if not meta_file.is_file():
            return "", ""
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return "", ""
        ver = str(meta.get("version-name") or meta.get("version") or "").strip()
        raw_desc = str(meta.get("description") or "").replace("\r", " ").strip()
        first_line = next((ln.strip() for ln in raw_desc.splitlines() if ln.strip()), "")
        return ver, first_line[:130]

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
        shell_reachable = self._dbus.is_shell_reachable()

        states: list[UbacExtensionState] = []
        for spec in UBAC_REQUIRED_EXTENSIONS:
            ext_dir = self._find_extension_dir(spec.uuid)
            d_info = dbus_exts.get(spec.uuid, {})
            installed = bool(ext_dir is not None or d_info)
            runtime_err = str(d_info.get("error", "") or "") if d_info else ""
            if d_info:
                state_code = int(d_info.get("state", 0) or 0)
                enabled = state_code == 1 or spec.uuid in enabled_strv
                has_prefs = bool(d_info.get("hasPrefs", False))
                if state_code == 3:
                    runtime_state = "error"
                elif state_code == 1:
                    runtime_state = "active"
                elif spec.uuid in enabled_strv:
                    runtime_state = "disabled"
                else:
                    runtime_state = "disabled"
            elif installed:
                enabled = spec.uuid in enabled_strv
                has_prefs = bool(ext_dir is not None and (ext_dir / "prefs.js").is_file())
                if not enabled:
                    runtime_state = "disabled"
                elif shell_reachable:
                    runtime_state = "relogin_required"
                else:
                    runtime_state = "active"
            else:
                enabled = False
                has_prefs = False
                runtime_state = "missing"

            schema_ids = self._resolve_schema_ids(spec, ext_dir)
            schema_id = schema_ids[0] if schema_ids else ""
            keys: list[ExtensionSchemaKey] = []
            if include_schema_keys and schema_ids:
                for sid in schema_ids:
                    keys.extend(self._read_schema_keys(sid))
            ver_lbl, meta_desc = self._read_extension_metadata(ext_dir)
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
                    runtime_state=runtime_state,
                    runtime_error=runtime_err,
                    version_label=ver_lbl,
                    description=meta_desc or spec.role,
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
        """Disable and remove superseded extensions, stale user shadows, and legacy user schemas."""
        cleaned = 0
        for old_uuid in UBAC_OBSOLETE_EXTENSIONS:
            self._dbus.disable_extension(old_uuid, self._gs)
            user_old = self.user_extensions_dir / old_uuid
            if user_old.exists():
                shutil.rmtree(user_old, ignore_errors=True)
                cleaned += 1

        sys_root = Path("/usr/share/gnome-shell/extensions")
        for shadow_uuid in _SYSTEM_SHADOWED_EXTENSIONS:
            if (sys_root / shadow_uuid).is_dir():
                user_shadow = self.user_extensions_dir / shadow_uuid
                if user_shadow.exists():
                    shutil.rmtree(user_shadow, ignore_errors=True)
                    cleaned += 1

        user_schemas_dir = get_xdg_data_home() / "glib-2.0" / "schemas"
        if user_schemas_dir.is_dir():
            removed_schema = False
            for xml_name in _OBSOLETE_USER_SCHEMA_FILES:
                cand = user_schemas_dir / xml_name
                if cand.is_file():
                    cand.unlink(missing_ok=True)
                    removed_schema = True
            if removed_schema:
                compiled = user_schemas_dir / "gschemas.compiled"
                if any(user_schemas_dir.glob("*.gschema.xml")):
                    glib_compile = shutil.which("glib-compile-schemas")
                    if glib_compile:
                        subprocess.run([glib_compile, str(user_schemas_dir)], check=False, capture_output=True, timeout=10)
                else:
                    compiled.unlink(missing_ok=True)

        if self._gs.has_schema(SCHEMA_SHELL, "disable-user-extensions"):
            self._gs.set_boolean(SCHEMA_SHELL, "disable-user-extensions", False, strict=False)
        if self._gs.has_schema(SCHEMA_SHELL, "disable-extension-version-validation"):
            self._gs.set_boolean(SCHEMA_SHELL, "disable-extension-version-validation", True, strict=False)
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
