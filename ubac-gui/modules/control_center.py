"""Control Center customization manager for Ubac.

Reads and writes directly to the authoritative GNOME extension schema
`org.gnome.shell.extensions.ubac-control-center` so changes made in Ubac ->
Appearance apply immediately to GNOME Shell's native Quick Settings Control Center.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

from modules.backup import BackupManager, RestorePoint  # noqa: E402
from system.gsettings_ctl import GSettingsController, WriteResult  # noqa: E402

SCHEMA_UBAC_CC = "org.gnome.shell.extensions.ubac-control-center"

PINNED_SYSTEM_IDS: frozenset[str] = frozenset({"system", "background-apps"})

DEFAULT_LAYOUT_ORDER: tuple[str, ...] = (
    "system",
    "volume-output",
    "volume-input",
    "brightness",
    "network-wired",
    "network-wifi",
    "bluetooth",
    "network-bt",
    "network-modem",
    "network-vpn",
    "do-not-disturb",
    "power-profiles",
    "night-light",
    "dark-mode",
    "rfkill",
    "backlight",
    "auto-rotate",
    "ubac-caffeine",
    "ubac-media",
    "ubac-accent-bar",
    "ubac-stats",
    "ubac-capture",
    "background-apps",
)

DEFAULT_WIDE_ITEMS: tuple[str, ...] = (
    "ubac-media",
    "ubac-accent-bar",
    "ubac-stats",
    "ubac-capture",
)

DEFAULT_ENABLED_MODULES: tuple[str, ...] = (
    "ubac-media",
    "ubac-caffeine",
    "ubac-accent-bar",
)


@dataclass(frozen=True)
class ControlCatalogEntry:
    id: str
    title: str
    subtitle: str
    icon_name: str
    source: str  # "native" | "module" | "preset" | "custom"
    category: str
    default_wide: bool = False
    resizable: bool = True
    command: str = ""
    kind: str = "toggle"  # "toggle" | "widget" | "shortcut" | "app" | "action"


NATIVE_CONTROL_CATALOG: tuple[ControlCatalogEntry, ...] = (
    ControlCatalogEntry("volume-output", "Sound Output", "System Volume Slider", "audio-volume-high-symbolic", "native", "Audio & Display", default_wide=True, resizable=False, kind="widget"),
    ControlCatalogEntry("volume-input", "Microphone", "Input Gain Slider", "audio-input-microphone-symbolic", "native", "Audio & Display", default_wide=True, resizable=False, kind="widget"),
    ControlCatalogEntry("brightness", "Brightness", "Display Brightness Slider", "display-brightness-symbolic", "native", "Audio & Display", default_wide=True, resizable=False, kind="widget"),
    ControlCatalogEntry("network-wifi", "Wi-Fi", "Wireless Network", "network-wireless-signal-excellent-symbolic", "native", "Connectivity", default_wide=False, resizable=True),
    ControlCatalogEntry("network-wired", "Ethernet", "Wired Network", "network-wired-symbolic", "native", "Connectivity", default_wide=False, resizable=True),
    ControlCatalogEntry("bluetooth", "Bluetooth", "Wireless Devices", "bluetooth-active-symbolic", "native", "Connectivity", default_wide=False, resizable=True),
    ControlCatalogEntry("network-bt", "Tethering", "Bluetooth PAN", "network-cellular-connected-symbolic", "native", "Connectivity", default_wide=False, resizable=True),
    ControlCatalogEntry("network-modem", "Cellular", "Mobile Data", "network-cellular-signal-excellent-symbolic", "native", "Connectivity", default_wide=False, resizable=True),
    ControlCatalogEntry("network-vpn", "VPN", "Private Tunnel", "network-vpn-symbolic", "native", "Connectivity", default_wide=False, resizable=True),
    ControlCatalogEntry("do-not-disturb", "Focus", "Do Not Disturb", "ubac-sf-moon-fill-symbolic", "native", "Focus & Mode", default_wide=False, resizable=True),
    ControlCatalogEntry("power-profiles", "Power Mode", "Performance & Battery", "power-profile-balanced-symbolic", "native", "Focus & Mode", default_wide=False, resizable=True),
    ControlCatalogEntry("night-light", "Night Light", "Warm Display Tint", "night-light-symbolic", "native", "Audio & Display", default_wide=False, resizable=True),
    ControlCatalogEntry("dark-mode", "Dark Style", "Light / Dark Theme", "dark-mode-symbolic", "native", "Focus & Mode", default_wide=False, resizable=True),
    ControlCatalogEntry("rfkill", "Airplane Mode", "Disable Radios", "airplane-mode-symbolic", "native", "Connectivity", default_wide=False, resizable=True),
    ControlCatalogEntry("backlight", "Keyboard Light", "Key Backlight Level", "keyboard-brightness-symbolic", "native", "Audio & Display", default_wide=False, resizable=True),
    ControlCatalogEntry("auto-rotate", "Auto-Rotate", "Orientation Lock", "rotation-allowed-symbolic", "native", "Audio & Display", default_wide=False, resizable=True),
)

UBAC_MODULE_CATALOG: tuple[ControlCatalogEntry, ...] = (
    ControlCatalogEntry("ubac-media", "Now Playing", "Media & track playback", "audio-x-generic-symbolic", "module", "Ubac Widgets", default_wide=True, resizable=True, kind="widget"),
    ControlCatalogEntry("ubac-caffeine", "Keep Awake", "Prevent screen sleep", "ubac-cc-coffee-symbolic", "module", "Ubac Widgets", default_wide=False, resizable=True),
    ControlCatalogEntry("ubac-accent-bar", "Accent Tint", "Live accent swatches", "color-select-symbolic", "module", "Ubac Widgets", default_wide=True, resizable=False, kind="widget"),
    ControlCatalogEntry("ubac-stats", "System Telemetry", "Live CPU & memory", "utilities-system-monitor-symbolic", "module", "Ubac Widgets", default_wide=True, resizable=False, kind="widget"),
    ControlCatalogEntry("ubac-capture", "Quick Tools", "Screenshot, Display, Ubac", "camera-photo-symbolic", "module", "Ubac Widgets", default_wide=True, resizable=False, kind="widget"),
)

PRESET_SHORTCUT_ACTIONS: tuple[ControlCatalogEntry, ...] = (
    ControlCatalogEntry("custom:screenshot", "Screenshot", "Shortcut · Capture screen", "camera-photo-symbolic", "preset", "Shortcuts & Actions", default_wide=False, resizable=True, command="action:screenshot", kind="shortcut"),
    ControlCatalogEntry("custom:lock", "Lock Screen", "Shortcut · Lock session", "changes-prevent-symbolic", "preset", "Shortcuts & Actions", default_wide=False, resizable=True, command="action:lock-screen", kind="shortcut"),
    ControlCatalogEntry("custom:overview", "Mission Control", "Shortcut · Windows overview", "view-grid-symbolic", "preset", "Shortcuts & Actions", default_wide=False, resizable=True, command="action:overview", kind="shortcut"),
    ControlCatalogEntry("custom:terminal", "Terminal", "App Action · Open Ptyxis", "utilities-terminal-symbolic", "preset", "App Actions", default_wide=False, resizable=True, command="org.gnome.Ptyxis.desktop", kind="app"),
    ControlCatalogEntry("custom:files", "Files", "App Action · Open Home", "system-file-manager-symbolic", "preset", "App Actions", default_wide=False, resizable=True, command="org.gnome.Nautilus.desktop", kind="app"),
    ControlCatalogEntry("custom:activity", "Activity Monitor", "App Action · Live processes", "utilities-system-monitor-symbolic", "preset", "App Actions", default_wide=False, resizable=True, command="org.gnome.SystemMonitor.desktop", kind="app"),
    ControlCatalogEntry("custom:displays", "Displays", "Action · Display settings", "preferences-desktop-display-symbolic", "preset", "App Actions", default_wide=False, resizable=True, command="gnome-display-panel.desktop", kind="action"),
    ControlCatalogEntry("custom:sound", "Sound", "Action · Audio settings", "audio-speakers-symbolic", "preset", "App Actions", default_wide=False, resizable=True, command="gnome-sound-panel.desktop", kind="action"),
)

CUSTOM_ICON_CHOICES: tuple[tuple[str, str], ...] = (
    ("camera-photo-symbolic", "Camera"),
    ("changes-prevent-symbolic", "Lock"),
    ("utilities-terminal-symbolic", "Terminal"),
    ("system-file-manager-symbolic", "Files"),
    ("utilities-system-monitor-symbolic", "Activity"),
    ("preferences-desktop-display-symbolic", "Display"),
    ("audio-speakers-symbolic", "Audio"),
    ("view-grid-symbolic", "Grid"),
    ("preferences-system-symbolic", "Settings"),
    ("starred-symbolic", "Star"),
    ("applications-system-symbolic", "Action"),
    ("color-select-symbolic", "Palette"),
)

CONTROL_CENTER_BEHAVIOR_SWITCHES: tuple[tuple[str, str, str], ...] = (
    (
        "focus-tint",
        "Focus Mode Styling",
        "Style Do Not Disturb with a Focus card and unified SF moon icon",
    ),
    (
        "smooth-animations",
        "Liquid Glass Animations",
        "Animate Control Center entrance, Focus feedback, and telemetry bars",
    ),
    (
        "backdrop-dim",
        "Backdrop Depth Scrim",
        "Softly dim the desktop behind Control Center in Light and Dark mode",
    ),
    (
        "sync-ubac-icons-on-dark-mode",
        "Sync Ubac Icons with Dark Style",
        "Automatically switch between Dark and Light Ubac icons when toggling Dark Style",
    ),
    (
        "use-symbolic-settings-icon",
        "Symbolic Settings Icon",
        "Render the top-bar Settings button using the crisp SF symbolic gear",
    ),
)

_NATIVE_BY_ID: dict[str, ControlCatalogEntry] = {c.id: c for c in NATIVE_CONTROL_CATALOG}
_MODULE_BY_ID: dict[str, ControlCatalogEntry] = {c.id: c for c in UBAC_MODULE_CATALOG}
_PRESET_BY_ID: dict[str, ControlCatalogEntry] = {c.id: c for c in PRESET_SHORTCUT_ACTIONS}
_NON_RESIZABLE_IDS: frozenset[str] = frozenset(
    {c.id for c in (*NATIVE_CONTROL_CATALOG, *UBAC_MODULE_CATALOG) if not c.resizable}
)


def parse_custom_controls_json(raw: str) -> list[dict[str, Any]]:
    """Parse JSON array stored in `custom-tabs` cleanly and safely."""
    try:
        parsed = json.loads(raw or "[]")
    except (ValueError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in parsed:
        if not isinstance(item, dict):
            continue
        cid = re.sub(r"[^a-zA-Z0-9_-]", "", str(item.get("id", ""))).strip()
        title = str(item.get("title", "")).strip()[:32]
        if not cid or not title or cid in seen:
            continue
        seen.add(cid)
        out.append(
            {
                "id": cid,
                "title": title,
                "subtitle": str(item.get("subtitle", "Shortcut")).strip()[:40] or "Shortcut",
                "icon": str(item.get("icon", "applications-system-symbolic")).strip() or "applications-system-symbolic",
                "command": str(item.get("command", "")).strip(),
                "kind": str(item.get("kind", "action")).strip() or "action",
                "wide": bool(item.get("wide", False)),
            }
        )
    return out


def slugify_control_id(title: str, existing_ids: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "control"
    base = base[:24]
    cand = base
    n = 2
    while cand in existing_ids:
        cand = f"{base}-{n}"
        n += 1
    return cand


@dataclass
class ControlItemView:
    id: str
    title: str
    subtitle: str
    icon_name: str
    source: str
    category: str
    wide: bool
    resizable: bool
    active: bool
    command: str = ""
    kind: str = "toggle"


@dataclass
class ControlCenterDraft:
    """Mutable working state for the Ubac Appearance -> Control Center editor."""

    order: list[str] = field(default_factory=lambda: [x for x in DEFAULT_LAYOUT_ORDER if x not in PINNED_SYSTEM_IDS])
    hidden: list[str] = field(default_factory=list)
    wide: list[str] = field(default_factory=lambda: list(DEFAULT_WIDE_ITEMS))
    enabled_modules: list[str] = field(default_factory=lambda: list(DEFAULT_ENABLED_MODULES))
    custom_controls: list[dict[str, Any]] = field(default_factory=list)

    def copy(self) -> ControlCenterDraft:
        return ControlCenterDraft(
            order=list(self.order),
            hidden=list(self.hidden),
            wide=list(self.wide),
            enabled_modules=list(self.enabled_modules),
            custom_controls=[dict(c) for c in self.custom_controls],
        )

    def _custom_map(self) -> dict[str, dict[str, Any]]:
        return {f"custom:{c['id']}": c for c in self.custom_controls}

    def is_wide(self, control_id: str) -> bool:
        if control_id in _NON_RESIZABLE_IDS:
            return True
        if control_id in self.wide:
            return True
        custom = self._custom_map().get(control_id)
        if custom is not None:
            return bool(custom.get("wide", False))
        return False

    def active_controls(self) -> list[ControlItemView]:
        """Return ordered controls that currently appear in the GNOME Control Center."""
        hidden_set = set(self.hidden)
        enabled_mods = set(self.enabled_modules)
        custom_map = self._custom_map()
        seen: set[str] = set()
        ordered_ids: list[str] = []

        for cid in self.order:
            if cid in PINNED_SYSTEM_IDS or cid in seen:
                continue
            if cid in _NATIVE_BY_ID and cid not in hidden_set:
                ordered_ids.append(cid)
                seen.add(cid)
            elif cid in _MODULE_BY_ID and cid in enabled_mods and cid not in hidden_set:
                ordered_ids.append(cid)
                seen.add(cid)
            elif cid in custom_map and cid not in hidden_set:
                ordered_ids.append(cid)
                seen.add(cid)

        # Include enabled modules or custom controls missing from `order`
        for cid in self.enabled_modules:
            if cid in _MODULE_BY_ID and cid not in seen and cid not in hidden_set:
                ordered_ids.append(cid)
                seen.add(cid)
        for cid in custom_map:
            if cid not in seen and cid not in hidden_set:
                ordered_ids.append(cid)
                seen.add(cid)
        for spec in NATIVE_CONTROL_CATALOG:
            if spec.id not in seen and spec.id not in hidden_set:
                ordered_ids.append(spec.id)
                seen.add(spec.id)

        result: list[ControlItemView] = []
        for cid in ordered_ids:
            if cid in _NATIVE_BY_ID:
                s = _NATIVE_BY_ID[cid]
                result.append(
                    ControlItemView(
                        id=cid,
                        title=s.title,
                        subtitle=s.subtitle,
                        icon_name=s.icon_name,
                        source=s.source,
                        category=s.category,
                        wide=self.is_wide(cid),
                        resizable=s.resizable,
                        active=True,
                        kind=s.kind,
                    )
                )
            elif cid in _MODULE_BY_ID:
                s = _MODULE_BY_ID[cid]
                result.append(
                    ControlItemView(
                        id=cid,
                        title=s.title,
                        subtitle=s.subtitle,
                        icon_name=s.icon_name,
                        source=s.source,
                        category=s.category,
                        wide=self.is_wide(cid),
                        resizable=s.resizable,
                        active=True,
                        kind=s.kind,
                    )
                )
            elif cid in custom_map:
                c = custom_map[cid]
                result.append(
                    ControlItemView(
                        id=cid,
                        title=c["title"],
                        subtitle=c["subtitle"],
                        icon_name=c["icon"],
                        source="custom",
                        category="Shortcuts & App Actions",
                        wide=self.is_wide(cid),
                        resizable=True,
                        active=True,
                        command=c.get("command", ""),
                        kind=c.get("kind", "action"),
                    )
                )
        return result

    def available_controls(self) -> list[ControlItemView]:
        """Return hidden system controls, inactive Ubac widgets, and unused preset shortcuts/actions."""
        active_ids = {c.id for c in self.active_controls()}
        active_commands = {c.command for c in self.active_controls() if c.command}
        out: list[ControlItemView] = []

        for spec in UBAC_MODULE_CATALOG:
            if spec.id not in active_ids:
                out.append(
                    ControlItemView(
                        id=spec.id,
                        title=spec.title,
                        subtitle=spec.subtitle,
                        icon_name=spec.icon_name,
                        source=spec.source,
                        category=spec.category,
                        wide=spec.default_wide,
                        resizable=spec.resizable,
                        active=False,
                        kind=spec.kind,
                    )
                )

        for spec in NATIVE_CONTROL_CATALOG:
            if spec.id not in active_ids:
                out.append(
                    ControlItemView(
                        id=spec.id,
                        title=spec.title,
                        subtitle=spec.subtitle,
                        icon_name=spec.icon_name,
                        source=spec.source,
                        category=spec.category,
                        wide=spec.default_wide,
                        resizable=spec.resizable,
                        active=False,
                        kind=spec.kind,
                    )
                )

        for spec in PRESET_SHORTCUT_ACTIONS:
            if spec.id not in active_ids and spec.command not in active_commands:
                out.append(
                    ControlItemView(
                        id=spec.id,
                        title=spec.title,
                        subtitle=spec.subtitle,
                        icon_name=spec.icon_name,
                        source="preset",
                        category=spec.category,
                        wide=spec.default_wide,
                        resizable=spec.resizable,
                        active=False,
                        command=spec.command,
                        kind=spec.kind,
                    )
                )
        return out

    def move_control(self, source_id: str, target_id: str) -> bool:
        """Reorder `source_id` cleanly into `target_id`'s position so neighbors make space."""
        if not source_id or not target_id or source_id == target_id:
            return False
        active_ids = [c.id for c in self.active_controls()]
        if source_id not in active_ids or target_id not in active_ids:
            return False
        src_idx = active_ids.index(source_id)
        dst_idx = active_ids.index(target_id)
        active_ids.pop(src_idx)
        active_ids.insert(dst_idx, source_id)
        self.order = active_ids
        return True

    def move_step(self, control_id: str, delta: int) -> bool:
        active_ids = [c.id for c in self.active_controls()]
        if control_id not in active_ids:
            return False
        idx = active_ids.index(control_id)
        nxt = max(0, min(len(active_ids) - 1, idx + delta))
        if nxt == idx:
            return False
        return self.move_control(control_id, active_ids[nxt])

    def set_wide(self, control_id: str, wide: bool) -> bool:
        if control_id in _NON_RESIZABLE_IDS:
            return False
        if wide and control_id not in self.wide:
            self.wide.append(control_id)
        elif not wide and control_id in self.wide:
            self.wide = [w for w in self.wide if w != control_id]
        if control_id.startswith("custom:"):
            cid = control_id.removeprefix("custom:")
            for c in self.custom_controls:
                if c["id"] == cid:
                    c["wide"] = bool(wide)
        return True

    def toggle_width(self, control_id: str) -> bool:
        if control_id in _NON_RESIZABLE_IDS:
            return False
        return self.set_wide(control_id, not self.is_wide(control_id))

    def remove_to_available(self, control_id: str) -> bool:
        """Remove an active control back to the Available Controls gallery."""
        if control_id in _NATIVE_BY_ID:
            if control_id not in self.hidden:
                self.hidden.append(control_id)
            return True
        if control_id in _MODULE_BY_ID:
            self.enabled_modules = [m for m in self.enabled_modules if m != control_id]
            self.order = [o for o in self.order if o != control_id]
            return True
        if control_id.startswith("custom:"):
            raw_id = control_id.removeprefix("custom:")
            before = len(self.custom_controls)
            self.custom_controls = [c for c in self.custom_controls if c["id"] != raw_id]
            self.order = [o for o in self.order if o != control_id]
            self.wide = [w for w in self.wide if w != control_id]
            self.hidden = [h for h in self.hidden if h != control_id]
            return len(self.custom_controls) != before
        return False

    def add_from_available(self, item_or_id: ControlItemView | str, insert_before_id: str | None = None) -> str:
        """Activate a system control, Ubac widget, or preset shortcut/app action."""
        item = (
            item_or_id
            if isinstance(item_or_id, ControlItemView)
            else next((c for c in self.available_controls() if c.id == item_or_id), None)
        )
        if item is None:
            cid = str(item_or_id)
            if cid in _NATIVE_BY_ID:
                self.hidden = [h for h in self.hidden if h != cid]
                self._insert_into_order(cid, insert_before_id)
            return cid

        if item.source == "native":
            self.hidden = [h for h in self.hidden if h != item.id]
            self._insert_into_order(item.id, insert_before_id)
            return item.id

        if item.source == "module":
            self.hidden = [h for h in self.hidden if h != item.id]
            if item.id not in self.enabled_modules:
                self.enabled_modules.append(item.id)
            if item.wide and item.id not in self.wide:
                self.wide.append(item.id)
            self._insert_into_order(item.id, insert_before_id)
            return item.id

        # Preset or custom shortcut / app action
        raw_id = item.id.removeprefix("custom:")
        existing_raw = {c["id"] for c in self.custom_controls}
        if raw_id in existing_raw:
            raw_id = slugify_control_id(item.title, existing_raw)
        full_id = f"custom:{raw_id}"
        self.custom_controls.append(
            {
                "id": raw_id,
                "title": item.title[:32],
                "subtitle": item.subtitle[:40],
                "icon": item.icon_name or "applications-system-symbolic",
                "command": item.command,
                "kind": item.kind,
                "wide": bool(item.wide),
            }
        )
        if item.wide and full_id not in self.wide:
            self.wide.append(full_id)
        self._insert_into_order(full_id, insert_before_id)
        return full_id

    def add_custom_control(
        self,
        *,
        title: str,
        command: str,
        subtitle: str = "",
        icon_name: str = "applications-system-symbolic",
        kind: str = "shortcut",
        wide: bool = False,
    ) -> str:
        clean_title = title.strip()[:32] or "Custom Control"
        clean_cmd = command.strip()
        existing_raw = {c["id"] for c in self.custom_controls}
        raw_id = slugify_control_id(clean_title, existing_raw)
        full_id = f"custom:{raw_id}"
        default_sub = (
            "Shortcut"
            if kind == "shortcut"
            else ("App Action" if kind == "app" else "System Action")
        )
        self.custom_controls.append(
            {
                "id": raw_id,
                "title": clean_title,
                "subtitle": (subtitle.strip() or default_sub)[:40],
                "icon": icon_name.strip() or "applications-system-symbolic",
                "command": clean_cmd,
                "kind": kind,
                "wide": bool(wide),
            }
        )
        if wide and full_id not in self.wide:
            self.wide.append(full_id)
        self._insert_into_order(full_id, None)
        return full_id

    def _insert_into_order(self, cid: str, insert_before_id: str | None) -> None:
        if cid in self.order:
            if insert_before_id and insert_before_id in self.order and insert_before_id != cid:
                self.order = [o for o in self.order if o != cid]
                self.order.insert(self.order.index(insert_before_id), cid)
            return
        if insert_before_id and insert_before_id in self.order:
            self.order.insert(self.order.index(insert_before_id), cid)
        else:
            self.order.append(cid)

    def full_layout_order(self) -> list[str]:
        """Serialize complete GSettings `layout-order` preserving pinned system & background rows."""
        ordered = [c.id for c in self.active_controls()]
        for h in self.hidden:
            if h not in ordered and h not in PINNED_SYSTEM_IDS:
                ordered.append(h)
        return ["system", *ordered, "background-apps"]


class ControlCenterManager:
    """Authoritative GSettings manager for `org.gnome.shell.extensions.ubac-control-center`."""

    def __init__(self, gsettings_ctl: GSettingsController, backup_mgr: BackupManager) -> None:
        self._gs = gsettings_ctl
        self._backup = backup_mgr

    def is_available(self) -> bool:
        return self._gs.has_schema(SCHEMA_UBAC_CC)

    def load_draft(self) -> ControlCenterDraft:
        if not self.is_available():
            return ControlCenterDraft()
        raw_order = self._gs.get_strv(SCHEMA_UBAC_CC, "layout-order")
        editable_order = [x for x in raw_order if x not in PINNED_SYSTEM_IDS]
        if not editable_order:
            editable_order = [x for x in DEFAULT_LAYOUT_ORDER if x not in PINNED_SYSTEM_IDS]
        hidden = [x for x in self._gs.get_strv(SCHEMA_UBAC_CC, "hidden-items") if x not in PINNED_SYSTEM_IDS]
        wide = self._gs.get_strv(SCHEMA_UBAC_CC, "wide-items")
        modules = self._gs.get_strv(SCHEMA_UBAC_CC, "enabled-ubac-modules")
        custom_controls = parse_custom_controls_json(self._gs.get_string(SCHEMA_UBAC_CC, "custom-tabs", "[]"))
        return ControlCenterDraft(
            order=editable_order,
            hidden=hidden,
            wide=wide,
            enabled_modules=modules,
            custom_controls=custom_controls,
        )

    def save_draft(
        self,
        draft: ControlCenterDraft,
        create_snapshot: bool = False,
    ) -> tuple[list[WriteResult], RestorePoint | None]:
        rp: RestorePoint | None = None
        if create_snapshot:
            rp = self._backup.create_restore_point(label="Control Center Layout")
        writes = [
            self._gs.set_strv(SCHEMA_UBAC_CC, "layout-order", draft.full_layout_order()),
            self._gs.set_strv(SCHEMA_UBAC_CC, "hidden-items", list(dict.fromkeys(draft.hidden))),
            self._gs.set_strv(SCHEMA_UBAC_CC, "wide-items", list(dict.fromkeys(draft.wide))),
            self._gs.set_strv(SCHEMA_UBAC_CC, "enabled-ubac-modules", list(dict.fromkeys(draft.enabled_modules))),
            self._gs.set_string(SCHEMA_UBAC_CC, "custom-tabs", json.dumps(draft.custom_controls)),
        ]
        return writes, rp

    def reset_defaults(self) -> ControlCenterDraft:
        if self.is_available():
            for key in ("layout-order", "hidden-items", "wide-items", "enabled-ubac-modules", "custom-tabs"):
                self._gs.reset_key(SCHEMA_UBAC_CC, key)
        return self.load_draft()

    def get_behavior_switches(self) -> list[tuple[str, str, str, bool]]:
        out: list[tuple[str, str, str, bool]] = []
        for key, title, subtitle in CONTROL_CENTER_BEHAVIOR_SWITCHES:
            val = self._gs.get_boolean(SCHEMA_UBAC_CC, key, True) if self.is_available() else True
            out.append((key, title, subtitle, val))
        return out

    def set_behavior_switch(self, key: str, value: bool) -> WriteResult:
        return self._gs.set_boolean(SCHEMA_UBAC_CC, key, bool(value))

    def get_notification_layer_config(self) -> tuple[bool, str]:
        if not self.is_available():
            return True, "control-center"
        enabled = self._gs.get_boolean(SCHEMA_UBAC_CC, "notification-layer-enabled", True)
        anchor = self._gs.get_string(SCHEMA_UBAC_CC, "notification-layer-anchor", "control-center")
        if anchor not in ("control-center", "calendar"):
            anchor = "control-center"
        return enabled, anchor

    def set_notification_layer_enabled(self, enabled: bool) -> WriteResult:
        return self._gs.set_boolean(SCHEMA_UBAC_CC, "notification-layer-enabled", bool(enabled))

    def set_notification_layer_anchor(self, anchor: str) -> WriteResult:
        target = anchor if anchor in ("control-center", "calendar") else "control-center"
        return self._gs.set_string(SCHEMA_UBAC_CC, "notification-layer-anchor", target)

    @staticmethod
    def list_installable_apps() -> list[tuple[str, str, str]]:
        """Discover installed desktop applications selectable as Control Center app actions."""
        apps: list[tuple[str, str, str]] = []
        seen: set[str] = set()
        try:
            for app_info in Gio.AppInfo.get_all():
                if not app_info.should_show():
                    continue
                app_id = app_info.get_id() or ""
                name = (app_info.get_display_name() or app_info.get_name() or "").strip()
                if not app_id or not name or app_id in seen:
                    continue
                seen.add(app_id)
                icon_obj = app_info.get_icon()
                icon_name = "applications-system-symbolic"
                if isinstance(icon_obj, Gio.ThemedIcon):
                    names = icon_obj.get_names()
                    if names:
                        icon_name = names[0]
                apps.append((app_id, name, icon_name))
        except Exception:
            pass
        apps.sort(key=lambda t: t[1].lower())
        return apps
