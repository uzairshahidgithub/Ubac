"""Core macOS-style desktop application replacement manager for Ubuntu GNOME.

Replaces stock defaults cleanly with:
- Mako (`org.gnome.Nautilus.Devel`) for File Manager (Finder replacement)
- Ghostty (`com.mitchellh.ghostty`) for Terminal
- Beaver Notes (`beaver-notes`) for Notes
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
SCHEMA_MAKO_FLIER = "org.gnome.nautilus.flier"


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
    for d in (
        get_xdg_data_home() / "applications",
        Path("/usr/local/share/applications"),
    ):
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


def _write_user_hidden_override(desktop_id: str, display_name: str) -> None:
    target = get_xdg_data_home() / "applications" / desktop_id
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={display_name}\n"
        "Hidden=true\n"
        "NoDisplay=true\n",
        encoding="utf-8",
    )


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
    """Inspects, configures, and reverses Mako, Ghostty, and Beaver Notes defaults."""

    def __init__(self, gsettings_ctl: GSettingsController) -> None:
        self._gs = gsettings_ctl

    @staticmethod
    def is_mako_installed() -> bool:
        return bool(
            shutil.which("mako")
            or Path("/opt/mako/bin/nautilus").is_file()
            or _find_desktop_file("org.gnome.Nautilus.Devel.desktop") is not None
        )

    @staticmethod
    def is_ghostty_installed() -> bool:
        return bool(
            shutil.which("ghostty")
            or _find_desktop_file("com.mitchellh.ghostty.desktop") is not None
        )

    @staticmethod
    def is_beaver_installed() -> bool:
        return bool(
            shutil.which("beaver-notes")
            or Path("/opt/beaver-notes/bin/beaver-notes").is_file()
            or _find_desktop_file("beaver-notes.desktop") is not None
            or _find_desktop_file("com.beavernotes.beavernotes.desktop") is not None
        )

    def get_summary(self) -> CoreAppsSummary:
        mime_file = get_xdg_config_home() / "mimeapps.list"
        mako_inst = self.is_mako_installed()
        ghostty_inst = self.is_ghostty_installed()
        beaver_inst = self.is_beaver_installed()

        dir_handler = _read_mime_default(mime_file, "inode/directory")
        term_exec = (
            self._gs.get_string(SCHEMA_DEFAULT_TERMINAL, "exec")
            if self._gs.has_schema(SCHEMA_DEFAULT_TERMINAL, "exec")
            else ""
        )
        xdg_term = get_xdg_config_home() / "ubuntu-xdg-terminals.list"
        xdg_term_txt = xdg_term.read_text(encoding="utf-8", errors="ignore") if xdg_term.is_file() else ""
        md_handler = _read_mime_default(mime_file, "text/markdown")

        return CoreAppsSummary(
            apps=(
                CoreAppStatus(
                    role="File Manager",
                    replacement_name="Mako",
                    replacement_desktop="org.gnome.Nautilus.Devel.desktop",
                    installed=mako_inst,
                    is_default=dir_handler == "org.gnome.Nautilus.Devel.desktop",
                    legacy_hidden=_is_desktop_hidden_for_user("org.gnome.Nautilus.desktop"),
                ),
                CoreAppStatus(
                    role="Terminal",
                    replacement_name="Ghostty",
                    replacement_desktop="com.mitchellh.ghostty.desktop",
                    installed=ghostty_inst,
                    is_default=(term_exec == "ghostty") or ("com.mitchellh.ghostty.desktop" in xdg_term_txt),
                    legacy_hidden=_is_desktop_hidden_for_user("org.gnome.Ptyxis.desktop"),
                ),
                CoreAppStatus(
                    role="Notes",
                    replacement_name="Beaver Notes",
                    replacement_desktop="beaver-notes.desktop",
                    installed=beaver_inst,
                    is_default=md_handler in ("beaver-notes.desktop", "com.beavernotes.beavernotes.desktop"),
                    legacy_hidden=True,
                ),
            )
        )

    def apply_user_app_defaults(self) -> list[str]:
        """Configure XDG defaults, Dock favorites, and Mako/Ghostty settings cleanly."""
        actions: list[str] = []
        mime_file = get_xdg_config_home() / "mimeapps.list"
        mime_updates: dict[str, str] = {}

        if self.is_mako_installed():
            mime_updates["inode/directory"] = "org.gnome.Nautilus.Devel.desktop"
            _write_user_hidden_override("org.gnome.Nautilus.desktop", "Files")
            _write_user_hidden_override("nautilus-autorun-software.desktop", "Run Software")
            if self._gs.has_schema(SCHEMA_NAUTILUS_PREFS, "default-folder-viewer"):
                self._gs.set_string(SCHEMA_NAUTILUS_PREFS, "default-folder-viewer", "icon-view", strict=False)
            if self._gs.has_schema(SCHEMA_MAKO_FLIER, "inspector-open"):
                self._gs.set_boolean(SCHEMA_MAKO_FLIER, "inspector-open", False, strict=False)
            actions.append("Set Mako as default file manager")

        if self.is_ghostty_installed():
            if self._gs.has_schema(SCHEMA_DEFAULT_TERMINAL, "exec"):
                self._gs.set_string(SCHEMA_DEFAULT_TERMINAL, "exec", "ghostty", strict=False)
            if self._gs.has_schema(SCHEMA_DEFAULT_TERMINAL, "exec-arg"):
                self._gs.set_string(SCHEMA_DEFAULT_TERMINAL, "exec-arg", "-e", strict=False)
            for fname in ("xdg-terminals.list", "ubuntu-xdg-terminals.list"):
                p = get_xdg_config_home() / fname
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("com.mitchellh.ghostty.desktop\n", encoding="utf-8")
            _write_user_hidden_override("org.gnome.Ptyxis.desktop", "Terminal")
            actions.append("Set Ghostty as default terminal")

        if self.is_beaver_installed():
            beaver_desktop = (
                "beaver-notes.desktop"
                if _find_desktop_file("beaver-notes.desktop") is not None
                else "com.beavernotes.beavernotes.desktop"
            )
            mime_updates["text/markdown"] = beaver_desktop
            mime_updates["x-scheme-handler/beaver"] = beaver_desktop
            actions.append("Set Beaver Notes as default notes app")

        if mime_updates:
            _update_mimeapps_file(mime_file, mime_updates)

        # Replace legacy pinned dock favorites cleanly
        if self._gs.has_schema(SCHEMA_SHELL, "favorite-apps"):
            favs = list(self._gs.get_strv(SCHEMA_SHELL, "favorite-apps"))
            new_favs: list[str] = []
            for item in favs:
                if item == "org.gnome.Nautilus.desktop" and self.is_mako_installed():
                    cand = "org.gnome.Nautilus.Devel.desktop"
                elif item in ("org.gnome.Ptyxis.desktop", "org.gnome.Terminal.desktop") and self.is_ghostty_installed():
                    cand = "com.mitchellh.ghostty.desktop"
                else:
                    cand = item
                if cand not in new_favs:
                    new_favs.append(cand)
            if self.is_beaver_installed() and "beaver-notes.desktop" not in new_favs and "com.beavernotes.beavernotes.desktop" not in new_favs:
                new_favs.append(
                    "beaver-notes.desktop"
                    if _find_desktop_file("beaver-notes.desktop") is not None
                    else "com.beavernotes.beavernotes.desktop"
                )
            if new_favs != favs:
                self._gs.set_strv(SCHEMA_SHELL, "favorite-apps", new_favs, strict=False)
                actions.append("Updated pinned dock apps to Mako, Ghostty, and Beaver Notes")

        return actions

    def restore_user_app_defaults(self) -> list[str]:
        """Restore stock Ubuntu file manager, terminal, and favorite-apps cleanly."""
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

        if self._gs.has_schema(SCHEMA_DEFAULT_TERMINAL, "exec"):
            self._gs.set_string(SCHEMA_DEFAULT_TERMINAL, "exec", "ptyxis", strict=False)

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
            if restored != favs:
                self._gs.set_strv(SCHEMA_SHELL, "favorite-apps", restored, strict=False)
                actions.append("Restored stock dock application pins")
        actions.append("Restored stock Ubuntu file manager and terminal associations")
        return actions
