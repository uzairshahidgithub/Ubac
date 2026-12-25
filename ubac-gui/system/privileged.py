"""Asynchronous Polkit (pkexec) wrapper for optional system-wide asset installation.

Ubac NEVER invokes raw `sudo` in the GUI process. User-scope operations stay
completely unprivileged; only `/usr/share/themes` and `/usr/share/icons` writes
invoke `pkexec` with the narrowly scoped `ubac-privileged-helper`.
"""

from __future__ import annotations

from pathlib import Path
import shutil
from typing import Callable

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gio  # noqa: E402

from errors import PrivilegedOperationError  # noqa: E402
from prefs import resolve_helper_path  # noqa: E402


def install_system_asset_async(
    asset_type: str,
    source_dir: Path,
    asset_name: str,
    on_complete: Callable[[bool, str], None],
) -> None:
    """Run `pkexec ubac-privileged-helper` asynchronously without blocking the GTK main loop."""
    if asset_type not in ("theme", "icon", "font"):
        on_complete(False, f"Unsupported privileged asset type: {asset_type}")
        return

    pkexec_bin = shutil.which("pkexec")
    if not pkexec_bin:
        on_complete(False, str(PrivilegedOperationError("pkexec is not available on this system")))
        return

    helper = resolve_helper_path()
    if not helper.is_file():
        on_complete(
            False,
            str(PrivilegedOperationError("Privileged helper script not found", str(helper))),
        )
        return

    argv = [
        pkexec_bin,
        str(helper),
        "--type",
        asset_type,
        "--source",
        str(source_dir.resolve()),
        "--name",
        asset_name,
    ]

    try:
        launcher = Gio.SubprocessLauncher.new(
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
        )
        proc = launcher.spawnv(argv)
    except GLib.Error as exc:
        on_complete(False, str(PrivilegedOperationError("Failed launching pkexec", exc.message)))
        return

    def _on_finished(
        subprocess_obj: Gio.Subprocess,
        result: Gio.AsyncResult,
    ) -> None:
        try:
            _ok, stdout_str, stderr_str = subprocess_obj.communicate_utf8_finish(result)
            if subprocess_obj.get_successful():
                msg = (stdout_str or "").strip() or f"Installed {asset_name} system-wide."
                on_complete(True, msg)
            else:
                status = subprocess_obj.get_exit_status()
                detail = (stderr_str or stdout_str or f"exit status {status}").strip()
                err = PrivilegedOperationError(
                    "System-wide installation was cancelled or denied by Polkit",
                    detail,
                )
                on_complete(False, str(err))
        except GLib.Error as exc:
            err = PrivilegedOperationError("Privileged helper failed", exc.message)
            on_complete(False, str(err))

    proc.communicate_utf8_async(None, None, _on_finished)


def install_system_fontconfig_async(
    conf_file: Path,
    on_complete: Callable[[bool, str], None],
) -> None:
    """Install validated 90-ubac-fonts.conf into /etc/fonts/conf.d via Polkit."""
    pkexec_bin = shutil.which("pkexec")
    if not pkexec_bin:
        on_complete(False, str(PrivilegedOperationError("pkexec is not available on this system")))
        return
    helper = resolve_helper_path()
    if not helper.is_file():
        on_complete(
            False,
            str(PrivilegedOperationError("Privileged helper script not found", str(helper))),
        )
        return

    argv = [
        pkexec_bin,
        str(helper),
        "--action",
        "install-fontconfig",
        "--source",
        str(conf_file.resolve()),
    ]
    try:
        launcher = Gio.SubprocessLauncher.new(
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
        )
        proc = launcher.spawnv(argv)
    except GLib.Error as exc:
        on_complete(False, str(PrivilegedOperationError("Failed launching pkexec", exc.message)))
        return

    def _on_finished(subprocess_obj: Gio.Subprocess, result: Gio.AsyncResult) -> None:
        try:
            _ok, stdout_str, stderr_str = subprocess_obj.communicate_utf8_finish(result)
            if subprocess_obj.get_successful():
                msg = (stdout_str or "").strip() or "Applied system-wide Fontconfig rules."
                on_complete(True, msg)
            else:
                status = subprocess_obj.get_exit_status()
                detail = (stderr_str or stdout_str or f"exit status {status}").strip()
                on_complete(
                    False,
                    str(PrivilegedOperationError("Polkit authorization cancelled or failed", detail)),
                )
        except GLib.Error as exc:
            on_complete(False, str(PrivilegedOperationError("Privileged helper failed", exc.message)))

    proc.communicate_utf8_async(None, None, _on_finished)


def schedule_package_uninstall_async(
    on_complete: Callable[[bool, str], None],
) -> None:
    """Authorize via Polkit (pkexec) and schedule complete deb package purge."""
    pkexec_bin = shutil.which("pkexec")
    if not pkexec_bin:
        on_complete(False, str(PrivilegedOperationError("pkexec is not available on this system")))
        return

    helper = resolve_helper_path()
    if not helper.is_file():
        on_complete(
            False,
            str(PrivilegedOperationError("Privileged helper script not found", str(helper))),
        )
        return

    argv = [
        pkexec_bin,
        str(helper),
        "--action",
        "schedule-uninstall",
    ]
    try:
        launcher = Gio.SubprocessLauncher.new(
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
        )
        proc = launcher.spawnv(argv)
    except GLib.Error as exc:
        on_complete(False, str(PrivilegedOperationError("Failed launching pkexec", exc.message)))
        return

    def _on_finished(
        subprocess_obj: Gio.Subprocess,
        result: Gio.AsyncResult,
    ) -> None:
        try:
            _ok, stdout_str, stderr_str = subprocess_obj.communicate_utf8_finish(result)
            if subprocess_obj.get_successful():
                msg = (stdout_str or "").strip() or "Scheduled Ubac package removal."
                on_complete(True, msg)
            else:
                status = subprocess_obj.get_exit_status()
                detail = (stderr_str or stdout_str or f"exit status {status}").strip()
                err = PrivilegedOperationError(
                    "Removal was cancelled or denied by Polkit",
                    detail,
                )
                on_complete(False, str(err))
        except GLib.Error as exc:
            err = PrivilegedOperationError("Privileged helper failed", exc.message)
            on_complete(False, str(err))

    proc.communicate_utf8_async(None, None, _on_finished)


def install_system_fontconfig_async(
    conf_file: Path,
    on_complete: Callable[[bool, str], None],
) -> None:
    """Install validated 90-ubac-fonts.conf into /etc/fonts/conf.d via Polkit."""
    pkexec_bin = shutil.which("pkexec")
    if not pkexec_bin:
        on_complete(False, str(PrivilegedOperationError("pkexec is not available on this system")))
        return
    helper = resolve_helper_path()
    if not helper.is_file():
        on_complete(
            False,
            str(PrivilegedOperationError("Privileged helper script not found", str(helper))),
        )
        return

    argv = [
        pkexec_bin,
        str(helper),
        "--action",
        "install-fontconfig",
        "--source",
        str(conf_file.resolve()),
    ]
    try:
        launcher = Gio.SubprocessLauncher.new(
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
        )
        proc = launcher.spawnv(argv)
    except GLib.Error as exc:
        on_complete(False, str(PrivilegedOperationError("Failed launching pkexec", exc.message)))
        return

    def _on_finished(subprocess_obj: Gio.Subprocess, result: Gio.AsyncResult) -> None:
        try:
            _ok, stdout_str, stderr_str = subprocess_obj.communicate_utf8_finish(result)
            if subprocess_obj.get_successful():
                msg = (stdout_str or "").strip() or "Applied system-wide Fontconfig rules."
                on_complete(True, msg)
            else:
                status = subprocess_obj.get_exit_status()
                detail = (stderr_str or stdout_str or f"exit status {status}").strip()
                on_complete(
                    False,
                    str(PrivilegedOperationError("Polkit authorization cancelled or failed", detail)),
                )
        except GLib.Error as exc:
            on_complete(False, str(PrivilegedOperationError("Privileged helper failed", exc.message)))

    proc.communicate_utf8_async(None, None, _on_finished)
