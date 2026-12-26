"""Asynchronous Polkit (pkexec) wrapper for optional system-wide asset installation.

Ubac NEVER invokes raw `sudo` in the GUI process. User-scope operations stay
completely unprivileged; only `/usr/share/themes` and `/usr/share/icons` writes
invoke `pkexec` with the narrowly scoped `ubac-privileged-helper`.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
from typing import Callable

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import GLib, Gio  # noqa: E402

from errors import PrivilegedOperationError  # noqa: E402
from prefs import get_xdg_config_home, resolve_assets_root, resolve_helper_path  # noqa: E402


def is_privileged_popup_enabled() -> bool:
    """Return True when desktop Polkit GUI authentication popups should run for root-level changes."""
    if os.environ.get("UBAC_TEST_ISOLATED") == "1":
        return False
    if os.environ.get("UBAC_DISABLE_PKEXEC") == "1":
        return False
    return bool(shutil.which("pkexec"))


def system_fontconfig_needs_sync(user_conf: Path | None = None) -> bool:
    """Return True when `/etc/fonts/conf.d/90-ubac-fonts.conf` differs from user Fontconfig."""
    if not is_privileged_popup_enabled():
        return False
    src = user_conf or (get_xdg_config_home() / "fontconfig" / "conf.d" / "90-ubac-fonts.conf")
    if not src.is_file():
        return False
    sys_conf = Path("/etc/fonts/conf.d/90-ubac-fonts.conf")
    try:
        return (not sys_conf.is_file()) or (
            sys_conf.read_text(encoding="utf-8", errors="ignore")
            != src.read_text(encoding="utf-8", errors="ignore")
        )
    except OSError:
        return True


def needs_root_system_setup() -> bool:
    """Return True when system-wide Ubac paths or stale app overrides need root synchronization."""
    if not is_privileged_popup_enabled():
        return False
    checks = (
        Path("/usr/share/themes/Ubac/index.theme"),
        Path("/usr/share/icons/Ubac-Icons-Dark/index.theme"),
        Path("/usr/share/icons/Ubac-Icons-Light/index.theme"),
        Path("/usr/share/gnome-shell/extensions/blur-my-shell@aunetx/metadata.json"),
        Path("/usr/share/gnome-shell/theme/Ubac/gnome-shell-theme.gresource"),
        Path("/usr/share/pixmaps/ubac-logo-text-dark.svg"),
        Path("/usr/share/gdm/dconf/95-ubac-settings"),
    )
    if any(not p.is_file() for p in checks):
        return True
    if Path("/opt/beaver-notes").exists() or Path("/opt/mako").exists() or shutil.which("ghostty"):
        return True
    if not shutil.which("ptyxis"):
        return True
    if system_fontconfig_needs_sync():
        return True
    return False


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


def _run_helper_action_async(
    argv_extra: list[str],
    success_default: str,
    on_complete: Callable[[bool, str], None],
) -> None:
    """Invoke pkexec ubac-privileged-helper asynchronously without blocking the UI thread."""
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

    argv = [pkexec_bin, str(helper), *argv_extra]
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
                msg = (stdout_str or "").strip() or success_default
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


def install_system_fontconfig_async(
    conf_file: Path,
    on_complete: Callable[[bool, str], None],
) -> None:
    """Install validated 90-ubac-fonts.conf into /etc/fonts/conf.d via Polkit."""
    _run_helper_action_async(
        ["--action", "install-fontconfig", "--source", str(conf_file.resolve())],
        "Applied system-wide Fontconfig rules.",
        on_complete,
    )


def remove_system_fontconfig_async(
    on_complete: Callable[[bool, str], None],
) -> None:
    """Remove system-wide 90-ubac-fonts.conf via Polkit."""
    _run_helper_action_async(
        ["--action", "remove-fontconfig"],
        "Removed system-wide Ubac Fontconfig rules.",
        on_complete,
    )


def apply_system_setup_async(
    on_complete: Callable[[bool, str], None],
    *,
    install_apps: bool = True,
    fontconfig_file: Path | None = None,
    color_scheme: str = "",
    accent_color: str = "",
    wallpaper_path: str = "",
) -> None:
    """Authorize once via Polkit popup and install system-wide theme/icons/GDM/fonts/core apps."""
    extra = ["--action", "apply-system-setup", "--source", str(resolve_assets_root())]
    if fontconfig_file is not None and fontconfig_file.is_file():
        extra.extend(["--fontconfig", str(fontconfig_file.resolve())])
    if color_scheme in ("prefer-dark", "prefer-light", "default"):
        extra.extend(["--color-scheme", color_scheme])
    if accent_color:
        extra.extend(["--accent", accent_color])
    if wallpaper_path:
        clean_wp = wallpaper_path
        if clean_wp.startswith("file://"):
            try:
                clean_wp, _host = GLib.filename_from_uri(clean_wp)
            except GLib.Error:
                clean_wp = ""
        if clean_wp and Path(clean_wp).is_file():
            extra.extend(["--wallpaper", str(Path(clean_wp).resolve())])
    if install_apps:
        extra.append("--install-apps")
    _run_helper_action_async(extra, "Applied system-wide Ubac integration.", on_complete)


def apply_gdm_theme_async(
    on_complete: Callable[[bool, str], None],
    *,
    color_scheme: str = "prefer-dark",
    accent_color: str = "blue",
    wallpaper_path: str = "",
) -> None:
    """Apply Ubac GDM Lockscreen theme and Ubac monogram logo via Polkit."""
    extra = ["--action", "apply-gdm-theme", "--source", str(resolve_assets_root())]
    if color_scheme in ("prefer-dark", "prefer-light", "default"):
        extra.extend(["--color-scheme", color_scheme])
    if accent_color:
        extra.extend(["--accent", accent_color])
    if wallpaper_path:
        clean_wp = wallpaper_path
        if clean_wp.startswith("file://"):
            try:
                clean_wp, _host = GLib.filename_from_uri(clean_wp)
            except GLib.Error:
                clean_wp = ""
        if clean_wp and Path(clean_wp).is_file():
            extra.extend(["--wallpaper", str(Path(clean_wp).resolve())])
    _run_helper_action_async(extra, "Applied Ubac GDM Lockscreen theme.", on_complete)


def restore_gdm_theme_async(
    on_complete: Callable[[bool, str], None],
) -> None:
    """Restore stock Ubuntu Yaru GDM Lockscreen theme via Polkit."""
    _run_helper_action_async(["--action", "restore-gdm-theme"], "Restored stock GDM theme.", on_complete)


def restore_core_apps_async(
    on_complete: Callable[[bool, str], None],
) -> None:
    """Restore system-wide Ubuntu default file manager/terminal entries via Polkit."""
    _run_helper_action_async(
        ["--action", "restore-core-apps"],
        "Restored stock Ubuntu file manager and terminal defaults.",
        on_complete,
    )


def schedule_package_uninstall_async(
    on_complete: Callable[[bool, str], None],
) -> None:
    """Authorize via Polkit (pkexec) and schedule complete deb package purge."""
    _run_helper_action_async(
        ["--action", "schedule-uninstall"],
        "Scheduled Ubac package removal.",
        on_complete,
    )
