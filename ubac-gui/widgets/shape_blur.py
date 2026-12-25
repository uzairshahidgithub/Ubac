"""Native GTK4 port of React Bits <ShapeBlur /> cursor-lens chroma-blur effect on ubac.png.

When idle=False (onboarding default), the logo sits crisp at rest and activates the smooth
localized blur + radial R/G/B chromatic refraction lens as soon as the pointer enters/moves
across the logo, settling back to crisp focus when the pointer leaves.
"""

from __future__ import annotations

import math
from typing import Callable

import numpy as np
from PIL import Image, ImageFilter
import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, GLib, Graphene, Gtk  # noqa: E402

from prefs import asset_path  # noqa: E402


class ShapeBlurLogoWidget(Gtk.Widget):
    """Interactive Ubac logo implementing localized cursor ShapeBlur + chroma split."""

    def __init__(
        self,
        size: int = 58,
        lens_size: float = 0.30,
        lens_softness: float = 0.70,
        blur_radius: float = 16.0,
        chroma: float = 0.30,
        idle: bool = False,
        on_click: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            can_target=True,
            can_focus=True,
        )
        self._display_px = size
        self._render_px = max(64, size * 2)
        self._lens_size = lens_size
        self._lens_softness = lens_softness
        self._blur_radius = blur_radius
        self._chroma = chroma
        self._idle = idle
        self._on_click = on_click

        self._sharp_arr: np.ndarray | None = None
        self._blur_arr: np.ndarray | None = None
        self._sharp_tex: Gdk.Texture | None = None
        self._frame_tex: Gdk.Texture | None = None
        self._grid_uv: tuple[np.ndarray, np.ndarray] | None = None

        self._hover_active = False
        self._target_x = 0.5
        self._target_y = 0.5
        self._cursor_x = 0.5
        self._cursor_y = 0.5
        self._power = 0.25 if idle else 0.0
        self._tick_id = 0
        self._last_us = 0

        self.set_size_request(size, size)
        self.set_cursor_from_name("pointer")
        self.update_property([Gtk.AccessibleProperty.LABEL], ["Ubac logo"])

        self._load_logo_arrays()

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", self._on_pointer_enter)
        motion.connect("motion", self._on_pointer_motion)
        motion.connect("leave", self._on_pointer_leave)
        self.add_controller(motion)

        if on_click is not None:
            click = Gtk.GestureClick()
            click.connect("released", lambda *_a: self._on_click and self._on_click())
            self.add_controller(click)

        self.connect("unmap", self._on_unmapped)

    def _load_logo_arrays(self) -> None:
        icon_file = asset_path("icons/ubac.png")
        if not icon_file.is_file():
            return
        try:
            with Image.open(icon_file) as im:
                side = self._render_px
                sharp_im = im.convert("RGBA").resize((side, side), Image.Resampling.LANCZOS)
                blur_sigma = max(1.8, min(5.4, (self._blur_radius * side) / 380.0))
                blur_im = sharp_im.filter(ImageFilter.GaussianBlur(radius=blur_sigma))

                sharp_np = np.asarray(sharp_im, dtype=np.float32) / 255.0
                blur_np = np.asarray(blur_im, dtype=np.float32) / 255.0
                self._sharp_arr = sharp_np
                self._blur_arr = blur_np

                gbytes = GLib.Bytes.new(sharp_im.tobytes())
                self._sharp_tex = Gdk.MemoryTexture.new(
                    side, side, Gdk.MemoryFormat.R8G8B8A8, gbytes, side * 4
                )

                coords = np.linspace(0.0, 1.0, side, dtype=np.float32)
                ux, uy = np.meshgrid(coords, coords)
                self._grid_uv = (ux, uy)
        except Exception:
            self._sharp_arr = None
            self._blur_arr = None
            self._sharp_tex = None

    @staticmethod
    def _animations_enabled() -> bool:
        try:
            return bool(Gtk.Settings.get_default().get_property("gtk-enable-animations"))
        except Exception:
            return True

    @property
    def lens_power(self) -> float:
        return self._power

    @property
    def is_hover_active(self) -> bool:
        return self._hover_active

    def set_hover_state(
        self,
        active: bool,
        nx: float = 0.5,
        ny: float = 0.5,
        immediate: bool = False,
    ) -> None:
        """Update pointer hover target cleanly (supports interactive & automated tests)."""
        self._hover_active = bool(active)
        if active:
            self._target_x = max(0.0, min(1.0, float(nx)))
            self._target_y = max(0.0, min(1.0, float(ny)))
            if self._power < 0.02:
                self._cursor_x = self._target_x
                self._cursor_y = self._target_y
        if immediate and self._animations_enabled():
            self._cursor_x = self._target_x
            self._cursor_y = self._target_y
            self._power = 1.0 if active else (0.25 if self._idle else 0.0)
            self._rebuild_frame()
            self.queue_draw()
            return
        self._ensure_ticker()

    def _on_pointer_enter(self, _ctrl: Gtk.EventControllerMotion, x: float, y: float) -> None:
        w = max(float(self.get_width()), 1.0)
        h = max(float(self.get_height()), 1.0)
        self.set_hover_state(True, x / w, y / h)

    def _on_pointer_motion(self, _ctrl: Gtk.EventControllerMotion, x: float, y: float) -> None:
        w = max(float(self.get_width()), 1.0)
        h = max(float(self.get_height()), 1.0)
        self.set_hover_state(True, x / w, y / h)

    def _on_pointer_leave(self, _ctrl: Gtk.EventControllerMotion) -> None:
        self.set_hover_state(False)

    def _on_unmapped(self, _w: Gtk.Widget) -> None:
        if self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0

    def _ensure_ticker(self) -> None:
        if not self._animations_enabled():
            self._power = 0.0
            self._frame_tex = None
            self.queue_draw()
            return
        if self._tick_id == 0 and self.get_mapped():
            self._last_us = 0
            self._tick_id = self.add_tick_callback(self._on_tick)

    def _on_tick(self, _w: Gtk.Widget, frame_clock: Gdk.FrameClock) -> bool:
        if not self._animations_enabled():
            self._power = 0.0
            self._frame_tex = None
            self._tick_id = 0
            self.queue_draw()
            return GLib.SOURCE_REMOVE

        now_us = frame_clock.get_frame_time()
        dt = min(0.05, (now_us - self._last_us) / 1_000_000.0) if self._last_us > 0 else 0.016
        self._last_us = now_us

        follow = 1.0 - math.exp(-dt * 10.0)
        self._cursor_x += (self._target_x - self._cursor_x) * follow
        self._cursor_y += (self._target_y - self._cursor_y) * follow

        goal = 1.0 if self._hover_active else (0.25 if self._idle else 0.0)
        self._power += (goal - self._power) * (1.0 - math.exp(-dt * 4.5))

        self._rebuild_frame()
        self.queue_draw()

        settled = (
            abs(goal - self._power) < 0.004
            and abs(self._target_x - self._cursor_x) < 0.002
            and abs(self._target_y - self._cursor_y) < 0.002
        )
        if settled and not self._hover_active and goal == 0.0:
            self._power = 0.0
            self._frame_tex = None
            self._tick_id = 0
            self.queue_draw()
            return GLib.SOURCE_REMOVE
        if settled and goal == 0.0 and not self._idle:
            self._power = 0.0
            self._frame_tex = None
            self._tick_id = 0
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def _rebuild_frame(self) -> None:
        if (
            self._sharp_arr is None
            or self._blur_arr is None
            or self._grid_uv is None
            or self._power <= 0.003
        ):
            self._frame_tex = None
            return

        side = self._render_px
        ux, uy = self._grid_uv
        dx = ux - self._cursor_x
        dy = uy - self._cursor_y
        dist = np.hypot(dx, dy)

        inner = self._lens_size * max(0.05, 1.0 - self._lens_softness * 0.72)
        outer = self._lens_size * (1.0 + self._lens_softness * 0.85)
        t = np.clip((dist - inner) / max(outer - inner, 1e-4), 0.0, 1.0)
        smooth = t * t * (3.0 - 2.0 * t)
        mask = (1.0 - smooth) * self._power
        m3 = mask[..., None]

        # Blend sharp + soft-blurred mip inside lens radius
        blended = self._sharp_arr * (1.0 - m3) + self._blur_arr * m3

        # Localized radial R/G/B chromatic split driven by chroma prop
        if self._chroma > 0.001:
            shift = self._chroma * 0.056 * mask
            max_idx = side - 1
            iy, ix = np.indices((side, side))
            ox_px = np.round(dx * shift * max_idx).astype(np.int32)
            oy_px = np.round(dy * shift * max_idx).astype(np.int32)

            rx = np.clip(ix + ox_px, 0, max_idx)
            ry = np.clip(iy + oy_px, 0, max_idx)
            bx = np.clip(ix - ox_px, 0, max_idx)
            by = np.clip(iy - oy_px, 0, max_idx)

            out = blended.copy()
            out[..., 0] = blended[ry, rx, 0]
            out[..., 2] = blended[by, bx, 2]
            # Subtle specular glass lens rim around cursor hover circle
            rim = np.exp(-((dist - inner * 0.85) / max(inner * 0.35, 0.04)) ** 2) * 0.14 * self._power
            out[..., :3] = np.clip(out[..., :3] + rim[..., None] * blended[..., 3:4], 0.0, 1.0)
            out[..., 3] = np.maximum(
                blended[..., 3],
                0.5 * (blended[ry, rx, 3] + blended[by, bx, 3]) * mask,
            )
        else:
            out = blended

        rgba = np.clip(out * 255.0, 0.0, 255.0).astype(np.uint8)
        gbytes = GLib.Bytes.new(rgba.tobytes())
        self._frame_tex = Gdk.MemoryTexture.new(
            side, side, Gdk.MemoryFormat.R8G8B8A8, gbytes, side * 4
        )

    def do_measure(  # type: ignore[override]
        self,
        _orientation: Gtk.Orientation,
        _for_size: int,
    ) -> tuple[int, int, int, int]:
        return (self._display_px, self._display_px, -1, -1)

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        tex = self._frame_tex if self._frame_tex is not None else self._sharp_tex
        if tex is None:
            return
        w = float(self.get_width())
        h = float(self.get_height())
        if w <= 1.0 or h <= 1.0:
            return
        side = min(w, h)
        x = (w - side) * 0.5
        y = (h - side) * 0.5
        snapshot.append_texture(tex, Graphene.Rect().init(x, y, side, side))
