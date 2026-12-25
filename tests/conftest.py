"""Pytest configuration ensuring every test run executes inside an isolated
`dbus-run-session` sandbox so the host user's live GNOME dconf is never touched."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def pytest_cmdline_main(config: pytest.Config) -> int | None:
    if os.environ.get("UBAC_TEST_ISOLATED") == "1":
        return None

    dbus_run = shutil.which("dbus-run-session")
    if not dbus_run:
        return None

    sandbox = tempfile.mkdtemp(prefix="ubac-dbus-sandbox-")
    try:
        env = os.environ.copy()
        env["UBAC_TEST_ISOLATED"] = "1"
        env["UBAC_DISABLE_LOGOUT"] = "1"
        env["HOME"] = sandbox
        env["XDG_CONFIG_HOME"] = f"{sandbox}/.config"
        env["XDG_DATA_HOME"] = f"{sandbox}/.local/share"
        env["XDG_CACHE_HOME"] = f"{sandbox}/.cache"
        env["XDG_RUNTIME_DIR"] = f"{sandbox}/run"
        for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
            Path(env[key]).mkdir(parents=True, exist_ok=True)
        os.chmod(env["XDG_RUNTIME_DIR"], 0o700)
        env.pop("DBUS_SESSION_BUS_ADDRESS", None)
        env.pop("DCONF_PROFILE", None)
        env.pop("GSETTINGS_BACKEND", None)
        env.pop("WAYLAND_DISPLAY", None)

        raw_args = [str(a) for a in config.invocation_params.args]
        xvfb_run = shutil.which("xvfb-run")
        if xvfb_run:
            env["GDK_BACKEND"] = "x11"
            env["GSK_RENDERER"] = "cairo"
            cmd = [dbus_run, "--", xvfb_run, "-a", sys.executable, "-m", "pytest", *raw_args]
        else:
            cmd = [dbus_run, "--", sys.executable, "-m", "pytest", *raw_args]

        proc = subprocess.run(
            cmd,
            env=env,
            cwd=str(config.invocation_params.dir),
        )
        return proc.returncode
    finally:
        doc_mount = Path(sandbox) / "run" / "doc"
        if doc_mount.exists():
            subprocess.run(
                ["fusermount3", "-u", "-z", str(doc_mount)],
                check=False,
                capture_output=True,
            )
        shutil.rmtree(sandbox, ignore_errors=True)
