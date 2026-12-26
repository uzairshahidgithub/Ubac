"""Typed, read-back-verified GSettings controller for Ubac.

Every appearance read and write goes directly through authoritative GNOME
GSettings schemas (Gio.Settings) with immediate sync + read-back validation.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gio  # noqa: E402

from errors import (  # noqa: E402
    GSettingsWriteError,
    InvalidSettingValueError,
    ReadBackMismatchError,
    SchemaMissingError,
)
from prefs import get_xdg_data_home, resolve_assets_root  # noqa: E402

SCHEMA_INTERFACE = "org.gnome.desktop.interface"
SCHEMA_BACKGROUND = "org.gnome.desktop.background"
SCHEMA_WM_PREFS = "org.gnome.desktop.wm.preferences"
SCHEMA_SHELL = "org.gnome.shell"
SCHEMA_USER_THEME = "org.gnome.shell.extensions.user-theme"
SCHEMA_BLUR_MY_SHELL = "org.gnome.shell.extensions.blur-my-shell"

STANDARD_ACCENT_PALETTE: list[tuple[str, str, str]] = [
    ("blue", "Blue", "#3584e4"),
    ("teal", "Teal", "#2190a4"),
    ("green", "Green", "#3a944a"),
    ("yellow", "Yellow", "#c88800"),
    ("orange", "Orange", "#ed5b00"),
    ("red", "Red", "#e62d42"),
    ("pink", "Pink", "#d56199"),
    ("purple", "Purple", "#9141ac"),
    ("slate", "Slate", "#6f8396"),
    ("brown", "Brown", "#986a44"),
]


@dataclass(frozen=True)
class WriteResult:
    schema: str
    key: str
    expected: Any
    actual: Any
    matched: bool
    cli_command: str
    warning: str = ""


FailureInjector = Callable[[str, str, Any], Exception | None]
SimulateMismatchHook = Callable[[str, str, Any], Any]


class GSettingsController:
    """Authoritative GSettings access layer with read-back consistency checks."""

    def __init__(
        self,
        failure_injector: FailureInjector | None = None,
        mismatch_hook: SimulateMismatchHook | None = None,
    ) -> None:
        self._failure_injector = failure_injector
        self._mismatch_hook = mismatch_hook
        self._watched_settings: list[tuple[Gio.Settings, int]] = []

    # ------------------------------------------------------------------
    # Schema discovery (system + local user/extension schema directories)
    # ------------------------------------------------------------------
    def _candidate_schema_dirs(self) -> list[Path]:
        data_home = get_xdg_data_home()
        candidates: list[Path] = [data_home / "glib-2.0" / "schemas"]

        for ext_root in (
            data_home / "gnome-shell" / "extensions",
            Path("/usr/share/gnome-shell/extensions"),
            resolve_assets_root() / "extensions",
        ):
            if ext_root.is_dir():
                for child in sorted(ext_root.iterdir()):
                    sdir = child / "schemas"
                    if (sdir / "gschemas.compiled").is_file():
                        candidates.append(sdir)
        return candidates

    def find_schema(self, schema_id: str) -> tuple[Gio.SettingsSchema, Gio.SettingsSchemaSource] | None:
        default_source = Gio.SettingsSchemaSource.get_default()
        if default_source is not None:
            schema = default_source.lookup(schema_id, True)
            if schema is not None:
                return schema, default_source

        for sdir in self._candidate_schema_dirs():
            if not (sdir / "gschemas.compiled").is_file():
                continue
            try:
                src = Gio.SettingsSchemaSource.new_from_directory(
                    str(sdir), default_source, True
                )
            except GLib.Error:
                continue
            schema = src.lookup(schema_id, True)
            if schema is not None:
                return schema, src
        return None

    def has_schema(self, schema_id: str, key: str | None = None) -> bool:
        found = self.find_schema(schema_id)
        if found is None:
            return False
        schema, _ = found
        if key is not None:
            return schema.has_key(key)
        return True

    def get_settings(self, schema_id: str) -> Gio.Settings:
        found = self.find_schema(schema_id)
        if found is None:
            raise SchemaMissingError(schema_id)
        schema, _ = found
        return Gio.Settings.new_full(schema, None, None)

    def get_key_range(self, schema_id: str, key: str) -> tuple[str, Any] | None:
        found = self.find_schema(schema_id)
        if found is None:
            return None
        schema, _ = found
        if not schema.has_key(key):
            return None
        skey = schema.get_key(key)
        kind, values = skey.get_range().unpack()
        return kind, values

    # ------------------------------------------------------------------
    # Capability queries (GNOME 45 vs GNOME 47+ accent-color)
    # ------------------------------------------------------------------
    def supports_accent_color(self) -> bool:
        return self.has_schema(SCHEMA_INTERFACE, "accent-color")

    def supported_accent_colors(self) -> list[str]:
        if not self.supports_accent_color():
            return [slug for slug, _, _ in STANDARD_ACCENT_PALETTE]
        rng = self.get_key_range(SCHEMA_INTERFACE, "accent-color")
        if rng is None:
            return [slug for slug, _, _ in STANDARD_ACCENT_PALETTE]
        kind, values = rng
        if kind == "enum" and isinstance(values, list) and values:
            return [str(v) for v in values]
        # Free-string schema on custom or future GNOME versions
        return [slug for slug, _, _ in STANDARD_ACCENT_PALETTE]

    def is_accent_value_valid(self, color: str) -> bool:
        if not self.supports_accent_color():
            return False
        rng = self.get_key_range(SCHEMA_INTERFACE, "accent-color")
        if rng is None:
            return False
        kind, values = rng
        if kind == "enum":
            return color in values
        return bool(color and isinstance(color, str))

    # ------------------------------------------------------------------
    # Typed reads (authoritative native truth)
    # ------------------------------------------------------------------
    def get_string(self, schema_id: str, key: str, default: str = "") -> str:
        found = self.find_schema(schema_id)
        if found is None or not found[0].has_key(key):
            return default
        settings = Gio.Settings.new_full(found[0], None, None)
        return settings.get_string(key)

    def get_boolean(self, schema_id: str, key: str, default: bool = True) -> bool:
        found = self.find_schema(schema_id)
        if found is None or not found[0].has_key(key):
            return default
        settings = Gio.Settings.new_full(found[0], None, None)
        return settings.get_boolean(key)

    def get_int(self, schema_id: str, key: str, default: int = 0) -> int:
        found = self.find_schema(schema_id)
        if found is None or not found[0].has_key(key):
            return default
        settings = Gio.Settings.new_full(found[0], None, None)
        return settings.get_int(key)

    def get_double(self, schema_id: str, key: str, default: float = 0.0) -> float:
        found = self.find_schema(schema_id)
        if found is None or not found[0].has_key(key):
            return default
        settings = Gio.Settings.new_full(found[0], None, None)
        return settings.get_double(key)

    def get_default_value(self, schema_id: str, key: str) -> Any:
        found = self.find_schema(schema_id)
        if found is None or not found[0].has_key(key):
            return None
        skey = found[0].get_key(key)
        return skey.get_default_value().unpack()

    def reset_key(self, schema_id: str, key: str) -> bool:
        """Reset a GSettings key directly to its compiled schema default value."""
        found = self.find_schema(schema_id)
        if found is None or not found[0].has_key(key):
            return False
        settings = Gio.Settings.new_full(found[0], None, None)
        if not settings.is_writable(key):
            return False
        settings.reset(key)
        Gio.Settings.sync()
        return True

    def get_strv(self, schema_id: str, key: str) -> list[str]:
        found = self.find_schema(schema_id)
        if found is None or not found[0].has_key(key):
            return []
        settings = Gio.Settings.new_full(found[0], None, None)
        return list(settings.get_strv(key))

    def snapshot_live_appearance(self) -> dict[str, Any]:
        """Read current desktop appearance directly from GNOME GSettings."""
        state: dict[str, Any] = {
            "gtk_theme": self.get_string(SCHEMA_INTERFACE, "gtk-theme"),
            "icon_theme": self.get_string(SCHEMA_INTERFACE, "icon-theme"),
            "cursor_theme": self.get_string(SCHEMA_INTERFACE, "cursor-theme"),
            "color_scheme": self.get_string(SCHEMA_INTERFACE, "color-scheme", "default"),
            "accent_color": self.get_string(SCHEMA_INTERFACE, "accent-color", "blue"),
            "enable_animations": self.get_boolean(SCHEMA_INTERFACE, "enable-animations", True),
            "picture_uri": self.get_string(SCHEMA_BACKGROUND, "picture-uri"),
            "picture_uri_dark": self.get_string(SCHEMA_BACKGROUND, "picture-uri-dark"),
            "picture_options": self.get_string(SCHEMA_BACKGROUND, "picture-options", "zoom"),
            "shell_theme": self.get_string(SCHEMA_USER_THEME, "name", ""),
            "button_layout": self.get_string(SCHEMA_WM_PREFS, "button-layout", "close,minimize,maximize:"),
        }
        return state

    # ------------------------------------------------------------------
    # Typed writes with write -> sync -> read-back verification
    # ------------------------------------------------------------------
    def _check_injections(self, schema_id: str, key: str, value: Any) -> None:
        env_fail = os.environ.get("UBAC_SIMULATE_WRITE_FAILURE", "")
        if env_fail and env_fail in (f"{schema_id}:{key}", schema_id, key, "*"):
            raise GSettingsWriteError(
                schema_id, key, f"Simulated write failure triggered by UBAC_SIMULATE_WRITE_FAILURE={env_fail}"
            )
        if self._failure_injector is not None:
            exc = self._failure_injector(schema_id, key, value)
            if exc is not None:
                raise exc

    def _validate_and_open(self, schema_id: str, key: str, value: Any) -> Gio.Settings:
        self._check_injections(schema_id, key, value)
        found = self.find_schema(schema_id)
        if found is None:
            raise SchemaMissingError(schema_id)
        schema, _ = found
        if not schema.has_key(key):
            raise SchemaMissingError(schema_id, key)

        skey = schema.get_key(key)
        kind, allowed = skey.get_range().unpack()
        if kind == "enum" and isinstance(allowed, list) and value not in allowed:
            raise InvalidSettingValueError(schema_id, key, value, allowed)
        if kind == "range" and isinstance(allowed, tuple) and len(allowed) == 2:
            lo, hi = allowed
            if not (lo <= value <= hi):
                raise InvalidSettingValueError(schema_id, key, value, allowed)

        settings = Gio.Settings.new_full(schema, None, None)
        if not settings.is_writable(key):
            raise GSettingsWriteError(schema_id, key, "Key is locked/non-writable in dconf policy")
        return settings

    def _finalize_write(
        self,
        schema_id: str,
        key: str,
        expected: Any,
        reader: Callable[[], Any],
        cli_repr: str,
        strict: bool,
    ) -> WriteResult:
        Gio.Settings.sync()
        actual = reader()
        if self._mismatch_hook is not None:
            actual = self._mismatch_hook(schema_id, key, actual)
        matched = actual == expected
        cmd = f"gsettings set {schema_id} {key} {cli_repr}"
        warning = ""
        if not matched:
            if strict:
                raise ReadBackMismatchError(schema_id, key, expected, actual)
            warning = (
                f"Read-back mismatch on {schema_id} {key}: "
                f"wrote {expected!r} but read back {actual!r}."
            )
        return WriteResult(
            schema=schema_id,
            key=key,
            expected=expected,
            actual=actual,
            matched=matched,
            cli_command=cmd,
            warning=warning,
        )

    def set_string(self, schema_id: str, key: str, value: str, strict: bool = False) -> WriteResult:
        settings = self._validate_and_open(schema_id, key, value)
        ok = settings.set_string(key, value)
        if not ok:
            raise GSettingsWriteError(schema_id, key, f"Gio.Settings.set_string rejected {value!r}")
        escaped = "'" + value.replace("'", "'\\''") + "'"
        return self._finalize_write(
            schema_id, key, value, lambda: settings.get_string(key), escaped, strict
        )

    def set_boolean(self, schema_id: str, key: str, value: bool, strict: bool = False) -> WriteResult:
        settings = self._validate_and_open(schema_id, key, value)
        ok = settings.set_boolean(key, bool(value))
        if not ok:
            raise GSettingsWriteError(schema_id, key, f"Gio.Settings.set_boolean rejected {value!r}")
        cli_val = "true" if value else "false"
        return self._finalize_write(
            schema_id, key, bool(value), lambda: settings.get_boolean(key), cli_val, strict
        )

    def set_int(self, schema_id: str, key: str, value: int, strict: bool = False) -> WriteResult:
        settings = self._validate_and_open(schema_id, key, int(value))
        ok = settings.set_int(key, int(value))
        if not ok:
            raise GSettingsWriteError(schema_id, key, f"Gio.Settings.set_int rejected {value!r}")
        return self._finalize_write(
            schema_id, key, int(value), lambda: settings.get_int(key), str(int(value)), strict
        )

    def set_double(self, schema_id: str, key: str, value: float, strict: bool = False) -> WriteResult:
        settings = self._validate_and_open(schema_id, key, float(value))
        ok = settings.set_double(key, float(value))
        if not ok:
            raise GSettingsWriteError(schema_id, key, f"Gio.Settings.set_double rejected {value!r}")
        return self._finalize_write(
            schema_id, key, float(value), lambda: settings.get_double(key), f"{float(value):.3f}", strict
        )

    def set_strv(self, schema_id: str, key: str, values: list[str], strict: bool = False) -> WriteResult:
        settings = self._validate_and_open(schema_id, key, list(values))
        ok = settings.set_strv(key, list(values))
        if not ok:
            raise GSettingsWriteError(schema_id, key, "Gio.Settings.set_strv failed")
        return self._finalize_write(
            schema_id, key, list(values), lambda: list(settings.get_strv(key)), repr(list(values)), strict
        )

    # ------------------------------------------------------------------
    # Optional event-driven watcher (pull-based by default; zero polling)
    # ------------------------------------------------------------------
    def set_watch_enabled(self, enabled: bool, on_changed: Callable[[str, str], None] | None = None) -> None:
        self.clear_watchers()
        if not enabled or on_changed is None:
            return
        for schema_id in (SCHEMA_INTERFACE, SCHEMA_BACKGROUND, SCHEMA_USER_THEME):
            found = self.find_schema(schema_id)
            if found is None:
                continue
            settings = Gio.Settings.new_full(found[0], None, None)

            def _handler(_s: Gio.Settings, changed_key: str, sid: str = schema_id) -> None:
                on_changed(sid, changed_key)

            handler_id = settings.connect("changed", _handler)
            # Strong reference kept so GC never drops Gio.Settings signal connections.
            self._watched_settings.append((settings, handler_id))

    def clear_watchers(self) -> None:
        for settings, handler_id in self._watched_settings:
            try:
                settings.disconnect(handler_id)
            except Exception:
                pass
        self._watched_settings.clear()
