"""GNOME Shell & GNOME Shell Extensions D-Bus client for Wayland-first theme reload."""

from __future__ import annotations

from dataclasses import dataclass

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gio  # noqa: E402

from system.dconf_backup import DconfController  # noqa: E402
from system.gsettings_ctl import (  # noqa: E402
    SCHEMA_SHELL,
    SCHEMA_USER_THEME,
    GSettingsController,
)

USER_THEME_UUID = "user-theme@gnome-shell-extensions.gcampax.github.com"
USER_THEME_DCONF_KEY = "/org/gnome/shell/extensions/user-theme/name"


@dataclass(frozen=True)
class ShellReloadResult:
    theme_name: str
    config_written: bool
    live_reloaded: bool
    logout_required: bool
    method: str
    message: str
    error_code: str = ""


class GnomeShellDBusClient:
    """Communicates with org.gnome.Shell and org.gnome.Shell.Extensions over session D-Bus."""

    def __init__(self, allow_dbus: bool = True) -> None:
        self._allow_dbus = allow_dbus
        self._bus: Gio.DBusConnection | None = None

    def _get_bus(self) -> Gio.DBusConnection | None:
        if not self._allow_dbus:
            return None
        if self._bus is not None:
            return self._bus
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            return self._bus
        except GLib.Error:
            return None

    def is_shell_reachable(self) -> bool:
        bus = self._get_bus()
        if bus is None:
            return False
        try:
            bus.call_sync(
                "org.gnome.Shell",
                "/org/gnome/Shell",
                "org.freedesktop.DBus.Peer",
                "Ping",
                None,
                None,
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            )
            return True
        except GLib.Error:
            return False

    def get_shell_version(self) -> str:
        bus = self._get_bus()
        if bus is None:
            return ""
        try:
            res = bus.call_sync(
                "org.gnome.Shell.Extensions",
                "/org/gnome/Shell/Extensions",
                "org.freedesktop.DBus.Properties",
                "Get",
                GLib.Variant("(ss)", ("org.gnome.Shell.Extensions", "ShellVersion")),
                GLib.VariantType("(v)"),
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            )
            val = res.unpack()[0]
            return str(val)
        except GLib.Error:
            return ""

    def list_extensions(self) -> dict[str, dict[str, object]]:
        bus = self._get_bus()
        if bus is None:
            return {}
        try:
            res = bus.call_sync(
                "org.gnome.Shell.Extensions",
                "/org/gnome/Shell/Extensions",
                "org.gnome.Shell.Extensions",
                "ListExtensions",
                None,
                GLib.VariantType("(a{sa{sv}})"),
                Gio.DBusCallFlags.NONE,
                2500,
                None,
            )
            unpacked = res.unpack()[0]
            return dict(unpacked)
        except GLib.Error:
            return {}

    def get_extension_info(self, uuid: str) -> dict[str, object]:
        bus = self._get_bus()
        if bus is None:
            return {}
        try:
            res = bus.call_sync(
                "org.gnome.Shell.Extensions",
                "/org/gnome/Shell/Extensions",
                "org.gnome.Shell.Extensions",
                "GetExtensionInfo",
                GLib.Variant("(s)", (uuid,)),
                GLib.VariantType("(a{sv})"),
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            )
            return dict(res.unpack()[0])
        except GLib.Error:
            return {}

    def enable_extension(self, uuid: str, gsettings_ctl: GSettingsController) -> bool:
        dbus_ok = False
        bus = self._get_bus()
        if bus is not None:
            try:
                res = bus.call_sync(
                    "org.gnome.Shell.Extensions",
                    "/org/gnome/Shell/Extensions",
                    "org.gnome.Shell.Extensions",
                    "EnableExtension",
                    GLib.Variant("(s)", (uuid,)),
                    GLib.VariantType("(b)"),
                    Gio.DBusCallFlags.NONE,
                    2000,
                    None,
                )
                dbus_ok = bool(res.unpack()[0])
            except GLib.Error:
                dbus_ok = False

        if gsettings_ctl.has_schema(SCHEMA_SHELL, "enabled-extensions"):
            enabled = gsettings_ctl.get_strv(SCHEMA_SHELL, "enabled-extensions")
            if uuid not in enabled:
                enabled.append(uuid)
                gsettings_ctl.set_strv(SCHEMA_SHELL, "enabled-extensions", enabled)
            if gsettings_ctl.has_schema(SCHEMA_SHELL, "disabled-extensions"):
                disabled = gsettings_ctl.get_strv(SCHEMA_SHELL, "disabled-extensions")
                if uuid in disabled:
                    disabled = [u for u in disabled if u != uuid]
                    gsettings_ctl.set_strv(SCHEMA_SHELL, "disabled-extensions", disabled)
            return True
        return dbus_ok

    def disable_extension(self, uuid: str, gsettings_ctl: GSettingsController) -> bool:
        dbus_ok = False
        bus = self._get_bus()
        if bus is not None:
            try:
                res = bus.call_sync(
                    "org.gnome.Shell.Extensions",
                    "/org/gnome/Shell/Extensions",
                    "org.gnome.Shell.Extensions",
                    "DisableExtension",
                    GLib.Variant("(s)", (uuid,)),
                    GLib.VariantType("(b)"),
                    Gio.DBusCallFlags.NONE,
                    2000,
                    None,
                )
                dbus_ok = bool(res.unpack()[0])
            except GLib.Error:
                dbus_ok = False

        if gsettings_ctl.has_schema(SCHEMA_SHELL, "enabled-extensions"):
            enabled = [u for u in gsettings_ctl.get_strv(SCHEMA_SHELL, "enabled-extensions") if u != uuid]
            gsettings_ctl.set_strv(SCHEMA_SHELL, "enabled-extensions", enabled)
            if gsettings_ctl.has_schema(SCHEMA_SHELL, "disabled-extensions"):
                disabled = gsettings_ctl.get_strv(SCHEMA_SHELL, "disabled-extensions")
                if uuid not in disabled:
                    disabled.append(uuid)
                    gsettings_ctl.set_strv(SCHEMA_SHELL, "disabled-extensions", disabled)
            return True
        return dbus_ok

    def reload_extension(self, uuid: str) -> tuple[bool, str]:
        """Invoke org.gnome.Shell.Extensions.ReloadExtension(uuid) over session D-Bus."""
        bus = self._get_bus()
        if bus is None:
            return False, "Session D-Bus unavailable"
        try:
            bus.call_sync(
                "org.gnome.Shell.Extensions",
                "/org/gnome/Shell/Extensions",
                "org.gnome.Shell.Extensions",
                "ReloadExtension",
                GLib.Variant("(s)", (uuid,)),
                None,
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
            return True, f"Reloaded extension '{uuid}' via D-Bus."
        except GLib.Error as exc:
            return False, exc.message

    def install_remote_extension(self, uuid: str) -> tuple[bool, str]:
        """Request GNOME Shell Extensions D-Bus InstallRemoteExtension(uuid)."""
        bus = self._get_bus()
        if bus is None:
            return False, "Session D-Bus unavailable"
        try:
            res = bus.call_sync(
                "org.gnome.Shell.Extensions",
                "/org/gnome/Shell/Extensions",
                "org.gnome.Shell.Extensions",
                "InstallRemoteExtension",
                GLib.Variant("(s)", (uuid,)),
                GLib.VariantType("(s)"),
                Gio.DBusCallFlags.NONE,
                15000,
                None,
            )
            status = str(res.unpack()[0])
            return status in ("successful", "already_installed"), status
        except GLib.Error as exc:
            return False, exc.message

    def launch_extension_prefs(self, uuid: str) -> tuple[bool, str]:
        """Open native GNOME Shell extension preferences dialog via D-Bus."""
        bus = self._get_bus()
        if bus is None:
            return False, "Session D-Bus unavailable"
        try:
            bus.call_sync(
                "org.gnome.Shell.Extensions",
                "/org/gnome/Shell/Extensions",
                "org.gnome.Shell.Extensions",
                "LaunchExtensionPrefs",
                GLib.Variant("(s)", (uuid,)),
                None,
                Gio.DBusCallFlags.NONE,
                2500,
                None,
            )
            return True, f"Opened native preferences for '{uuid}'."
        except GLib.Error as exc:
            return False, exc.message

    def eval_load_theme(self) -> tuple[bool, str]:
        """Invoke org.gnome.Shell.Eval('Main.loadTheme();') if allowed by shell policy."""
        bus = self._get_bus()
        if bus is None:
            return False, "Session D-Bus unavailable"
        try:
            res = bus.call_sync(
                "org.gnome.Shell",
                "/org/gnome/Shell",
                "org.gnome.Shell",
                "Eval",
                GLib.Variant("(s)", ("Main.loadTheme();",)),
                GLib.VariantType("(bs)"),
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
            ok, payload = res.unpack()
            return bool(ok), str(payload)
        except GLib.Error as exc:
            return False, exc.message

    def apply_shell_theme(
        self,
        theme_name: str,
        gsettings_ctl: GSettingsController,
        dconf_ctl: DconfController,
    ) -> ShellReloadResult:
        """Write User Theme key and trigger live GNOME Shell theme reload with failure isolation."""
        self.enable_extension(USER_THEME_UUID, gsettings_ctl)

        config_written = False
        if gsettings_ctl.has_schema(SCHEMA_USER_THEME, "name"):
            try:
                wr = gsettings_ctl.set_string(SCHEMA_USER_THEME, "name", theme_name)
                config_written = wr.matched
            except Exception:
                config_written = False

        if not config_written and dconf_ctl.is_available():
            try:
                dconf_ctl.write_string_key(USER_THEME_DCONF_KEY, theme_name)
                config_written = dconf_ctl.read_key(USER_THEME_DCONF_KEY) == theme_name
            except Exception:
                config_written = False

        if not config_written:
            return ShellReloadResult(
                theme_name=theme_name,
                config_written=False,
                live_reloaded=False,
                logout_required=True,
                method="failed",
                message="Could not write User Themes extension key; GTK and icon themes remain active.",
                error_code="UBAC-E501",
            )

        # 1. Try direct org.gnome.Shell.Eval("Main.loadTheme();")
        eval_ok, _ = self.eval_load_theme()
        if eval_ok:
            return ShellReloadResult(
                theme_name=theme_name,
                config_written=True,
                live_reloaded=True,
                logout_required=False,
                method="dbus-eval",
                message=f"GNOME Shell theme '{theme_name}' reloaded via org.gnome.Shell.Eval.",
            )

        # 2. On GNOME 45+ (unsafe_mode=false), check if user-theme extension is active in-session.
        #    State 1 == ENABLED/ACTIVE in GNOME Shell Extensions API; writing `name` triggers
        #    user-theme's internal changed::name handler which executes Main.loadTheme() in-process.
        ext_info = self.get_extension_info(USER_THEME_UUID)
        ext_state = ext_info.get("state")
        if ext_state == 1:
            return ShellReloadResult(
                theme_name=theme_name,
                config_written=True,
                live_reloaded=True,
                logout_required=False,
                method="user-theme-extension",
                message=f"GNOME Shell theme '{theme_name}' applied dynamically via User Themes extension.",
            )

        # 3. Graceful fallback: configuration persisted, inform user a re-login may be needed.
        return ShellReloadResult(
            theme_name=theme_name,
            config_written=True,
            live_reloaded=False,
            logout_required=True,
            method="deferred-relogin",
            message=(
                f"Shell theme '{theme_name}' saved. Because User Themes extension is not active "
                "in the current Wayland session or D-Bus reload is unavailable, log out and back in "
                "to refresh the top bar."
            ),
            error_code="UBAC-E501",
        )
