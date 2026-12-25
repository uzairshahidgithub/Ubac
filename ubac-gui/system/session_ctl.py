"""GNOME Session logout utilities for activating desktop transitions or package removal."""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Callable

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gio  # noqa: E402

_LOGOUT_TEST_HOOK: Callable[[], None] | None = None


def set_logout_test_hook(hook: Callable[[], None] | None) -> None:
    """Register an in-process test callback triggered when logout is requested."""
    global _LOGOUT_TEST_HOOK
    _LOGOUT_TEST_HOOK = hook


def _perform_dbus_or_cli_logout() -> tuple[bool, str]:
    if _LOGOUT_TEST_HOOK is not None:
        _LOGOUT_TEST_HOOK()
        return True, "test-hook"

    if os.environ.get("UBAC_DISABLE_LOGOUT", "").strip() in ("1", "true", "yes"):
        return False, "skipped-by-env"

    for mode in (1, 2):
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.call_sync(
                "org.gnome.SessionManager",
                "/org/gnome/SessionManager",
                "org.gnome.SessionManager",
                "Logout",
                GLib.Variant("(u)", (mode,)),
                None,
                Gio.DBusCallFlags.NONE,
                3000,
                None,
            )
            return True, f"org.gnome.SessionManager(mode={mode})"
        except GLib.Error:
            continue

    quit_bin = shutil.which("gnome-session-quit")
    if quit_bin:
        try:
            subprocess.Popen(
                [quit_bin, "--logout", "--no-prompt"],
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            return True, "gnome-session-quit"
        except OSError:
            pass

    return False, "unavailable"


def request_session_logout(
    delay_ms: int = 250,
    on_not_triggered: Callable[[str], None] | None = None,
) -> tuple[bool, str]:
    """Flush GSettings and request an automatic GNOME session logout.

    When `delay_ms > 0` and running inside an active GTK/GLib loop, schedules the
    logout call asynchronously after flushing settings so the UI remains responsive.
    In headless tests (`UBAC_DISABLE_LOGOUT=1` or active `_LOGOUT_TEST_HOOK`),
    executes synchronously and invokes `on_not_triggered` if logout was skipped.
    """
    Gio.Settings.sync()

    if _LOGOUT_TEST_HOOK is not None or os.environ.get("UBAC_DISABLE_LOGOUT", "").strip() in (
        "1",
        "true",
        "yes",
    ):
        ok, method = _perform_dbus_or_cli_logout()
        if not ok and on_not_triggered is not None:
            on_not_triggered(method)
        return ok, method

    if delay_ms <= 0:
        ok, method = _perform_dbus_or_cli_logout()
        if not ok and on_not_triggered is not None:
            on_not_triggered(method)
        return ok, method

    def _fire() -> bool:
        try:
            ok, method = _perform_dbus_or_cli_logout()
            if not ok and on_not_triggered is not None:
                on_not_triggered(method)
        finally:
            if on_not_triggered is None:
                pass
        return GLib.SOURCE_REMOVE

    GLib.timeout_add(delay_ms, _fire)
    return True, "scheduled"
