"""Scoped dconf dump/load and diff engine for Ubac restore points."""

from __future__ import annotations

import configparser
from pathlib import Path
import shutil
import subprocess

from errors import BackupError

SCOPED_DCONF_TREES: dict[str, str] = {
    "/org/gnome/desktop/interface/": "dconf/interface.dconf",
    "/org/gnome/desktop/background/": "dconf/background.dconf",
    "/org/gnome/desktop/wm/preferences/": "dconf/wm_preferences.dconf",
    "/org/gnome/shell/": "dconf/shell.dconf",
}


class DconfController:
    """Thin, deterministic wrapper around dconf CLI for scoped subtrees."""

    def __init__(self, dconf_bin: str | None = None) -> None:
        self._dconf_bin = dconf_bin or shutil.which("dconf") or "/usr/bin/dconf"

    def is_available(self) -> bool:
        return Path(self._dconf_bin).is_file()

    def dump_tree(self, subpath: str) -> str:
        if not subpath.startswith("/") or not subpath.endswith("/"):
            raise BackupError(f"dconf dump path must start and end with '/': {subpath}")
        try:
            proc = subprocess.run(
                [self._dconf_bin, "dump", subpath],
                capture_output=True,
                text=True,
                check=True,
                timeout=8,
            )
            return proc.stdout
        except FileNotFoundError as exc:
            raise BackupError("dconf binary is not installed", str(exc)) from exc
        except subprocess.SubprocessError as exc:
            stderr = getattr(exc, "stderr", "") or str(exc)
            raise BackupError(f"dconf dump failed for {subpath}", stderr.strip()) from exc

    def load_tree(self, subpath: str, dump_content: str) -> None:
        if not subpath.startswith("/") or not subpath.endswith("/"):
            raise BackupError(f"dconf load path must start and end with '/': {subpath}")
        try:
            subprocess.run(
                [self._dconf_bin, "load", subpath],
                input=dump_content,
                capture_output=True,
                text=True,
                check=True,
                timeout=8,
            )
        except FileNotFoundError as exc:
            raise BackupError("dconf binary is not installed", str(exc)) from exc
        except subprocess.SubprocessError as exc:
            stderr = getattr(exc, "stderr", "") or str(exc)
            raise BackupError(f"dconf load failed for {subpath}", stderr.strip()) from exc

    def read_key(self, key_path: str) -> str:
        try:
            proc = subprocess.run(
                [self._dconf_bin, "read", key_path],
                capture_output=True,
                text=True,
                check=True,
                timeout=4,
            )
            val = proc.stdout.strip()
            if len(val) >= 2 and val[0] == "'" and val[-1] == "'":
                return val[1:-1]
            return val
        except subprocess.SubprocessError:
            return ""

    def write_string_key(self, key_path: str, value: str) -> None:
        gvariant = "'" + value.replace("'", "\\'") + "'"
        try:
            subprocess.run(
                [self._dconf_bin, "write", key_path, gvariant],
                capture_output=True,
                text=True,
                check=True,
                timeout=5,
            )
        except subprocess.SubprocessError as exc:
            stderr = getattr(exc, "stderr", "") or str(exc)
            raise BackupError(f"dconf write failed for {key_path}", stderr.strip()) from exc

    def dump_scoped_trees(self, snapshot_dir: Path) -> dict[str, str]:
        """Dump interface, background, and shell subtrees into snapshot_dir."""
        recorded: dict[str, str] = {}
        for tree_path, rel_file in SCOPED_DCONF_TREES.items():
            target = snapshot_dir / rel_file
            target.parent.mkdir(parents=True, exist_ok=True)
            text = self.dump_tree(tree_path)
            target.write_text(text, encoding="utf-8")
            recorded[tree_path] = rel_file
        return recorded

    def restore_scoped_trees(self, snapshot_dir: Path, dconf_dumps: dict[str, str]) -> None:
        """Load all recorded dconf dumps back into their scoped subtrees."""
        for tree_path, rel_file in dconf_dumps.items():
            dump_file = snapshot_dir / rel_file
            if not dump_file.is_file():
                raise BackupError(f"Missing dconf dump file in restore point: {rel_file}")
            content = dump_file.read_text(encoding="utf-8")
            self.load_tree(tree_path, content)

    @staticmethod
    def parse_dump(dump_text: str) -> dict[str, dict[str, str]]:
        parser = configparser.RawConfigParser(interpolation=None)
        parser.optionxform = str  # type: ignore[assignment]
        try:
            parser.read_string(dump_text)
        except configparser.Error:
            return {}
        return {sec: dict(parser.items(sec)) for sec in parser.sections()}

    @classmethod
    def diff_dumps(cls, tree_prefix: str, before_text: str, after_text: str) -> list[str]:
        before = cls.parse_dump(before_text)
        after = cls.parse_dump(after_text)
        diffs: list[str] = []
        sections = sorted(set(before) | set(after))
        for sec in sections:
            b_sec = before.get(sec, {})
            a_sec = after.get(sec, {})
            sub = "" if sec == "/" else sec.strip("/") + "/"
            for key in sorted(set(b_sec) | set(a_sec)):
                b_val = b_sec.get(key, "<default>")
                a_val = a_sec.get(key, "<default>")
                if b_val != a_val:
                    diffs.append(f"{tree_prefix}{sub}{key}: {b_val} -> {a_val}")
        return diffs
