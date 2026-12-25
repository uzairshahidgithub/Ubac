"""Native GNOME GTK4 application restorer for Ubuntu + macOS 26 Tahoe skin.

Ensures Beaver Notes, Mako, and Ghostty overrides are cleanly removed and restores
Ubuntu GNOME's native GTK4 applications so every window follows the Tahoe skin:
- Files (`org.gnome.Nautilus.desktop`)
- Terminal (`org.gnome.Ptyxis.desktop`)
- Notes / Text Editor (`org.gnome.TextEditor.desktop`)
"""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path
import shutil

from prefs import get_xdg_config_home, get_xdg_data_home
from system.gsettings_ctl import (
    SCHEMA_SHELL,
    GSettingsController,
)

SCHEMA_NAUTILUS_PREFS = "org.gnome.nautilus.preferences"
SCHEMA_DEFAULT_TERMINAL = "org.gnome.desktop.default-applications.terminal"


@dataclass(frozen=True)
class CoreAppStatus:
    role: str
    replacement_name: str
    replacement_desktop: str
    installed: bool
    is_default: bool
    legacy_hidden: bool


@dataclass(frozen=True)
class CoreAppsSummary:
    apps: tuple[CoreAppStatus, ...]

    @property
    def all_installed(self) -> bool:
        return all(a.installed for a in self.apps)

    @property
    def all_defaults(self) -> bool:
        return all(a.is_default for a in self.apps)


def _find_desktop_file(desktop_id: str) -> Path | None:
    search_dirs = (
        get_xdg_data_home() / "applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
    )
    for d in search_dirs:
        cand = d / desktop_id
        if cand.is_file():
            try:
                raw = cand.read_text(encoding="utf-8", errors="ignore")
                if "Hidden=true" in raw or "NoDisplay=true" in raw:
                    continue
            except OSError:
                pass
            return cand
    return None


def _is_desktop_hidden_for_user(desktop_id: str) -> bool:
    import os

    dirs = (
        (get_xdg_data_home() / "applications",)
        if os.environ.get("UBAC_TEST_ISOLATED") == "1"
        else (
            get_xdg_data_home() / "applications",
            Path("/usr/local/share/applications"),
        )
    )
    for d in dirs:
        cand = d / desktop_id
        if cand.is_file():
            txt = cand.read_text(encoding="utf-8", errors="ignore")
            if "Hidden=true" in txt:
                return True
    return False


def _update_mimeapps_file(mime_path: Path, updates: dict[str, str]) -> None:
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    cp.optionxform = str  # type: ignore[assignment]
    if mime_path.is_file():
        try:
            cp.read(mime_path, encoding="utf-8")
        except configparser.Error:
            pass
    if not cp.has_section("Default Applications"):
        cp.add_section("Default Applications")
    for k, v in updates.items():
        if v:
            cp.set("Default Applications", k, v)
        elif cp.has_option("Default Applications", k):
            cp.remove_option("Default Applications", k)
    mime_path.parent.mkdir(parents=True, exist_ok=True)
    with mime_path.open("w", encoding="utf-8") as fh:
        cp.write(fh, space_around_delimiters=False)


def _read_mime_default(mime_path: Path, mime_type: str) -> str:
    if not mime_path.is_file():
        return ""
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    cp.optionxform = str  # type: ignore[assignment]
    try:
        cp.read(mime_path, encoding="utf-8")
        if cp.has_option("Default Applications", mime_type):
            return cp.get("Default Applications", mime_type).strip()
    except configparser.Error:
        pass
    return ""


def _remove_user_hidden_override(desktop_id: str) -> None:
    target = get_xdg_data_home() / "applications" / desktop_id
    if target.is_file():
        try:
            txt = target.read_text(encoding="utf-8", errors="ignore")
            if "Hidden=true" in txt:
                target.unlink()
        except OSError:
            pass


class CoreAppReplacer:
    """Maintains native GTK4 Files (Nautilus), Terminal (Ptyxis), and Text Editor defaults."""

    def __init__(self, gsettings_ctl: GSettingsController) -> None:
        self._gs = gsettings_ctl

    @staticmethod
    def is_nautilus_installed() -> bool:
        return bool(shutil.which("nautilus") or Path("/usr/share/applications/org.gnome.Nautilus.desktop").is_file())

    @staticmethod
    def is_ptyxis_installed() -> bool:
        return bool(shutil.which("ptyxis") or _find_desktop_file("org.gnome.Ptyxis.desktop") is not None)

    @staticmethod
    def is_text_editor_installed() -> bool:
        return bool(shutil.which("gnome-text-editor") or _find_desktop_file("org.gnome.TextEditor.desktop") is not None)

    def get_summary(self) -> CoreAppsSummary:
        mime_file = get_xdg_config_home() / "mimeapps.list"
        dir_handler = _read_mime_default(mime_file, "inode/directory")
        term_exec = (
            self._gs.get_string(SCHEMA_DEFAULT_TERMINAL, "exec")
            if self._gs.has_schema(SCHEMA_DEFAULT_TERMINAL, "exec")
            else "ptyxis"
        )
        naut_hidden = _is_desktop_hidden_for_user("org.gnome.Nautilus.desktop")
        ptyx_hidden = _is_desktop_hidden_for_user("org.gnome.Ptyxis.desktop")

        return CoreAppsSummary(
            apps=(
                CoreAppStatus(
                    role="File Manager",
                    replacement_name="Files",
                    replacement_desktop="org.gnome.Nautilus.desktop",
                    installed=self.is_nautilus_installed(),
                    is_default=(not naut_hidden) and dir_handler in ("", "org.gnome.Nautilus.desktop"),
                    legacy_hidden=naut_hidden,
                ),
                CoreAppStatus(
                    role="Terminal",
                    replacement_name="Terminal",
                    replacement_desktop="org.gnome.Ptyxis.desktop",
                    installed=self.is_ptyxis_installed(),
                    is_default=(not ptyx_hidden) and term_exec in ("", "ptyxis", "x-terminal-emulator"),
                    legacy_hidden=ptyx_hidden,
                ),
                CoreAppStatus(
                    role="Notes",
                    replacement_name="Text Editor",
                    replacement_desktop="org.gnome.TextEditor.desktop",
                    installed=self.is_text_editor_installed(),
                    is_default=True,
                    legacy_hidden=False,
                ),
            )
        )

    def restore_user_app_defaults(self) -> list[str]:
        """Remove Beaver Notes/Mako/Ghostty overrides and restore native Files, Ptyxis, and Text Editor."""
        actions: list[str] = []
        mime_file = get_xdg_config_home() / "mimeapps.list"
        _update_mimeapps_file(
            mime_file,
            {
                "inode/directory": "org.gnome.Nautilus.desktop",
                "text/markdown": "",
                "x-scheme-handler/beaver": "",
            },
        )
        _remove_user_hidden_override("org.gnome.Nautilus.desktop")
        _remove_user_hidden_override("nautilus-autorun-software.desktop")
        _remove_user_hidden_override("org.gnome.Ptyxis.desktop")

        for fname in ("xdg-terminals.list", "ubuntu-xdg-terminals.list"):
            p = get_xdg_config_home() / fname
            if p.is_file():
                p.unlink(missing_ok=True)

        ghostty_cfg = get_xdg_config_home() / "ghostty" / "config"
        if ghostty_cfg.is_file():
            try:
                gtxt = ghostty_cfg.read_text(encoding="utf-8", errors="ignore")
                if "BEGIN UBAC GHOSTTY TAHOE" in gtxt:
                    ghostty_cfg.unlink(missing_ok=True)
            except OSError:
                pass

        if self._gs.has_schema(SCHEMA_DEFAULT_TERMINAL, "exec"):
            self._gs.set_string(SCHEMA_DEFAULT_TERMINAL, "exec", "ptyxis", strict=False)
            self._gs.set_string(SCHEMA_DEFAULT_TERMINAL, "exec-arg", "--", strict=False)

        if self._gs.has_schema(SCHEMA_SHELL, "favorite-apps"):
            favs = list(self._gs.get_strv(SCHEMA_SHELL, "favorite-apps"))
            restored: list[str] = []
            for item in favs:
                if item == "org.gnome.Nautilus.Devel.desktop":
                    cand = "org.gnome.Nautilus.desktop"
                elif item == "com.mitchellh.ghostty.desktop":
                    cand = "org.gnome.Ptyxis.desktop"
                elif item in ("beaver-notes.desktop", "com.beavernotes.beavernotes.desktop"):
                    continue
                else:
                    cand = item
                if cand not in restored:
                    restored.append(cand)
            if "org.gnome.TextEditor.desktop" not in restored and self.is_text_editor_installed():
                restored.append("org.gnome.TextEditor.desktop")
            if restored != favs:
                self._gs.set_strv(SCHEMA_SHELL, "favorite-apps", restored, strict=False)
                actions.append("Restored native Files, Terminal, and Text Editor dock pins")

        actions.append("Restored native GNOME Files, Terminal, and Text Editor defaults")
        return actions

    def apply_user_app_defaults(self) -> list[str]:
        """Ensure native GTK4 Files, Ptyxis Terminal, and Text Editor stay clean without Beaver/Mako/Ghostty."""
        return self.restore_user_app_defaults()
