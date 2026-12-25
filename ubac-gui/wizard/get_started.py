"""Post-Wizard 'Get Started' Onboarding Screen (`GetStartedScreen`).

Implements Addendum v2 §B & §E.2:
- Vertically centered single-column composition:
  1. Ubac brand logo (`assets/icons/ubac.png` via `asset_path("icons/ubac.png")`, capped at 144 px)
  2. Native text wordmark `"Ubac"` (styled with active theme's display/title-1 typography)
  3. Prominent theme-faithful `"Get Started"` primary button (`suggested-action` + `pill`)
  4. Secondary theme-styled caption below the button
- Behind z-order: soft blurred, edge-fading two-color gradient derived from the active
  GNOME `accent-color` via `ThemingHook`. Uses `Gsk.BlurNode` (`snapshot.push_blur`) over a
  pre-blurred cached `Gdk.Texture` pixmap (explicit fallback when `Gsk.BlurNode` is unavailable
  or running under Cairo software rendering) with zero per-frame blur recomputation.
- Entrance scale-in (`0.85 -> 1.0`, `opacity 0 -> 1`, `600 ms` ease-out), delayed wordmark
  fade-in (`200 ms` delay), and subtle continuous breathing loop (`1.0 <-> 1.03`, `3.6 s`
  period) driven by `Adw.TimedAnimation`, respecting `org.gnome.desktop.interface enable-animations`.
"""

from __future__ import annotations

import math
from typing import Callable

from PIL import Image, ImageFilter
import gi

gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gdk, GdkPixbuf, Graphene, Gsk, Gtk  # noqa: E402

from prefs import asset_path  # noqa: E402
from theming import AccentGradientPair, ThemingHook  # noqa: E402
from widgets.heatwave import DEFAULT_HEATWAVE_COLORS, HeatwaveBackdrop  # noqa: E402
from widgets.star_border import StarBorderButton  # noqa: E402

LOGO_TARGET_PX = 116


def _render_cached_ambient_glow_texture(pair: AccentGradientPair) -> Gdk.Texture:
    """Pre-render a full-bleed MacBook-style obsidian/porcelain two-color aurora wash."""
    size = 256
    buf = bytearray(size * size * 4)
    r1, g1, b1 = pair.color_1_rgb
    r2, g2, b2 = pair.color_2_rgb
    base_rgb = (11, 14, 24) if pair.is_dark else (244, 246, 250)
    aura_gain = 0.50 if pair.is_dark else 0.22

    # Wide harmonic MacBook display lobes across full canvas
    c1x, c1y = 0.34, 0.30
    c2x, c2y = 0.68, 0.58
    rad_sq_1 = 0.42 * 0.42
    rad_sq_2 = 0.46 * 0.46

    idx = 0
    for y in range(size):
        ny = y / (size - 1)
        for x in range(size):
            nx = x / (size - 1)
            w1 = math.exp(-((nx - c1x) ** 2 + (ny - c1y) ** 2) / (2.0 * rad_sq_1))
            w2 = math.exp(-((nx - c2x) ** 2 + (ny - c2y) ** 2) / (2.0 * rad_sq_2))
            total = w1 + w2
            if total > 1e-4:
                mix = w2 / total
                ar = r1 * (1.0 - mix) + r2 * mix
                ag = g1 * (1.0 - mix) + g2 * mix
                ab = b1 * (1.0 - mix) + b2 * mix
                strength = min(0.88, total * aura_gain)
                r = max(0, min(255, round(base_rgb[0] * (1.0 - strength) + ar * strength)))
                g = max(0, min(255, round(base_rgb[1] * (1.0 - strength) + ag * strength)))
                b = max(0, min(255, round(base_rgb[2] * (1.0 - strength) + ab * strength)))
            else:
                r, g, b = base_rgb
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            buf[idx + 3] = 255
            idx += 4

    pil_img = Image.frombytes("RGBA", (size, size), bytes(buf))
    blurred = pil_img.filter(ImageFilter.GaussianBlur(radius=18))
    gbytes = GLib.Bytes.new(blurred.tobytes())
    return Gdk.MemoryTexture.new(
        size,
        size,
        Gdk.MemoryFormat.R8G8B8A8,
        gbytes,
        size * 4,
    )


class AmbientGlowBackdrop(Gtk.Widget):
    """Z-order background widget rendering the cached two-color accent glow."""

    def __init__(
        self,
        theming: ThemingHook,
        force_dark: bool | None = None,
        force_accent: str | None = None,
    ) -> None:
        super().__init__(hexpand=True, vexpand=True, can_target=False, can_focus=False)
        self._theming = theming
        self._force_dark = force_dark
        self._force_accent = force_accent
        self._cached_key: tuple[str, bool] | None = None
        self._cached_pair: AccentGradientPair | None = None
        self._cached_texture: Gdk.Texture | None = None
        self._has_gsk_blur = hasattr(Gsk, "BlurNode") and hasattr(Gtk.Snapshot, "push_blur")

    @property
    def current_gradient_pair(self) -> AccentGradientPair:
        self._ensure_texture()
        assert self._cached_pair is not None
        return self._cached_pair

    def refresh_from_theme(self, accent_override: str | None = None) -> AccentGradientPair:
        eff_accent = accent_override if accent_override is not None else self._force_accent
        pair = self._theming.resolve_accent_gradient_pair(
            accent_override=eff_accent,
            dark_override=self._force_dark,
        )
        key = (pair.color_1_hex + ":" + pair.color_2_hex, pair.is_dark)
        if key != self._cached_key or self._cached_texture is None:
            self._cached_key = key
            self._cached_pair = pair
            self._cached_texture = _render_cached_ambient_glow_texture(pair)
            self.queue_draw()
        return pair

    def _ensure_texture(self) -> Gdk.Texture:
        if self._cached_texture is None:
            self.refresh_from_theme()
        assert self._cached_texture is not None
        return self._cached_texture

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        width = float(self.get_width())
        height = float(self.get_height())
        if width <= 4.0 or height <= 4.0:
            return

        texture = self._ensure_texture()
        rect = Graphene.Rect().init(0.0, 0.0, width, height)
        snapshot.append_texture(texture, rect)


class AnimatedLogoWidget(Gtk.Widget):
    """Single GPU-cheap raster logo widget supporting center-origin scale transform."""

    def __init__(self, target_px: int = LOGO_TARGET_PX) -> None:
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._base_px = target_px
        self._scale: float = 1.0
        self._texture: Gdk.Texture | None = None
        self._load_logo_texture()
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Ubac logo"])

    def _load_logo_texture(self) -> None:
        icon_file = asset_path("icons/ubac.png")
        if not icon_file.is_file():
            return
        try:
            # Cap decode at 2x target_px (288 px) - never upscales beyond 4096 px source
            with Image.open(icon_file) as im:
                side = self._base_px * 2
                resized = im.convert("RGBA").resize((side, side), Image.Resampling.LANCZOS)
                gbytes = GLib.Bytes.new(resized.tobytes())
                self._texture = Gdk.MemoryTexture.new(
                    side,
                    side,
                    Gdk.MemoryFormat.R8G8B8A8,
                    gbytes,
                    side * 4,
                )
        except Exception:
            self._texture = None

    @property
    def scale(self) -> float:
        return self._scale

    def set_scale(self, value: float) -> None:
        if abs(self._scale - value) > 1e-4:
            self._scale = value
            self.queue_draw()

    def do_measure(  # type: ignore[override]
        self,
        _orientation: Gtk.Orientation,
        _for_size: int,
    ) -> tuple[int, int, int, int]:
        min_px = 104
        nat_px = self._base_px
        return (min_px, nat_px, -1, -1)

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        if self._texture is None:
            return
        w = float(self.get_width())
        h = float(self.get_height())
        if w <= 1.0 or h <= 1.0:
            return
        side = min(w, h)
        cx = w * 0.5
        cy = h * 0.5

        snapshot.save()
        if abs(self._scale - 1.0) > 1e-4:
            center = Graphene.Point().init(cx, cy)
            neg_center = Graphene.Point().init(-cx, -cy)
            transform = (
                Gsk.Transform.new()
                .translate(center)
                .scale(self._scale, self._scale)
                .translate(neg_center)
            )
            snapshot.transform(transform)

        rect = Graphene.Rect().init(cx - side * 0.5, cy - side * 0.5, side, side)
        snapshot.append_texture(self._texture, rect)
        snapshot.restore()


class VersionBadgeWidget(Gtk.Box):
    """Animated frosted glass '1.0' release badge supporting center-origin transform."""

    def __init__(self, version: str = "1.0") -> None:
        super().__init__(
            orientation=Gtk.Orientation.HORIZONTAL,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-version-badge"],
        )
        self._scale: float = 1.0
        self.label = Gtk.Label(
            label=version,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-version-badge-text"],
        )
        self.append(self.label)
        self.update_property([Gtk.AccessibleProperty.LABEL], [f"Version {version}"])

    @property
    def scale(self) -> float:
        return self._scale

    def set_scale(self, value: float) -> None:
        if abs(self._scale - value) > 1e-4:
            self._scale = value
            self.queue_draw()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        w = float(self.get_width())
        h = float(self.get_height())
        if w > 1.0 and h > 1.0 and abs(self._scale - 1.0) > 1e-4:
            cx, cy = w * 0.5, h * 0.5
            snapshot.save()
            transform = (
                Gsk.Transform.new()
                .translate(Graphene.Point().init(cx, cy))
                .scale(self._scale, self._scale)
                .translate(Graphene.Point().init(-cx, -cy))
            )
            snapshot.transform(transform)
            Gtk.Box.do_snapshot(self, snapshot)
            snapshot.restore()
            return
        Gtk.Box.do_snapshot(self, snapshot)


class GetStartedScreen(Gtk.Box):
    """Post-login 'Ubac 1.0' welcome popup screen leading into Home."""

    def __init__(
        self,
        theming: ThemingHook,
        on_get_started: Callable[[], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, hexpand=True, vexpand=True)
        self._theming = theming
        self._on_get_started = on_get_started
        self._unsubscribe_theme: Callable[[], None] | None = None

        self._entrance_anim: Adw.TimedAnimation | None = None
        self._wordmark_anim: Adw.TimedAnimation | None = None
        self._version_anim: Adw.TimedAnimation | None = None
        self._breathing_anim: Adw.TimedAnimation | None = None
        self._delay_source_id: int = 0
        self._badge_delay_source_id: int = 0
        self._activated = False

        self._overlay = Gtk.Overlay(hexpand=True, vexpand=True)
        self.append(self._overlay)

        # 1. Background layer (React Bits <Heatwave /> shader, strictly behind foreground controls)
        self.backdrop = HeatwaveBackdrop(
            self._theming,
            colors=DEFAULT_HEATWAVE_COLORS,
            source="bottom",
            spacing=1.0,
            spread=1.0,
            stretch=1.0,
            sharpness=1.0,
            heat=1.0,
            fill=0.40,
            haze=0.38,
            shimmer=0.0,
            speed=1.0,
            grain=0.14,
            fade=0.0,
            opacity=1.0,
            intro=True,
            mouse_interaction=True,
            mouse_strength=1.0,
            click_wave=True,
        )
        self._overlay.set_child(self.backdrop)

        motion = Gtk.EventControllerMotion()
        motion.connect(
            "enter",
            lambda _c, x, y: self.backdrop.handle_pointer_move(x, y),
        )
        motion.connect(
            "motion",
            lambda _c, x, y: self.backdrop.handle_pointer_move(x, y),
        )
        motion.connect(
            "leave",
            lambda _c: self.backdrop.handle_pointer_leave(),
        )
        self._overlay.add_controller(motion)

        click_ctrl = Gtk.GestureClick()
        click_ctrl.set_button(1)
        click_ctrl.connect("pressed", self._on_overlay_pressed)
        self._overlay.add_controller(click_ctrl)

        # 2. Foreground single-column centered composition
        clamp = Adw.Clamp(
            maximum_size=460,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            margin_top=14,
            margin_bottom=46,
            margin_start=20,
            margin_end=20,
        )
        column = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=14,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )

        self.logo_widget = AnimatedLogoWidget(LOGO_TARGET_PX)
        column.append(self.logo_widget)

        title_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=10,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )
        self.wordmark_label = Gtk.Label(
            label="Ubac",
            halign=Gtk.Align.CENTER,
            selectable=False,
        )
        title_row.append(self.wordmark_label)

        self.version_badge = VersionBadgeWidget("1.0")
        title_row.append(self.version_badge)
        column.append(title_row)

        self.get_started_button = StarBorderButton(
            label="Continue",
            color="#ffffff",
            trail_color="#ffffff",
            duration=4.0,
            direction="clockwise",
            stars=1,
            trail_length=0.30,
            thickness=1.2,
            radius=14.0,
            glow=0.60,
            hover="lap",
            sparkle=False,
            click_pulse=True,
            theme="dark",
        )
        self.continue_button = self.get_started_button
        self.get_started_button.set_margin_top(6)
        self.get_started_button.update_property(
            [Gtk.AccessibleProperty.LABEL],
            ["Continue"],
        )
        self.get_started_button.connect("clicked", self._handle_get_started_clicked)
        column.append(self.get_started_button)

        self.caption_label = Gtk.Label(
            label="Your desktop is ready.",
            halign=Gtk.Align.CENTER,
            justify=Gtk.Justification.CENTER,
            wrap=True,
            max_width_chars=44,
            margin_top=4,
        )
        column.append(self.caption_label)

        clamp.set_child(column)
        self._overlay.add_overlay(clamp)

        self._apply_theme_classes_and_gradient()

        self.connect("map", self._on_mapped)
        self.connect("unmap", self._on_unmapped)

    # ------------------------------------------------------------------
    # Theme Fidelity & Live Accent Updates
    # ------------------------------------------------------------------
    def _apply_theme_classes_and_gradient(self, accent_override: str | None = None) -> None:
        self.backdrop.refresh_from_theme(accent_override=accent_override)

        self.wordmark_label.set_css_classes(
            [*self._theming.label_classes("wordmark"), "ubac-get-started-wordmark"]
        )
        self.get_started_button.set_css_classes(
            [
                *self._theming.button_classes("primary_hero"),
                "ubac-get-started-cta",
                "ubac-star-border-btn",
            ]
        )
        self.caption_label.set_css_classes(
            [*self._theming.label_classes("card_subtitle"), "ubac-get-started-caption"]
        )

    def update_for_accent(self, accent_slug: str | None = None) -> AccentGradientPair:
        """Explicit hook to recompute the blurred two-color gradient immediately."""
        self._apply_theme_classes_and_gradient(accent_override=accent_slug)
        return self.backdrop.current_gradient_pair

    def _on_theme_setting_changed(self) -> None:
        self._apply_theme_classes_and_gradient()
        if not self._theming.animations_enabled():
            self._stop_all_animations(snap_to_rest=True)
        elif self.get_mapped() and self._breathing_anim is None and self._entrance_anim is None:
            self._start_breathing_loop()

    # ------------------------------------------------------------------
    # Animation Lifecycle (Entrance -> Wordmark Fade -> Breathing Loop)
    # ------------------------------------------------------------------
    @property
    def is_breathing_active(self) -> bool:
        return (
            self._breathing_anim is not None
            and self._breathing_anim.get_state() == Adw.AnimationState.PLAYING
        )

    def _on_mapped(self, _widget: Gtk.Widget) -> None:
        if self._unsubscribe_theme is None:
            self._unsubscribe_theme = self._theming.subscribe(self._on_theme_setting_changed)
        self._apply_theme_classes_and_gradient()

        root = self.get_root()
        if isinstance(root, Gtk.Window):
            root.set_default_widget(self.get_started_button)
        self.get_started_button.grab_focus()

        self.start_choreography()

    def _on_unmapped(self, _widget: Gtk.Widget) -> None:
        self._stop_all_animations(snap_to_rest=True)
        if self._unsubscribe_theme is not None:
            self._unsubscribe_theme()
            self._unsubscribe_theme = None

    def _stop_all_animations(self, snap_to_rest: bool = True) -> None:
        if self._delay_source_id:
            GLib.source_remove(self._delay_source_id)
            self._delay_source_id = 0
        if self._badge_delay_source_id:
            GLib.source_remove(self._badge_delay_source_id)
            self._badge_delay_source_id = 0
        for anim_attr in ("_entrance_anim", "_wordmark_anim", "_version_anim", "_breathing_anim"):
            anim: Adw.TimedAnimation | None = getattr(self, anim_attr)
            if anim is not None:
                anim.pause()
                setattr(self, anim_attr, None)
        if snap_to_rest:
            self.logo_widget.set_scale(1.0)
            self.logo_widget.set_opacity(1.0)
            self.wordmark_label.set_opacity(1.0)
            self.version_badge.set_scale(1.0)
            self.version_badge.set_opacity(1.0)
            self.get_started_button.set_opacity(1.0)
            self.caption_label.set_opacity(1.0)

    def start_choreography(self) -> None:
        self._stop_all_animations(snap_to_rest=False)
        if not self._theming.animations_enabled():
            self._stop_all_animations(snap_to_rest=True)
            return

        # Initial pre-entrance values
        self.logo_widget.set_scale(0.85)
        self.logo_widget.set_opacity(0.0)
        self.wordmark_label.set_opacity(0.0)
        self.version_badge.set_scale(0.76)
        self.version_badge.set_opacity(0.0)
        self.get_started_button.set_opacity(0.0)
        self.caption_label.set_opacity(0.0)

        def _on_entrance_tick(t: float) -> None:
            self.logo_widget.set_scale(0.85 + 0.15 * t)
            self.logo_widget.set_opacity(max(0.0, min(1.0, t)))

        target = Adw.CallbackAnimationTarget.new(_on_entrance_tick)
        entrance = Adw.TimedAnimation.new(self.logo_widget, 0.0, 1.0, 580, target)
        entrance.set_easing(Adw.Easing.EASE_OUT_CUBIC)
        entrance.connect("done", self._on_logo_entrance_done)
        self._entrance_anim = entrance
        entrance.play()

    def _on_logo_entrance_done(self, _anim: Adw.Animation) -> None:
        self._entrance_anim = None
        self.logo_widget.set_scale(1.0)
        self.logo_widget.set_opacity(1.0)

        if not self._theming.animations_enabled():
            self._stop_all_animations(snap_to_rest=True)
            return

        # Staggered Ubac wordmark -> 1.0 release pill pop -> Continue CTA reveal
        def _begin_wordmark_fade() -> bool:
            self._delay_source_id = 0
            if not self._theming.animations_enabled():
                self._stop_all_animations(snap_to_rest=True)
                return GLib.SOURCE_REMOVE

            def _on_wordmark_tick(val: float) -> None:
                op = max(0.0, min(1.0, val))
                self.wordmark_label.set_opacity(op)
                self.get_started_button.set_opacity(op)
                self.caption_label.set_opacity(op)

            w_target = Adw.CallbackAnimationTarget.new(_on_wordmark_tick)
            w_anim = Adw.TimedAnimation.new(self.wordmark_label, 0.0, 1.0, 400, w_target)
            w_anim.set_easing(Adw.Easing.EASE_OUT_CUBIC)
            w_anim.connect("done", lambda _a: setattr(self, "_wordmark_anim", None))
            self._wordmark_anim = w_anim
            w_anim.play()
            return GLib.SOURCE_REMOVE

        def _begin_badge_pop() -> bool:
            self._badge_delay_source_id = 0
            if not self._theming.animations_enabled():
                self.version_badge.set_scale(1.0)
                self.version_badge.set_opacity(1.0)
                return GLib.SOURCE_REMOVE

            def _on_badge_tick(val: float) -> None:
                self.version_badge.set_scale(0.76 + 0.24 * val)
                self.version_badge.set_opacity(max(0.0, min(1.0, val)))

            v_target = Adw.CallbackAnimationTarget.new(_on_badge_tick)
            v_anim = Adw.TimedAnimation.new(self.version_badge, 0.0, 1.0, 440, v_target)
            v_anim.set_easing(Adw.Easing.EASE_OUT_BACK)
            v_anim.connect("done", lambda _a: setattr(self, "_version_anim", None))
            self._version_anim = v_anim
            v_anim.play()
            return GLib.SOURCE_REMOVE

        self._delay_source_id = GLib.timeout_add(160, _begin_wordmark_fade)
        self._badge_delay_source_id = GLib.timeout_add(280, _begin_badge_pop)
        self._start_breathing_loop()

    def _start_breathing_loop(self) -> None:
        if not self._theming.animations_enabled() or self._breathing_anim is not None:
            return
        b_target = Adw.CallbackAnimationTarget.new(lambda s: self.logo_widget.set_scale(s))
        # 1800 ms up + 1800 ms down (alternate=True) => 3.6 s gentle breathing period
        breath = Adw.TimedAnimation.new(self.logo_widget, 1.0, 1.03, 1800, b_target)
        breath.set_easing(Adw.Easing.EASE_IN_OUT_SINE)
        breath.set_alternate(True)
        breath.set_repeat_count(0)
        self._breathing_anim = breath
        breath.play()

    def _on_overlay_pressed(
        self,
        _gesture: Gtk.GestureClick,
        _n_press: int,
        x: float,
        y: float,
    ) -> None:
        picked = self._overlay.pick(x, y, Gtk.PickFlags.DEFAULT)
        cur: Gtk.Widget | None = picked
        while cur is not None:
            if isinstance(cur, Gtk.Button):
                return
            cur = cur.get_parent()
        self.backdrop.trigger_click_wave()

    # ------------------------------------------------------------------
    # Get Started CTA Activation
    # ------------------------------------------------------------------
    def _handle_get_started_clicked(self, _btn: Gtk.Button) -> None:
        if self._activated:
            return
        self._activated = True
        self._stop_all_animations(snap_to_rest=True)
        self._on_get_started()
