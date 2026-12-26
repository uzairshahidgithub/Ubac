"""Custom GTK4 animated vector widgets and live frosted glass surfaces."""

from __future__ import annotations

import math
from typing import Callable

from PIL import Image, ImageFilter
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, GLib, Graphene, Gsk, Gtk  # noqa: E402

from system.apple_icons import resolve_sidebar_macos_icon, sf_icon_name  # noqa: E402
from theming import AccentGradientPair, ThemingHook  # noqa: E402


class BlueCircleTickWidget(Gtk.DrawingArea):
    """Circle status indicator that animates smoothly into a solid #007aff circle with white tick."""

    def __init__(self, size: int = 22, checked: bool = False) -> None:
        super().__init__(
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )
        self._size = size
        self._checked = bool(checked)
        self._active = False
        self._scale = 1.0
        self._pop_anim: Adw.TimedAnimation | None = None
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._on_draw)

    @property
    def is_checked(self) -> bool:
        return self._checked

    def set_state(self, checked: bool, active: bool = False, animate: bool = True) -> None:
        was_checked = self._checked
        self._checked = bool(checked)
        self._active = bool(active) and not self._checked
        if self._checked and not was_checked and animate and self._animations_enabled():
            self._play_pop()
        else:
            self._scale = 1.0
            self.queue_draw()

    @staticmethod
    def _animations_enabled() -> bool:
        try:
            return bool(Gtk.Settings.get_default().get_property("gtk-enable-animations"))
        except Exception:
            return True

    def _play_pop(self) -> None:
        if self._pop_anim is not None:
            self._pop_anim.skip()
        target = Adw.CallbackAnimationTarget.new(self._set_scale)
        anim = Adw.TimedAnimation.new(self, 0.72, 1.0, 240, target)
        anim.set_easing(Adw.Easing.EASE_OUT_BACK)
        self._pop_anim = anim
        anim.play()

    def _set_scale(self, val: float) -> None:
        self._scale = float(val)
        self.queue_draw()

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        cx = width / 2.0
        cy = height / 2.0
        radius = (min(width, height) / 2.0 - 1.5) * self._scale

        if self._checked:
            cr.set_source_rgba(0.0, 0.478, 1.0, 1.0)  # Solid Apple Blue #007aff
            cr.arc(cx, cy, radius, 0.0, 2.0 * math.pi)
            cr.fill()

            # Crisp white checkmark
            cr.set_source_rgba(1.0, 1.0, 1.0, 1.0)
            cr.set_line_width(max(2.0, radius * 0.22))
            cr.set_line_cap(1)   # CAIRO_LINE_CAP_ROUND
            cr.set_line_join(1)  # CAIRO_LINE_JOIN_ROUND
            cr.move_to(cx - radius * 0.38, cy + radius * 0.02)
            cr.line_to(cx - radius * 0.10, cy + radius * 0.30)
            cr.line_to(cx + radius * 0.40, cy - radius * 0.26)
            cr.stroke()
        elif self._active:
            cr.set_source_rgba(0.0, 0.478, 1.0, 0.18)
            cr.arc(cx, cy, radius, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.set_source_rgba(0.0, 0.478, 1.0, 0.95)
            cr.set_line_width(1.8)
            cr.arc(cx, cy, radius, 0.0, 2.0 * math.pi)
            cr.stroke()
            cr.set_source_rgba(0.0, 0.478, 1.0, 0.95)
            cr.arc(cx, cy, radius * 0.34, 0.0, 2.0 * math.pi)
            cr.fill()
        else:
            cr.set_source_rgba(0.55, 0.56, 0.60, 0.48)
            cr.set_line_width(1.6)
            cr.arc(cx, cy, radius, 0.0, 2.0 * math.pi)
            cr.stroke()


class SparkLoadingBar(Gtk.DrawingArea):
    """Footer bottom edge loading bar with a continuous moving glowing spark."""

    def __init__(self, height: int = 5) -> None:
        super().__init__(hexpand=True, vexpand=False)
        self._fraction: float = 0.0
        self._spark_phase: float = 0.0
        self._running: bool = False
        self._tick_id: int = 0
        self._last_time_us: int = 0
        self.set_content_height(height)
        self.set_draw_func(self._on_draw)

    @property
    def fraction(self) -> float:
        return self._fraction

    def set_fraction(self, value: float) -> None:
        self._fraction = max(0.0, min(1.0, float(value)))
        self.queue_draw()

    @staticmethod
    def _animations_enabled() -> bool:
        try:
            return bool(Gtk.Settings.get_default().get_property("gtk-enable-animations"))
        except Exception:
            return True

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._last_time_us = 0
        if self._animations_enabled() and self._tick_id == 0:
            self._tick_id = self.add_tick_callback(self._on_tick)

    def stop(self) -> None:
        self._running = False
        if self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0
        self.queue_draw()

    def _on_tick(self, _widget: Gtk.Widget, frame_clock: Gdk.FrameClock) -> bool:
        if not self._running:
            self._tick_id = 0
            return GLib.SOURCE_REMOVE
        now_us = frame_clock.get_frame_time()
        if self._last_time_us > 0:
            dt = min(0.05, (now_us - self._last_time_us) / 1_000_000.0)
            self._spark_phase = (self._spark_phase + dt * 0.92) % 1.35
        self._last_time_us = now_us
        self.queue_draw()
        return GLib.SOURCE_CONTINUE

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        w = float(width)
        h = float(height)
        if w <= 2.0 or h <= 1.0:
            return

        # Base muted track
        cr.set_source_rgba(0.50, 0.52, 0.56, 0.22)
        cr.rectangle(0.0, 0.0, w, h)
        cr.fill()

        # Filled progress track (visible minimum 14% sweep while running)
        fill_w = w * max(self._fraction, 0.08 if self._running else 0.0)
        if fill_w > 0.5:
            cr.set_source_rgba(0.0, 0.478, 1.0, 0.92)
            cr.rectangle(0.0, 0.0, fill_w, h)
            cr.fill()

        # Continuous sweeping bright spark
        if self._running:
            spark_span = max(72.0, w * 0.24)
            center_x = (self._spark_phase - 0.175) * w
            left_x = max(0.0, center_x - spark_span * 0.5)
            right_x = min(w, center_x + spark_span * 0.5)
            if right_x > left_x:
                steps = 12
                step_w = (right_x - left_x) / steps
                for i in range(steps):
                    mid = left_x + (i + 0.5) * step_w
                    dist = abs(mid - center_x) / (spark_span * 0.5)
                    intensity = max(0.0, 1.0 - dist * dist)
                    cr.set_source_rgba(0.58, 0.86, 1.0, 0.92 * intensity)
                    cr.rectangle(left_x + i * step_w, 0.0, step_w + 0.6, h)
                    cr.fill()
                # Hot bright spark core
                core_x = max(0.0, min(w - 14.0, center_x - 7.0))
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.95)
                cr.rectangle(core_x, 0.0, 14.0, h)
                cr.fill()


class AnimatedSidebarIcon(Gtk.DrawingArea):
    """Top-left sidebar minimize/expand glyph with press scale bounce and chevron morph."""

    def __init__(self, sidebar_open: bool = True, size: int = 20) -> None:
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._size = size
        self._progress: float = 1.0 if sidebar_open else 0.0  # 1.0 = open, 0.0 = collapsed
        self._press_scale: float = 1.0
        self._morph_anim: Adw.TimedAnimation | None = None
        self._bounce_anim: Adw.TimedAnimation | None = None
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._on_draw)

    def set_sidebar_open(self, is_open: bool, animate: bool = True) -> None:
        target_val = 1.0 if is_open else 0.0
        if animate:
            if self._morph_anim is not None:
                self._morph_anim.skip()
            t1 = Adw.CallbackAnimationTarget.new(self._set_progress)
            a1 = Adw.TimedAnimation.new(self, self._progress, target_val, 240, t1)
            a1.set_easing(Adw.Easing.EASE_OUT_CUBIC)
            self._morph_anim = a1
            a1.play()

            if self._bounce_anim is not None:
                self._bounce_anim.skip()
            t2 = Adw.CallbackAnimationTarget.new(self._set_press_scale)
            a2 = Adw.TimedAnimation.new(self, 0.80, 1.0, 260, t2)
            a2.set_easing(Adw.Easing.EASE_OUT_BACK)
            self._bounce_anim = a2
            a2.play()
        else:
            self._progress = target_val
            self._press_scale = 1.0
            self.queue_draw()

    def _set_progress(self, val: float) -> None:
        self._progress = float(val)
        self.queue_draw()

    def _set_press_scale(self, val: float) -> None:
        self._press_scale = float(val)
        self.queue_draw()

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        cx = width / 2.0
        cy = height / 2.0
        rgba = self.get_color()
        cr.save()
        cr.translate(cx, cy)
        cr.scale(self._press_scale, self._press_scale)
        cr.translate(-cx, -cy)

        pad = 2.5
        rw = width - 2 * pad
        rh = height - 4.0
        ry = 2.0

        # Outer sidebar frame
        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 0.88)
        cr.set_line_width(1.6)
        cr.set_line_cap(1)
        cr.set_line_join(1)
        cr.rectangle(pad, ry, rw, rh)
        cr.stroke()

        # Animated internal sidebar divider position (slides in as sidebar opens)
        div_x = pad + 3.2 + 3.8 * self._progress
        cr.move_to(div_x, ry)
        cr.line_to(div_x, ry + rh)
        cr.stroke()

        # Sidebar indicator lines inside left pane when open
        if self._progress > 0.15:
            cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 0.72 * self._progress)
            cr.set_line_width(1.4)
            for row_i in range(3):
                ly = ry + 4.0 + row_i * 3.5
                cr.move_to(pad + 2.0, ly)
                cr.line_to(div_x - 1.8, ly)
            cr.stroke()

        # Directional chevron on content side pointing left when open, right when collapsed
        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 0.95)
        cr.set_line_width(1.6)
        chev_cx = div_x + (pad + rw - div_x) * 0.52
        chev_cy = cy
        dir_sign = 1.0 - 2.0 * self._progress  # +1 (right) when collapsed, -1 (left) when open
        cr.move_to(chev_cx - 1.8 * dir_sign, chev_cy - 2.6)
        cr.line_to(chev_cx + 1.8 * dir_sign, chev_cy)
        cr.line_to(chev_cx - 1.8 * dir_sign, chev_cy + 2.6)
        cr.stroke()
        cr.restore()


class AnimatedUpwardArrowIcon(Gtk.DrawingArea):
    """Glass corner upward arrow glyph that rotates smoothly 180 deg when revealed."""

    def __init__(self, expanded: bool = False, size: int = 18) -> None:
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._size = size
        self._angle: float = math.pi if expanded else 0.0
        self._scale: float = 1.0
        self._rot_anim: Adw.TimedAnimation | None = None
        self._bounce_anim: Adw.TimedAnimation | None = None
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._on_draw)

    @staticmethod
    def _animations_enabled() -> bool:
        try:
            return bool(Gtk.Settings.get_default().get_property("gtk-enable-animations"))
        except Exception:
            return True

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        target_angle = math.pi if expanded else 0.0
        if animate and self._animations_enabled():
            if self._rot_anim is not None:
                self._rot_anim.skip()
            t1 = Adw.CallbackAnimationTarget.new(self._set_angle)
            a1 = Adw.TimedAnimation.new(self, self._angle, target_angle, 240, t1)
            a1.set_easing(Adw.Easing.EASE_OUT_CUBIC)
            self._rot_anim = a1
            a1.play()

            if self._bounce_anim is not None:
                self._bounce_anim.skip()
            t2 = Adw.CallbackAnimationTarget.new(self._set_scale)
            a2 = Adw.TimedAnimation.new(self, 0.84, 1.0, 260, t2)
            a2.set_easing(Adw.Easing.EASE_OUT_BACK)
            self._bounce_anim = a2
            a2.play()
        else:
            self._angle = target_angle
            self._scale = 1.0
            self.queue_draw()

    def _set_angle(self, val: float) -> None:
        self._angle = float(val)
        self.queue_draw()

    def _set_scale(self, val: float) -> None:
        self._scale = float(val)
        self.queue_draw()

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        cx = width / 2.0
        cy = height / 2.0
        rgba = self.get_color()
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(self._angle)
        cr.scale(self._scale, self._scale)

        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 0.94)
        cr.set_line_width(1.9)
        cr.set_line_cap(1)
        cr.set_line_join(1)
        # Clean upward arrow shaft + chevron head
        cr.move_to(0.0, 5.2)
        cr.line_to(0.0, -4.6)
        cr.move_to(-4.2, -0.6)
        cr.line_to(0.0, -4.8)
        cr.line_to(4.2, -0.6)
        cr.stroke()
        cr.restore()


def _render_blurred_orb_texture(
    rgb: tuple[int, int, int],
    peak_alpha: int,
    size: int = 128,
) -> Gdk.Texture:
    """Pre-render a smooth Gaussian-blurred radial color orb RGBA texture."""
    buf = bytearray(size * size * 4)
    r, g, b = rgb
    sigma_sq = 0.21 * 0.21
    idx = 0
    for y in range(size):
        ny = y / (size - 1)
        ey = math.sin(math.pi * ny) ** 1.4
        dy = ny - 0.5
        for x in range(size):
            nx = x / (size - 1)
            ex = math.sin(math.pi * nx) ** 1.4
            dx = nx - 0.5
            w = math.exp(-(dx * dx + dy * dy) / (2.0 * sigma_sq))
            a = max(0, min(255, round(peak_alpha * w * ex * ey)))
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            buf[idx + 3] = a
            idx += 4

    pil_img = Image.frombytes("RGBA", (size, size), bytes(buf))
    blurred = pil_img.filter(ImageFilter.GaussianBlur(radius=20))
    gbytes = GLib.Bytes.new(blurred.tobytes())
    return Gdk.MemoryTexture.new(size, size, Gdk.MemoryFormat.R8G8B8A8, gbytes, size * 4)


def _render_frost_veil_texture(is_dark: bool, size: int = 96) -> Gdk.Texture:
    """Pre-render subtle micro-frosted glass diffusion grain (cached per mode)."""
    buf = bytearray(size * size * 4)
    base_rgb = (225, 232, 246) if is_dark else (255, 255, 255)
    idx = 0
    for y in range(size):
        for x in range(size):
            # Deterministic smooth high-frequency diffusion lattice
            h = ((x * 374761393 + y * 668265263) ^ (x * y * 1274126177)) & 0xFF
            alpha = (6 + (h % 14)) if is_dark else (14 + (h % 20))
            buf[idx] = base_rgb[0]
            buf[idx + 1] = base_rgb[1]
            buf[idx + 2] = base_rgb[2]
            buf[idx + 3] = alpha
            idx += 4
    pil_img = Image.frombytes("RGBA", (size, size), bytes(buf))
    soft = pil_img.filter(ImageFilter.GaussianBlur(radius=1.2))
    gbytes = GLib.Bytes.new(soft.tobytes())
    return Gdk.MemoryTexture.new(size, size, Gdk.MemoryFormat.R8G8B8A8, gbytes, size * 4)


class LiveGlassBackdrop(Gtk.Widget):
    """Frosty blurry 2-color live gradient backdrop synced to GNOME accent & light/dark mode."""

    def __init__(
        self,
        theming: ThemingHook,
        on_theme_update: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(hexpand=True, vexpand=True, can_target=False, can_focus=False)
        self._theming = theming
        self._on_theme_update = on_theme_update
        self._cached_key: tuple[str, str, bool] | None = None
        self._cached_pair: AccentGradientPair | None = None
        self._orb_1: Gdk.Texture | None = None
        self._orb_2: Gdk.Texture | None = None
        self._frost_veil: Gdk.Texture | None = None
        self._frost_mode: bool | None = None
        self._has_gsk_blur = hasattr(Gsk, "BlurNode") and hasattr(Gtk.Snapshot, "push_blur")

        self._phase: float = 0.35
        self._tick_id: int = 0
        self._last_us: int = 0
        self._unsub_theme: Callable[[], None] | None = None
        self._style_mgr: Adw.StyleManager | None = None
        self._style_handler_id: int = 0

        self.connect("map", self._on_mapped)
        self.connect("unmap", self._on_unmapped)

    @property
    def current_gradient_pair(self) -> AccentGradientPair:
        self._ensure_textures()
        assert self._cached_pair is not None
        return self._cached_pair

    def refresh_from_theme(self, accent_override: str | None = None) -> AccentGradientPair:
        pair = self._theming.resolve_accent_gradient_pair(accent_override=accent_override)
        key = (pair.color_1_hex, pair.color_2_hex, pair.is_dark)
        if key != self._cached_key or self._orb_1 is None or self._orb_2 is None:
            self._cached_key = key
            self._cached_pair = pair
            peak_1 = 192 if pair.is_dark else 166
            peak_2 = 168 if pair.is_dark else 142
            self._orb_1 = _render_blurred_orb_texture(pair.color_1_rgb, peak_1)
            self._orb_2 = _render_blurred_orb_texture(pair.color_2_rgb, peak_2)
            if self._frost_veil is None or self._frost_mode != pair.is_dark:
                self._frost_mode = pair.is_dark
                self._frost_veil = _render_frost_veil_texture(pair.is_dark)
            self.queue_draw()
            if self._on_theme_update is not None:
                self._on_theme_update(pair.is_dark)
        return pair

    def _ensure_textures(self) -> None:
        if self._orb_1 is None or self._orb_2 is None:
            self.refresh_from_theme()

    def _on_mapped(self, _w: Gtk.Widget) -> None:
        if self._unsub_theme is None:
            self._unsub_theme = self._theming.subscribe(self._on_env_changed)
        if self._style_mgr is None:
            mgr = Adw.StyleManager.get_default()
            self._style_mgr = mgr
            self._style_handler_id = mgr.connect("notify::dark", lambda *_a: self._on_env_changed())
        self.refresh_from_theme()
        self._sync_ticker()

    def _on_unmapped(self, _w: Gtk.Widget) -> None:
        if self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0
        if self._unsub_theme is not None:
            self._unsub_theme()
            self._unsub_theme = None
        if self._style_mgr is not None and self._style_handler_id:
            try:
                self._style_mgr.disconnect(self._style_handler_id)
            except Exception:
                pass
            self._style_handler_id = 0
            self._style_mgr = None

    def _on_env_changed(self) -> None:
        self.refresh_from_theme()
        self._sync_ticker()

    def _sync_ticker(self) -> None:
        want = self.get_mapped() and self._theming.animations_enabled()
        if want and self._tick_id == 0:
            self._last_us = 0
            self._tick_id = self.add_tick_callback(self._on_tick)
        elif not want and self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0
            self.queue_draw()

    def _on_tick(self, _w: Gtk.Widget, frame_clock: Gdk.FrameClock) -> bool:
        if not self.get_mapped() or not self._theming.animations_enabled():
            self._tick_id = 0
            return GLib.SOURCE_REMOVE
        now_us = frame_clock.get_frame_time()
        if self._last_us > 0:
            dt = min(0.05, (now_us - self._last_us) / 1_000_000.0)
            self._phase = (self._phase + dt * 0.96) % (2.0 * math.pi)
        self._last_us = now_us
        self.queue_draw()
        return GLib.SOURCE_CONTINUE

    @staticmethod
    def _rgba(r: float, g: float, b: float, a: float) -> Gdk.RGBA:
        c = Gdk.RGBA()
        c.red = r
        c.green = g
        c.blue = b
        c.alpha = a
        return c

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        w = float(self.get_width())
        h = float(self.get_height())
        if w <= 4.0 or h <= 4.0:
            return

        self._ensure_textures()
        assert self._cached_pair is not None
        assert self._orb_1 is not None and self._orb_2 is not None and self._frost_veil is not None
        is_dark = self._cached_pair.is_dark

        rect = Graphene.Rect().init(0.0, 0.0, w, h)
        rr = Gsk.RoundedRect()
        rr.init_from_rect(rect, 18.0)

        snapshot.push_rounded_clip(rr)

        # 1. Environment-adaptive translucent glass base substrate
        base_tint = (
            self._rgba(0.09, 0.10, 0.14, 0.78)
            if is_dark
            else self._rgba(0.95, 0.96, 0.99, 0.72)
        )
        snapshot.append_color(base_tint, rect)

        # 2. Live orbiting 2-color gradient orbs under frost blur
        orb1_w = max(w * 0.88, h * 1.45)
        orb1_h = max(h * 1.35, 220.0)
        cx1 = w * (0.28 + 0.12 * math.sin(self._phase))
        cy1 = h * (0.38 + 0.14 * math.cos(self._phase * 0.85))
        r1 = Graphene.Rect().init(cx1 - orb1_w * 0.5, cy1 - orb1_h * 0.5, orb1_w, orb1_h)

        orb2_w = max(w * 0.84, h * 1.35)
        orb2_h = max(h * 1.30, 210.0)
        cx2 = w * (0.74 - 0.11 * math.cos(self._phase * 0.9))
        cy2 = h * (0.64 - 0.15 * math.sin(self._phase * 0.75))
        r2 = Graphene.Rect().init(cx2 - orb2_w * 0.5, cy2 - orb2_h * 0.5, orb2_w, orb2_h)

        if self._has_gsk_blur:
            snapshot.push_blur(22.0)
            snapshot.append_texture(self._orb_1, r1)
            snapshot.append_texture(self._orb_2, r2)
            snapshot.pop()
        else:
            snapshot.append_texture(self._orb_1, r1)
            snapshot.append_texture(self._orb_2, r2)

        # 3. Frosted micro-diffusion veil + diagonal specular glass sheen
        snapshot.append_texture(self._frost_veil, rect)
        stop0 = Gsk.ColorStop()
        stop0.offset = 0.0
        stop0.color = self._rgba(1.0, 1.0, 1.0, 0.16 if is_dark else 0.52)
        stop1 = Gsk.ColorStop()
        stop1.offset = 0.48
        stop1.color = self._rgba(1.0, 1.0, 1.0, 0.03 if is_dark else 0.14)
        stop2 = Gsk.ColorStop()
        stop2.offset = 1.0
        stop2.color = self._rgba(1.0, 1.0, 1.0, 0.09 if is_dark else 0.28)
        snapshot.append_linear_gradient(
            rect,
            Graphene.Point().init(0.0, 0.0),
            Graphene.Point().init(w, h),
            [stop0, stop1, stop2],
        )

        snapshot.pop()

        # 4. Crisp 1px specular glass catchlight rim border
        top_c = self._rgba(1.0, 1.0, 1.0, 0.34 if is_dark else 0.88)
        side_c = self._rgba(1.0, 1.0, 1.0, 0.16 if is_dark else 0.58)
        bot_c = self._rgba(1.0, 1.0, 1.0, 0.10 if is_dark else 0.38)
        snapshot.append_border(rr, [1.0, 1.0, 1.0, 1.0], [top_c, side_c, bot_c, side_c])


class FrostedGlassBox(Gtk.Box):
    """Native Gtk.Box container that paints a live frosted 2-color blurry glass background."""

    def __init__(
        self,
        theming: ThemingHook,
        orientation: Gtk.Orientation = Gtk.Orientation.HORIZONTAL,
        spacing: int = 18,
    ) -> None:
        is_dark = theming.is_dark_mode()
        super().__init__(
            orientation=orientation,
            spacing=spacing,
            css_classes=[
                "ubac-glass-tile",
                "ubac-glass-dark" if is_dark else "ubac-glass-light",
            ],
        )
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self._theming = theming
        self._cached_key: tuple[str, str, bool] | None = None
        self._cached_pair: AccentGradientPair | None = None
        self._orb_1: Gdk.Texture | None = None
        self._orb_2: Gdk.Texture | None = None
        self._frost_veil: Gdk.Texture | None = None
        self._frost_mode: bool | None = None
        self._has_gsk_blur = hasattr(Gsk, "BlurNode") and hasattr(Gtk.Snapshot, "push_blur")

        self._phase: float = 0.42
        self._tick_id: int = 0
        self._last_us: int = 0
        self._unsub_theme: Callable[[], None] | None = None
        self._style_mgr: Adw.StyleManager | None = None
        self._style_handler_id: int = 0

        self.connect("map", self._on_mapped)
        self.connect("unmap", self._on_unmapped)

    @property
    def current_gradient_pair(self) -> AccentGradientPair:
        self._ensure_textures()
        assert self._cached_pair is not None
        return self._cached_pair

    def refresh_from_theme(self, accent_override: str | None = None) -> AccentGradientPair:
        pair = self._theming.resolve_accent_gradient_pair(accent_override=accent_override)
        key = (pair.color_1_hex, pair.color_2_hex, pair.is_dark)
        if key != self._cached_key or self._orb_1 is None or self._orb_2 is None:
            self._cached_key = key
            self._cached_pair = pair
            peak_1 = 232 if pair.is_dark else 212
            peak_2 = 210 if pair.is_dark else 188
            self._orb_1 = _render_blurred_orb_texture(pair.color_1_rgb, peak_1)
            self._orb_2 = _render_blurred_orb_texture(pair.color_2_rgb, peak_2)
            if self._frost_veil is None or self._frost_mode != pair.is_dark:
                self._frost_mode = pair.is_dark
                self._frost_veil = _render_frost_veil_texture(pair.is_dark)
            self.remove_css_class("ubac-glass-dark" if not pair.is_dark else "ubac-glass-light")
            self.add_css_class("ubac-glass-dark" if pair.is_dark else "ubac-glass-light")
            self.queue_draw()
        return pair

    def _ensure_textures(self) -> None:
        if self._orb_1 is None or self._orb_2 is None:
            self.refresh_from_theme()

    def _on_mapped(self, _w: Gtk.Widget) -> None:
        if self._unsub_theme is None:
            self._unsub_theme = self._theming.subscribe(self._on_env_changed)
        if self._style_mgr is None:
            mgr = Adw.StyleManager.get_default()
            self._style_mgr = mgr
            self._style_handler_id = mgr.connect("notify::dark", lambda *_a: self._on_env_changed())
        self.refresh_from_theme()
        self._sync_ticker()

    def _on_unmapped(self, _w: Gtk.Widget) -> None:
        if self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0
        if self._unsub_theme is not None:
            self._unsub_theme()
            self._unsub_theme = None
        if self._style_mgr is not None and self._style_handler_id:
            try:
                self._style_mgr.disconnect(self._style_handler_id)
            except Exception:
                pass
            self._style_handler_id = 0
            self._style_mgr = None

    def _on_env_changed(self) -> None:
        self.refresh_from_theme()
        self._sync_ticker()

    def _sync_ticker(self) -> None:
        want = self.get_mapped() and self._theming.animations_enabled()
        if want and self._tick_id == 0:
            self._last_us = 0
            self._tick_id = self.add_tick_callback(self._on_tick)
        elif not want and self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0
            self.queue_draw()

    def _on_tick(self, _w: Gtk.Widget, frame_clock: Gdk.FrameClock) -> bool:
        if not self.get_mapped() or not self._theming.animations_enabled():
            self._tick_id = 0
            return GLib.SOURCE_REMOVE
        now_us = frame_clock.get_frame_time()
        if self._last_us > 0:
            dt = min(0.05, (now_us - self._last_us) / 1_000_000.0)
            self._phase = (self._phase + dt * 0.96) % (2.0 * math.pi)
        self._last_us = now_us
        self.queue_draw()
        return GLib.SOURCE_CONTINUE

    @staticmethod
    def _rgba(r: float, g: float, b: float, a: float) -> Gdk.RGBA:
        c = Gdk.RGBA()
        c.red = r
        c.green = g
        c.blue = b
        c.alpha = a
        return c

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        w = float(self.get_width())
        h = float(self.get_height())
        if w > 4.0 and h > 4.0:
            self._ensure_textures()
            assert self._cached_pair is not None
            assert self._orb_1 is not None and self._orb_2 is not None and self._frost_veil is not None
            is_dark = self._cached_pair.is_dark

            rect = Graphene.Rect().init(0.0, 0.0, w, h)
            rr = Gsk.RoundedRect()
            rr.init_from_rect(rect, 18.0)
            snapshot.push_rounded_clip(rr)

            base_tint = (
                self._rgba(0.08, 0.09, 0.13, 0.72)
                if is_dark
                else self._rgba(0.95, 0.96, 0.99, 0.62)
            )
            snapshot.append_color(base_tint, rect)

            pulse_1 = 1.0 + 0.10 * math.sin(self._phase * 1.25)
            pulse_2 = 1.0 + 0.10 * math.cos(self._phase * 1.10)

            orb1_w = max(w * 0.92, h * 1.55) * pulse_1
            orb1_h = max(h * 1.45, 235.0) * pulse_1
            cx1 = w * (0.28 + 0.24 * math.sin(self._phase))
            cy1 = h * (0.40 + 0.20 * math.cos(self._phase * 0.85))
            r1 = Graphene.Rect().init(cx1 - orb1_w * 0.5, cy1 - orb1_h * 0.5, orb1_w, orb1_h)

            orb2_w = max(w * 0.88, h * 1.48) * pulse_2
            orb2_h = max(h * 1.38, 225.0) * pulse_2
            cx2 = w * (0.72 - 0.22 * math.cos(self._phase * 0.92))
            cy2 = h * (0.62 - 0.22 * math.sin(self._phase * 0.78))
            r2 = Graphene.Rect().init(cx2 - orb2_w * 0.5, cy2 - orb2_h * 0.5, orb2_w, orb2_h)

            if self._has_gsk_blur:
                snapshot.push_blur(26.0)
                snapshot.append_texture(self._orb_1, r1)
                snapshot.append_texture(self._orb_2, r2)
                snapshot.pop()
            else:
                snapshot.append_texture(self._orb_1, r1)
                snapshot.append_texture(self._orb_2, r2)

            snapshot.append_texture(self._frost_veil, rect)
            stop0 = Gsk.ColorStop()
            stop0.offset = 0.0
            stop0.color = self._rgba(1.0, 1.0, 1.0, 0.16 if is_dark else 0.52)
            stop1 = Gsk.ColorStop()
            stop1.offset = 0.48
            stop1.color = self._rgba(1.0, 1.0, 1.0, 0.03 if is_dark else 0.14)
            stop2 = Gsk.ColorStop()
            stop2.offset = 1.0
            stop2.color = self._rgba(1.0, 1.0, 1.0, 0.09 if is_dark else 0.28)
            snapshot.append_linear_gradient(
                rect,
                Graphene.Point().init(0.0, 0.0),
                Graphene.Point().init(w, h),
                [stop0, stop1, stop2],
            )
            snapshot.pop()

            top_c = self._rgba(1.0, 1.0, 1.0, 0.34 if is_dark else 0.90)
            side_c = self._rgba(1.0, 1.0, 1.0, 0.16 if is_dark else 0.58)
            bot_c = self._rgba(0.0, 0.0, 0.0, 0.18 if is_dark else 0.10)
            snapshot.append_border(rr, [1.0, 1.0, 1.0, 1.0], [top_c, side_c, bot_c, side_c])

        Gtk.Box.do_snapshot(self, snapshot)


def _hex_to_rgb_floats(hx: str) -> tuple[float, float, float]:
    s = hx.strip().lstrip("#")
    if len(s) != 6:
        return (0.0, 0.384, 0.820)
    try:
        return (int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0)
    except ValueError:
        return (0.0, 0.384, 0.820)


def _cairo_rounded_rect(cr: object, x: float, y: float, w: float, h: float, r: float) -> None:
    rad = max(0.0, min(r, w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - rad, y + rad, rad, -math.pi * 0.5, 0.0)
    cr.arc(x + w - rad, y + h - rad, rad, 0.0, math.pi * 0.5)
    cr.arc(x + rad, y + h - rad, rad, math.pi * 0.5, math.pi)
    cr.arc(x + rad, y + rad, rad, math.pi, math.pi * 1.5)
    cr.close_path()


class ModePreviewArtwork(Gtk.DrawingArea):
    """Crisp miniature macOS desktop artwork for Light, Dark, and Auto appearance cards."""

    def __init__(
        self,
        mode: str,
        accent_hex: str = "#3584e4",
        width: int = 76,
        height: int = 50,
    ) -> None:
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._mode = mode  # "prefer-light" | "prefer-dark" | "default"
        self._accent = _hex_to_rgb_floats(accent_hex)
        self.set_content_width(width)
        self.set_content_height(height)
        self.set_draw_func(self._on_draw)

    def _draw_half(self, cr: object, w: float, h: float, is_dark: bool) -> None:
        ar, ag, ab = self._accent
        sx = w / 136.0
        sy = h / 84.0
        cr.save()
        cr.scale(sx, sy)
        dw, dh = 136.0, 84.0
        # Subtle Sequoia-style desktop sky gradient
        if is_dark:
            cr.set_source_rgb(0.09, 0.11, 0.17)
            cr.rectangle(0, 0, dw, dh)
            cr.fill()
            cr.set_source_rgba(ar, ag, ab, 0.36)
            cr.arc(dw * 0.25, dh * 0.28, dw * 0.52, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.set_source_rgba(0.32, 0.26, 0.58, 0.28)
            cr.arc(dw * 0.78, dh * 0.74, dw * 0.48, 0.0, 2.0 * math.pi)
            cr.fill()
        else:
            cr.set_source_rgb(0.92, 0.94, 0.98)
            cr.rectangle(0, 0, dw, dh)
            cr.fill()
            cr.set_source_rgba(ar, ag, ab, 0.24)
            cr.arc(dw * 0.24, dh * 0.25, dw * 0.50, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.set_source_rgba(0.68, 0.78, 0.96, 0.35)
            cr.arc(dw * 0.80, dh * 0.72, dw * 0.48, 0.0, 2.0 * math.pi)
            cr.fill()

        # Miniature menu bar at top
        cr.set_source_rgba(0.07, 0.08, 0.12, 0.55) if is_dark else cr.set_source_rgba(1.0, 1.0, 1.0, 0.72)
        cr.rectangle(0, 0, dw, 10.0)
        cr.fill()
        cr.set_source_rgba(0.95, 0.97, 1.0, 0.78) if is_dark else cr.set_source_rgba(0.12, 0.14, 0.20, 0.65)
        cr.arc(8.0, 5.0, 2.1, 0.0, 2.0 * math.pi)
        cr.fill()

        # Miniature centered app window
        wx, wy, ww, wh = 18.0, 16.0, dw - 36.0, dh - 30.0
        _cairo_rounded_rect(cr, wx, wy, ww, wh, 6.0)
        if is_dark:
            cr.set_source_rgba(0.16, 0.17, 0.21, 0.95)
        else:
            cr.set_source_rgba(0.99, 0.99, 1.0, 0.96)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.16) if is_dark else cr.set_source_rgba(0.0, 0.0, 0.0, 0.10)
        cr.set_line_width(1.0)
        cr.stroke()

        # Sidebar strip inside mini window
        cr.save()
        _cairo_rounded_rect(cr, wx, wy, ww, wh, 6.0)
        cr.clip()
        if is_dark:
            cr.set_source_rgba(0.12, 0.13, 0.17, 0.92)
        else:
            cr.set_source_rgba(0.94, 0.95, 0.97, 0.95)
        cr.rectangle(wx, wy, 26.0, wh)
        cr.fill()
        cr.restore()

        # Mac traffic lights
        for idx, tc in enumerate(((1.0, 0.37, 0.34), (1.0, 0.74, 0.18), (0.16, 0.79, 0.26))):
            cr.set_source_rgb(*tc)
            cr.arc(wx + 6.5 + idx * 5.2, wy + 6.0, 1.7, 0.0, 2.0 * math.pi)
            cr.fill()

        # Content skeleton lines + accent primary pill button
        line_c = (0.85, 0.88, 0.95, 0.22) if is_dark else (0.12, 0.15, 0.22, 0.16)
        cr.set_source_rgba(*line_c)
        _cairo_rounded_rect(cr, wx + 32.0, wy + 13.0, ww - 42.0, 5.0, 2.0)
        cr.fill()
        _cairo_rounded_rect(cr, wx + 32.0, wy + 22.0, ww - 54.0, 4.0, 2.0)
        cr.fill()

        cr.set_source_rgb(ar, ag, ab)
        _cairo_rounded_rect(cr, wx + ww - 28.0, wy + wh - 14.0, 20.0, 7.0, 3.5)
        cr.fill()

        # Mini dock shelf at bottom
        dock_w = dw * 0.44
        dock_x = (dw - dock_w) * 0.5
        _cairo_rounded_rect(cr, dock_x, dh - 10.0, dock_w, 7.0, 3.5)
        cr.set_source_rgba(0.18, 0.20, 0.26, 0.72) if is_dark else cr.set_source_rgba(1.0, 1.0, 1.0, 0.78)
        cr.fill()
        cr.restore()

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        w = float(width)
        h = float(height)
        if w <= 4.0 or h <= 4.0:
            return
        cr.save()
        _cairo_rounded_rect(cr, 0.5, 0.5, w - 1.0, h - 1.0, 9.0)
        cr.clip()
        if self._mode == "default":
            # Split Light left half + Dark right half
            cr.save()
            cr.rectangle(0.0, 0.0, w * 0.5, h)
            cr.clip()
            self._draw_half(cr, w, h, False)
            cr.restore()
            cr.save()
            cr.rectangle(w * 0.5, 0.0, w * 0.5, h)
            cr.clip()
            self._draw_half(cr, w, h, True)
            cr.restore()
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.42)
            cr.set_line_width(1.0)
            cr.move_to(w * 0.5, 0.0)
            cr.line_to(w * 0.5, h)
            cr.stroke()
        else:
            self._draw_half(cr, w, h, self._mode == "prefer-dark")
        cr.restore()


class IconStylePreviewArtwork(Gtk.DrawingArea):
    """macOS Tahoe Weather app icon preview card for Light and Dark icon styles."""

    def __init__(
        self,
        style_slug: str,
        accent_hex: str = "#007aff",
        width: int = 44,
        height: int = 38,
    ) -> None:
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._style = "dark" if style_slug == "dark" else "default"  # "default" (light) | "dark"
        self._accent = _hex_to_rgb_floats(accent_hex)
        self.set_content_width(width)
        self.set_content_height(height)
        self.set_draw_func(self._on_draw)

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        w = float(width)
        h = float(height)
        if w <= 4.0 or h <= 4.0:
            return
        import cairo

        ar, ag, ab = self._accent
        side = min(w - 4.0, h - 4.0)
        ix = (w - side) * 0.5
        iy = (h - side) * 0.5

        cr.save()
        _cairo_rounded_rect(cr, ix, iy, side, side, side * 0.24)
        cr.clip()

        # 1. Squircle Background Gradient matching macOS Weather (Default, Dark, Clear, Tinted)
        pat = cairo.LinearGradient(ix, iy, ix, iy + side)
        if self._style == "default":
            pat.add_color_stop_rgb(0.0, 0.14, 0.49, 0.96)
            pat.add_color_stop_rgb(1.0, 0.36, 0.72, 0.99)
        elif self._style == "dark":
            pat.add_color_stop_rgb(0.0, 0.17, 0.18, 0.22)
            pat.add_color_stop_rgb(1.0, 0.08, 0.09, 0.11)
        elif self._style == "clear":
            pat.add_color_stop_rgba(0.0, 0.76, 0.80, 0.86, 0.85)
            pat.add_color_stop_rgba(1.0, 0.56, 0.61, 0.69, 0.78)
        else:  # tinted
            pat.add_color_stop_rgb(0.0, min(1.0, ar * 1.15), min(1.0, ag * 1.15), min(1.0, ab * 1.15))
            pat.add_color_stop_rgb(1.0, max(0.0, ar * 0.72), max(0.0, ag * 0.72), max(0.0, ab * 0.72))
        cr.set_source(pat)
        cr.rectangle(ix, iy, side, side)
        cr.fill()

        # 2. Glowing Weather Sun behind upper-right/top-center of cloud
        sx = ix + side * 0.60
        sy = iy + side * 0.40
        sr = side * 0.20
        if self._style in ("default", "dark"):
            sun_glow = cairo.RadialGradient(sx, sy, sr * 0.2, sx, sy, sr * 1.7)
            sun_glow.add_color_stop_rgba(0.0, 1.0, 0.84, 0.10, 0.42)
            sun_glow.add_color_stop_rgba(1.0, 1.0, 0.84, 0.10, 0.0)
            cr.set_source(sun_glow)
            cr.arc(sx, sy, sr * 1.7, 0.0, 2.0 * math.pi)
            cr.fill()
            sun_pat = cairo.LinearGradient(sx, sy - sr, sx, sy + sr)
            sun_pat.add_color_stop_rgb(0.0, 1.0, 0.90, 0.22)
            sun_pat.add_color_stop_rgb(1.0, 1.0, 0.66, 0.05)
            cr.set_source(sun_pat)
        elif self._style == "clear":
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.62)
        else:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.72)
        cr.arc(sx, sy, sr, 0.0, 2.0 * math.pi)
        cr.fill()

        # 3. Sculpted Apple Weather Cloud foreground
        cx = ix + side * 0.46
        cy = iy + side * 0.60
        if self._style == "default":
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.97)
        elif self._style == "dark":
            cr.set_source_rgba(0.38, 0.41, 0.48, 0.94)
        elif self._style == "clear":
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.88)
        else:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.92)

        # Multi-lobe cloud silhouette + flat rounded base
        cr.arc(cx - side * 0.11, cy - side * 0.02, side * 0.14, 0.0, 2.0 * math.pi)
        cr.arc(cx + side * 0.04, cy - side * 0.08, side * 0.16, 0.0, 2.0 * math.pi)
        cr.arc(cx + side * 0.16, cy + side * 0.01, side * 0.11, 0.0, 2.0 * math.pi)
        _cairo_rounded_rect(
            cr,
            cx - side * 0.25,
            cy - side * 0.02,
            side * 0.52,
            side * 0.14,
            side * 0.07,
        )
        cr.fill()
        cr.restore()

        # Outer specular bezel for Dark / Clear / Tinted squircles
        cr.save()
        _cairo_rounded_rect(cr, ix + 0.5, iy + 0.5, side - 1.0, side - 1.0, side * 0.24)
        if self._style == "dark":
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.18)
        elif self._style == "clear":
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.72)
        elif self._style == "tinted":
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.36)
        else:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.24)
        cr.set_line_width(1.0)
        cr.stroke()
        cr.restore()


def make_sidebar_icon_badge(slug: str, icon_name: str) -> Gtk.Widget:
    """Return vibrant macOS System Settings colored squircle housing a crisp white SF Symbol."""
    badge = Gtk.Box(
        halign=Gtk.Align.START,
        valign=Gtk.Align.CENTER,
        hexpand=False,
        css_classes=["ubac-nav-badge", f"ubac-nav-badge-{slug}"],
    )
    badge.set_size_request(22, 22)
    img = Gtk.Image.new_from_icon_name(sf_icon_name(icon_name))
    img.set_pixel_size(13)
    img.set_halign(Gtk.Align.CENTER)
    img.set_valign(Gtk.Align.CENTER)
    img.set_hexpand(True)
    img.add_css_class("ubac-nav-glyph")
    # Prevent hexpand bubbling up to Gtk.Box parent in GTK4 row allocation
    outer = Gtk.Box(
        halign=Gtk.Align.START,
        valign=Gtk.Align.CENTER,
        hexpand=False,
    )
    outer.append(badge)
    badge.append(img)
    return outer

