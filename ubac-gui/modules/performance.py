"""Performance profiles (Balanced, Performance, Minimal) and individually
reversible performance journal for Ubac.

Extension-specific settings live in the dedicated Extensions module; this module
controls strictly Ubac's hardware experience profile and GNOME animation/window
layout settings.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any
import uuid

from prefs import PreferencesStore, get_ubac_data_dir
from modules.desktop_skin import DesktopSkinManager
from system.dbus_theme import GnomeShellDBusClient
from system.dconf_backup import DconfController
from system.gsettings_ctl import (
    SCHEMA_INTERFACE,
    SCHEMA_WM_PREFS,
    GSettingsController,
)

if TYPE_CHECKING:
    from modules.theme_engine import ThemeEngine


@dataclass(frozen=True)
class ProfileDefinition:
    slug: str
    title: str
    subtitle: str
    enable_animations: bool | None  # None == leave untouched (Minimal)
    disable_heavy_ubac_extensions: bool
    touch_shell_extensions: bool
    touch_window_buttons: bool


PROFILES: dict[str, ProfileDefinition] = {
    "balanced": ProfileDefinition(
        slug="balanced",
        title="Balanced",
        subtitle="Full macOS look with smooth animations, blur, and dock effects.",
        enable_animations=True,
        disable_heavy_ubac_extensions=False,
        touch_shell_extensions=True,
        touch_window_buttons=True,
    ),
    "performance": ProfileDefinition(
        slug="performance",
        title="Performance",
        subtitle="Turns off animations and heavy blur for faster response on integrated graphics.",
        enable_animations=False,
        disable_heavy_ubac_extensions=True,
        touch_shell_extensions=True,
        touch_window_buttons=True,
    ),
    "minimal": ProfileDefinition(
        slug="minimal",
        title="Minimal",
        subtitle="Theme and icons only. Keeps your current extensions, animations, and dock.",
        enable_animations=None,
        disable_heavy_ubac_extensions=False,
        touch_shell_extensions=False,
        touch_window_buttons=False,
    ),
}


@dataclass
class PerformanceJournalEntry:
    entry_id: str
    timestamp: str
    action_type: str  # "animations" | "extension_toggle" | "button_layout"
    target: str
    label: str
    previous_value: Any
    new_value: Any
    reverted: bool = False


@dataclass
class ProfileApplyReport:
    profile: str
    actions_applied: list[str]
    journal_ids: list[str]
    warnings: list[str]


class PerformanceManager:
    """Applies Ubac performance profiles and logs individually reversible actions."""

    def __init__(
        self,
        gsettings_ctl: GSettingsController,
        dconf_ctl: DconfController,
        dbus_client: GnomeShellDBusClient,
        prefs_store: PreferencesStore,
    ) -> None:
        self._gs = gsettings_ctl
        self._dconf = dconf_ctl
        self._dbus = dbus_client
        self._prefs_store = prefs_store

    @property
    def journal_path(self) -> Path:
        return get_ubac_data_dir() / "performance-journal.json"

    def list_journal(self) -> list[PerformanceJournalEntry]:
        p = self.journal_path
        if not p.is_file():
            return []
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            entries = [PerformanceJournalEntry(**item) for item in raw]
            entries.sort(key=lambda e: e.timestamp, reverse=True)
            return entries
        except (OSError, json.JSONDecodeError, TypeError):
            return []

    def _save_journal(self, entries: list[PerformanceJournalEntry]) -> None:
        p = self.journal_path
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        trimmed = sorted(entries, key=lambda e: e.timestamp, reverse=True)[:100]
        tmp.write_text(
            json.dumps([asdict(e) for e in trimmed], indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp, p)

    def _record_entry(
        self,
        action_type: str,
        target: str,
        label: str,
        previous_value: Any,
        new_value: Any,
    ) -> PerformanceJournalEntry:
        entry = PerformanceJournalEntry(
            entry_id=uuid.uuid4().hex[:10],
            timestamp=datetime.now(timezone.utc).isoformat(),
            action_type=action_type,
            target=target,
            label=label,
            previous_value=previous_value,
            new_value=new_value,
            reverted=False,
        )
        entries = self.list_journal()
        entries.insert(0, entry)
        self._save_journal(entries)
        return entry

    def get_animations_enabled(self) -> bool:
        return self._gs.get_boolean(SCHEMA_INTERFACE, "enable-animations", True)

    def set_animations_enabled(self, enabled: bool) -> PerformanceJournalEntry:
        prev = self.get_animations_enabled()
        wr = self._gs.set_boolean(SCHEMA_INTERFACE, "enable-animations", bool(enabled))
        state_word = "Enabled" if wr.actual else "Disabled"
        if prev != bool(wr.actual):
            return self._record_entry(
                action_type="animations",
                target=f"{SCHEMA_INTERFACE}:enable-animations",
                label=f"{state_word} desktop animations",
                previous_value=prev,
                new_value=bool(wr.actual),
            )
        return PerformanceJournalEntry(
            entry_id=uuid.uuid4().hex[:10],
            timestamp=datetime.now(timezone.utc).isoformat(),
            action_type="animations",
            target=f"{SCHEMA_INTERFACE}:enable-animations",
            label=f"{state_word} desktop animations",
            previous_value=prev,
            new_value=bool(wr.actual),
            reverted=True,
        )

    def undo_journal_entry(self, entry_id: str, theme_engine: ThemeEngine | None = None) -> bool:
        """Individually roll back a single performance mutation."""
        entries = self.list_journal()
        target_entry = next((e for e in entries if e.entry_id == entry_id), None)
        if target_entry is None or target_entry.reverted:
            return False

        atype = target_entry.action_type
        prev = target_entry.previous_value
        if atype == "animations":
            self._gs.set_boolean(SCHEMA_INTERFACE, "enable-animations", bool(prev))
        elif atype in ("extension_toggle", "disable_extension"):
            if bool(prev):
                self._dbus.enable_extension(target_entry.target, self._gs)
            else:
                self._dbus.disable_extension(target_entry.target, self._gs)
        elif atype == "button_layout":
            if isinstance(prev, str) and self._gs.has_schema(SCHEMA_WM_PREFS, "button-layout"):
                self._gs.set_string(SCHEMA_WM_PREFS, "button-layout", prev)
        else:
            return False

        target_entry.reverted = True
        self._save_journal(entries)
        return True

    def apply_profile(
        self,
        profile_slug: str,
        theme_engine: ThemeEngine | None = None,
        apply_recommended_theme: bool = True,
    ) -> ProfileApplyReport:
        if profile_slug not in PROFILES:
            raise ValueError(f"Unknown performance profile: {profile_slug}")
        prof = PROFILES[profile_slug]

        actions: list[str] = []
        journal_ids: list[str] = []
        warnings: list[str] = []

        # 1. Animations (untouched on Minimal)
        if prof.enable_animations is not None:
            current_anim = self.get_animations_enabled()
            entry = self.set_animations_enabled(prof.enable_animations)
            if current_anim != bool(prof.enable_animations):
                journal_ids.append(entry.entry_id)
                actions.append(entry.label)

        # 2. Window control button layout on right side always (untouched on Minimal)
        if prof.touch_window_buttons and self._gs.has_schema(SCHEMA_WM_PREFS, "button-layout"):
            prev_layout = self._gs.get_string(SCHEMA_WM_PREFS, "button-layout")
            mac_layout = ":minimize,maximize,close"
            if prev_layout != mac_layout:
                wr = self._gs.set_string(SCHEMA_WM_PREFS, "button-layout", mac_layout)
                entry = self._record_entry(
                    action_type="button_layout",
                    target=f"{SCHEMA_WM_PREFS}:button-layout",
                    label="Set window button order (:minimize,maximize,close)",
                    previous_value=prev_layout,
                    new_value=mac_layout,
                )
                journal_ids.append(entry.entry_id)
                actions.append(entry.label)
                if not wr.matched:
                    warnings.append(wr.warning)

        # 3. Disable/enable GPU-heavy Ubac extensions based on Performance vs Balanced
        if prof.touch_shell_extensions:
            skin = DesktopSkinManager(self._gs)
            scheme = self._gs.get_string(SCHEMA_INTERFACE, "color-scheme", "prefer-dark")
            skin.configure_dock(
                is_dark=(scheme == "prefer-dark"),
                enable_blur=(not prof.disable_heavy_ubac_extensions),
            )
            skin.configure_blur_my_shell(
                enable_blur=(not prof.disable_heavy_ubac_extensions),
                is_dark=(scheme == "prefer-dark"),
            )
            for ext_uuid, label in (
                ("blur-my-shell@aunetx", "Blur my Shell"),
                ("ripple@nick-redwill", "Ripple"),
            ):
                if prof.disable_heavy_ubac_extensions:
                    self._dbus.disable_extension(ext_uuid, self._gs)
                    entry = self._record_entry(
                        action_type="extension_toggle",
                        target=ext_uuid,
                        label=f"Disabled '{label}' for Performance profile",
                        previous_value=True,
                        new_value=False,
                    )
                    journal_ids.append(entry.entry_id)
                    actions.append(entry.label)

        # 4. Ensure Ubac Theme is active on Balanced/Performance
        if apply_recommended_theme and theme_engine is not None and prof.touch_shell_extensions:
            cur_gtk = self._gs.get_string(SCHEMA_INTERFACE, "gtk-theme")
            if cur_gtk != "Ubac":
                theme_engine.apply_theme("Ubac", create_snapshot=False)
                actions.append("Applied canonical Ubac theme")

        prefs = self._prefs_store.load()
        prefs.active_profile_hint = profile_slug
        self._prefs_store.save(prefs)

        return ProfileApplyReport(
            profile=profile_slug,
            actions_applied=actions,
            journal_ids=journal_ids,
            warnings=warnings,
        )
