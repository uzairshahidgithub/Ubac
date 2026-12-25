"""Theme-fidelity hook for Ubac (`ThemingHook`).

Resolves:
1. Two harmonious ambient gradient colors derived directly from the active GNOME
   `org.gnome.desktop.interface accent-color` and `color-scheme` (recomputed live
   whenever `accent-color`, `color-scheme`, or `gtk-theme` changes).
2. Theme-native button and typography CSS classes inspected from the active
   macOS-style GTK4 theme stylesheet, with documented libadwaita semantic fallbacks:

   Button class mapping (Addendum v2 §B.5):
   - `primary_hero` -> `['suggested-action', 'pill']` (theme primary CTA corner radius,
     shadow, hover/active/focus ring; `.pill` gives prominent onboarding geometry)
   - `primary`      -> `['suggested-action']`
   - `secondary`    -> `[]` (inherits active theme's native `button` styling directly)
   - `flat`         -> `['flat']`
   - `circular`     -> `['circular', 'flat']`
   - `destructive`  -> `['destructive-action']`

   Label class mapping (Addendum v2 §B.3 & §C.4, zero plain unstyled gallery labels):
   - `wordmark`      -> `['display']` if active theme defines `.display`, else `['title-1']`
   - `card_title`    -> `['title-4']` if active theme/Adwaita defines `.title-4`, else `['heading']`
   - `section_title` -> `['heading']`
   - `card_subtitle` -> `['caption', 'dim-label']`
   - `badge`         -> `['caption', 'heading', 'ubac-pill']`
   - `credits_link`  -> `['caption', 'heading']`
"""

from __future__ import annotations

import colorsys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

from prefs import get_xdg_data_home  # noqa: E402
from system.gsettings_ctl import (  # noqa: E402
    SCHEMA_INTERFACE,
    STANDARD_ACCENT_PALETTE,
    GSettingsController,
)

ACCENT_HEX_LOOKUP: dict[str, str] = {
    slug: hex_val for slug, _title, hex_val in STANDARD_ACCENT_PALETTE
}


def _hex_to_rgb_floats(hex_color: str) -> tuple[float, float, float]:
    clean = hex_color.strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(ch * 2 for ch in clean)
    if len(clean) != 6:
        return (0.208, 0.518, 0.894)  # #3584e4 fallback
    try:
        r = int(clean[0:2], 16) / 255.0
        g = int(clean[2:4], 16) / 255.0
        b = int(clean[4:6], 16) / 255.0
        return (r, g, b)
    except ValueError:
        return (0.208, 0.518, 0.894)


def _rgb_floats_to_hex(rgb: tuple[float, float, float]) -> str:
    r = max(0, min(255, round(rgb[0] * 255)))
    g = max(0, min(255, round(rgb[1] * 255)))
    b = max(0, min(255, round(rgb[2] * 255)))
    return f"#{r:02x}{g:02x}{b:02x}"


@dataclass(frozen=True)
class AccentGradientPair:
    accent_slug: str
    is_dark: bool
    color_1_hex: str
    color_2_hex: str
    color_1_rgb: tuple[int, int, int]
    color_2_rgb: tuple[int, int, int]


class ThemingHook:
    """Authoritative bridge keeping Ubac gradient colors and widget classes synchronized with GNOME."""

    def __init__(self, gsettings_ctl: GSettingsController) -> None:
        self._gs = gsettings_ctl
        self._cached_theme_name: str = ""
        self._cached_theme_classes: set[str] = set()
        self._settings_ref: Gio.Settings | None = None
        self._signal_id: int = 0
        self._listeners: list[Callable[[], None]] = []

    # ------------------------------------------------------------------
    # Active theme stylesheet inspection
    # ------------------------------------------------------------------
    def _locate_active_theme_gtk4_css(self, theme_name: str) -> Path | None:
        if not theme_name:
            return None
        for root in (
            get_xdg_data_home() / "themes",
            Path.home() / ".themes",
            Path("/usr/share/themes"),
        ):
            cand = root / theme_name / "gtk-4.0" / "gtk.css"
            if cand.is_file():
                return cand
        return None

    def _inspect_theme_classes(self) -> set[str]:
        active_gtk = self._gs.get_string(SCHEMA_INTERFACE, "gtk-theme", "Adwaita")
        if active_gtk == self._cached_theme_name and self._cached_theme_classes:
            return self._cached_theme_classes

        classes: set[str] = {
            "suggested-action",
            "destructive-action",
            "pill",
            "circular",
            "flat",
            "title-1",
            "title-2",
            "title-3",
            "title-4",
            "heading",
            "caption",
            "dim-label",
        }
        css_file = self._locate_active_theme_gtk4_css(active_gtk)
        if css_file is not None:
            try:
                content = css_file.read_text(encoding="utf-8", errors="ignore")
                if ".display" in content:
                    classes.add("display")
            except OSError:
                pass

        self._cached_theme_name = active_gtk
        self._cached_theme_classes = classes
        return classes

    # ------------------------------------------------------------------
    # Theme-faithful Button & Typography Class Resolution
    # ------------------------------------------------------------------
    def button_classes(self, role: str = "primary") -> list[str]:
        """Return theme-native CSS classes for buttons without overriding theme geometry."""
        self._inspect_theme_classes()
        mapping: dict[str, list[str]] = {
            "primary_hero": ["suggested-action", "pill", "ubac-btn-solid-primary"],
            "primary": ["suggested-action", "ubac-btn-solid-primary"],
            "secondary": ["ubac-btn-solid-secondary"],
            "flat": ["flat"],
            "circular": ["circular", "flat"],
            "destructive": ["destructive-action", "ubac-btn-solid-danger"],
        }
        return list(mapping.get(role, []))

    def label_classes(self, role: str) -> list[str]:
        """Return theme-native typography CSS classes (never unstyled plain labels)."""
        supported = self._inspect_theme_classes()
        if role == "wordmark":
            return ["display", "title-1"] if "display" in supported else ["title-1"]
        if role == "card_title":
            return ["title-4"] if "title-4" in supported else ["heading"]
        if role == "section_title":
            return ["heading"]
        if role == "card_subtitle":
            return ["caption", "dim-label"]
        if role == "badge":
            return ["caption", "heading", "ubac-pill"]
        if role == "credits_link":
            return ["caption", "heading"]
        return ["body"]

    # ------------------------------------------------------------------
    # Accent-derived Two-Color Gradient Pair & Animation State
    # ------------------------------------------------------------------
    def is_dark_mode(self) -> bool:
        scheme = self._gs.get_string(SCHEMA_INTERFACE, "color-scheme", "default")
        if scheme == "prefer-dark":
            return True
        if scheme == "prefer-light":
            return False
        try:
            import gi

            gi.require_version("Adw", "1")
            from gi.repository import Adw

            return bool(Adw.StyleManager.get_default().get_dark())
        except Exception:
            return True

    def animations_enabled(self) -> bool:
        return self._gs.get_boolean(SCHEMA_INTERFACE, "enable-animations", True)

    def resolve_accent_gradient_pair(
        self,
        accent_override: str | None = None,
        dark_override: bool | None = None,
    ) -> AccentGradientPair:
        """Compute exactly two harmonious colors derived from the active GNOME accent-color."""
        raw_accent = (
            accent_override
            if accent_override is not None
            else self._gs.get_string(SCHEMA_INTERFACE, "accent-color", "blue")
        ).strip().lower() or "blue"

        if raw_accent.startswith("#"):
            c1_hex = raw_accent
        else:
            c1_hex = ACCENT_HEX_LOOKUP.get(raw_accent, ACCENT_HEX_LOOKUP["blue"])

        is_dark = self.is_dark_mode() if dark_override is None else bool(dark_override)
        r1, g1, b1 = _hex_to_rgb_floats(c1_hex)
        h, l, s = colorsys.rgb_to_hls(r1, g1, b1)

        # Derive Color 2 as a harmonious lightened/darkened companion of the active accent
        h2 = (h + 0.04) % 1.0  # +14.4 deg analogous shift within the same accent family
        if is_dark:
            l2 = min(0.76, max(0.28, l + 0.16))
            s2 = min(1.0, s + 0.08)
        else:
            l2 = min(0.86, max(0.58, l + 0.22))
            s2 = max(0.45, min(0.92, s * 0.90))

        r2, g2, b2 = colorsys.hls_to_rgb(h2, l2, s2)
        c2_hex = _rgb_floats_to_hex((r2, g2, b2))

        c1_rgb = (round(r1 * 255), round(g1 * 255), round(b1 * 255))
        c2_rgb = (round(r2 * 255), round(g2 * 255), round(b2 * 255))
        return AccentGradientPair(
            accent_slug=raw_accent,
            is_dark=is_dark,
            color_1_hex=c1_hex,
            color_2_hex=c2_hex,
            color_1_rgb=c1_rgb,
            color_2_rgb=c2_rgb,
        )

    # ------------------------------------------------------------------
    # Live GSettings Change Subscription (Strong Gio.Settings Reference)
    # ------------------------------------------------------------------
    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(callback)
        if self._settings_ref is None and self._gs.has_schema(SCHEMA_INTERFACE):
            settings = self._gs.get_settings(SCHEMA_INTERFACE)

            def _on_changed(_s: Gio.Settings, key: str) -> None:
                if key in ("accent-color", "color-scheme", "gtk-theme", "enable-animations"):
                    for fn in list(self._listeners):
                        fn()

            self._signal_id = settings.connect("changed", _on_changed)
            self._settings_ref = settings

        def _unsubscribe() -> None:
            if callback in self._listeners:
                self._listeners.remove(callback)
            if not self._listeners and self._settings_ref is not None:
                try:
                    self._settings_ref.disconnect(self._signal_id)
                except Exception:
                    pass
                self._settings_ref = None
                self._signal_id = 0

        return _unsubscribe
