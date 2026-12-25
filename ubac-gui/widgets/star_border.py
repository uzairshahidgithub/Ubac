"""Native GTK4 port of React Bits <StarBorder /> animated glowing perimeter button."""

from __future__ import annotations

from dataclasses import dataclass
import math
import time

import cairo
import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, GLib, Graphene, Gtk  # noqa: E402

_BLEED = 48.0
_LAP_S = 0.9
_TAU = math.pi * 2.0


def _clamp(v: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, v))


def _wrap(v: float, total: float) -> float:
    if total <= 0.0:
        return 0.0
    return ((v % total) + total) % total


def _ease_cubic_io(t: float) -> float:
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((2.0 - 2.0 * t) ** 3) / 2.0


def _hex_to_rgb(color: str) -> tuple[float, float, float]:
    s = color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) >= 6:
        try:
            return (
                int(s[0:2], 16) / 255.0,
                int(s[2:4], 16) / 255.0,
                int(s[4:6], 16) / 255.0,
            )
        except ValueError:
            pass
    return (1.0, 1.0, 1.0)


def _mix_rgb(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
    t: float,
) -> tuple[float, float, float]:
    return (
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


@dataclass(frozen=True)
class _Segment:
    length: float
    x: float
    y: float
    dx: float
    dy: float
    angle: float | None


@dataclass(frozen=True)
class _Outline:
    r: float
    segments: tuple[_Segment, ...]
    total: float


@dataclass
class _Pulse:
    origin: float
    age: float = 0.0


def _build_outline(width: float, height: float, radius: float) -> _Outline:
    r = max(0.0, min(radius, width * 0.5, height * 0.5))
    arc = (math.pi * r) * 0.5
    across = max(0.0, width - 2.0 * r)
    down = max(0.0, height - 2.0 * r)
    segs = (
        _Segment(across, r, 0.0, 1.0, 0.0, None),
        _Segment(arc, width - r, r, 0.0, 0.0, -math.pi * 0.5),
        _Segment(down, width, r, 0.0, 1.0, None),
        _Segment(arc, width - r, height - r, 0.0, 0.0, 0.0),
        _Segment(across, width - r, height, -1.0, 0.0, None),
        _Segment(arc, r, height - r, 0.0, 0.0, math.pi * 0.5),
        _Segment(down, 0.0, height - r, 0.0, -1.0, None),
        _Segment(arc, r, r, 0.0, 0.0, math.pi),
    )
    total = max(1.0, sum(seg.length for seg in segs))
    return _Outline(r=r, segments=segs, total=total)


def _point_at(shape: _Outline, distance: float) -> tuple[float, float, float, float]:
    s = _wrap(distance, shape.total)
    for seg in shape.segments:
        if seg.length > 0.0 and s <= seg.length:
            if seg.angle is None:
                return (seg.x + seg.dx * s, seg.y + seg.dy * s, seg.dy, -seg.dx)
            ang = seg.angle + s / max(shape.r, 1e-4)
            nx = math.cos(ang)
            ny = math.sin(ang)
            return (seg.x + nx * shape.r, seg.y + ny * shape.r, nx, ny)
        s -= seg.length
    return (shape.r, 0.0, 0.0, -1.0)


def _project_point(shape: _Outline, px: float, py: float) -> float:
    best = float("inf")
    found = 0.0
    offset = 0.0
    for seg in shape.segments:
        if seg.length > 0.0:
            if seg.angle is None:
                s = _clamp((px - seg.x) * seg.dx + (py - seg.y) * seg.dy, 0.0, seg.length)
                x = seg.x + seg.dx * s
                y = seg.y + seg.dy * s
            else:
                ang = _wrap(math.atan2(py - seg.y, px - seg.x) - seg.angle, _TAU)
                if ang > math.pi * 0.5:
                    ang = 0.0 if ang > math.pi * 1.25 else (math.pi * 0.5)
                s = ang * shape.r
                x = seg.x + math.cos(seg.angle + ang) * shape.r
                y = seg.y + math.sin(seg.angle + ang) * shape.r
            d2 = (px - x) ** 2 + (py - y) ** 2
            if d2 < best:
                best = d2
                found = offset + s
        offset += seg.length
    return found


def _rounded_rect_path(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    rr = max(0.0, min(r, w * 0.5, h * 0.5))
    if rr <= 0.1:
        cr.rectangle(x, y, w, h)
        return
    cr.new_sub_path()
    cr.arc(x + w - rr, y + rr, rr, -math.pi * 0.5, 0.0)
    cr.arc(x + w - rr, y + h - rr, rr, 0.0, math.pi * 0.5)
    cr.arc(x + rr, y + h - rr, rr, math.pi * 0.5, math.pi)
    cr.arc(x + rr, y + rr, rr, math.pi, math.pi * 1.5)
    cr.close_path()


_STAR_BORDER_CSS_INSTALLED = False

_STAR_BORDER_CSS = """
button.ubac-star-border-btn,
button.ubac-star-border-btn.suggested-action,
button.ubac-star-border-btn.pill,
button.ubac-star-border-btn.suggested-action.pill,
button.ubac-star-border-btn:hover,
button.ubac-star-border-btn:active,
button.ubac-star-border-btn:focus,
button.ubac-star-border-btn:focus-visible,
button.ubac-star-border-btn.suggested-action.pill:focus-visible {
  background: transparent;
  background-color: transparent;
  background-image: none;
  border: 0;
  border-color: transparent;
  box-shadow: none;
  outline: 0;
  outline-style: none;
  outline-width: 0;
  margin: 0;
  padding: 0 32px;
  min-width: 184px;
  min-height: 44px;
  color: #fafafa;
  font-weight: 600;
  letter-spacing: 0.01em;
}
button.ubac-star-border-btn > label {
  color: #fafafa;
  font-weight: 600;
}
"""


def _ensure_star_border_css() -> None:
    global _STAR_BORDER_CSS_INSTALLED
    if _STAR_BORDER_CSS_INSTALLED:
        return
    display = Gdk.Display.get_default()
    if display is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_data(_STAR_BORDER_CSS.encode("utf-8"))
    Gtk.StyleContext.add_provider_for_display(
        display,
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_USER + 10,
    )
    _STAR_BORDER_CSS_INSTALLED = True


class StarBorderButton(Gtk.Button):
    """Native GTK4 port of React Bits <StarBorder /> button with orbiting star bloom."""

    def __init__(
        self,
        label: str = "Get Started",
        color: str = "#ffffff",
        trail_color: str = "#ffffff",
        duration: float = 4.0,
        direction: str = "clockwise",
        stars: int = 1,
        trail_length: float = 0.3,
        thickness: float = 1.0,
        radius: float = 12.0,
        glow: float = 0.6,
        hover: str = "lap",
        sparkle: bool = False,
        click_pulse: bool = True,
        theme: str = "dark",
    ) -> None:
        super().__init__(
            label=label,
            halign=Gtk.Align.CENTER,
            can_focus=True,
            receives_default=True,
        )
        _ensure_star_border_css()
        self.set_size_request(184, 44)
        self.set_overflow(Gtk.Overflow.VISIBLE)

        self._head_rgb = _hex_to_rgb(color)
        self._tail_rgb = _hex_to_rgb(trail_color or color)
        self._duration = max(0.3, float(duration))
        self._direction = -1.0 if direction == "counterclockwise" else 1.0
        self._stars = max(1, min(6, int(round(stars))))
        self._trail_length = _clamp(float(trail_length), 0.0, 1.0)
        self._thickness = max(0.5, float(thickness))
        self._radius = max(0.0, float(radius))
        self._glow = _clamp(float(glow), 0.0, 1.0)
        self._hover_mode = hover if hover in ("lap", "brighten", "reveal", "none") else "lap"
        self._sparkle = bool(sparkle)
        self._click_pulse = bool(click_pulse)
        self._is_light = theme == "light"

        self._surface_rgb = (1.0, 1.0, 1.0) if self._is_light else (0.047, 0.047, 0.059)  # #0c0c0f
        self._track_rgba = (0.094, 0.094, 0.106, 0.12) if self._is_light else (1.0, 1.0, 1.0, 0.14)

        self._phase = 140.0  # Starts along prominent top-left edge on first frame
        self._velocity = 0.0
        self._motion = 0.0
        self._lap = -1.0
        self._time = 0.0
        self._reveal = 0.0 if self._hover_mode == "reveal" else 1.0
        self._boost = 0.0
        self._flash = 0.0
        self._hovered = False
        self._focused = False
        self._pointer_x = 0.0
        self._pointer_y = 0.0
        self._pulses: list[_Pulse] = []

        self._tick_id = 0
        self._last_us = 0

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", self._on_pointer_enter)
        motion.connect("motion", self._on_pointer_motion)
        motion.connect("leave", self._on_pointer_leave)
        self.add_controller(motion)

        press = Gtk.GestureClick()
        press.set_button(1)
        press.connect("pressed", self._on_pressed)
        self.add_controller(press)

        self.connect("notify::has-focus", self._on_focus_changed)
        self.connect("map", self._on_mapped)
        self.connect("unmap", self._on_unmapped)

    @staticmethod
    def _animations_enabled() -> bool:
        try:
            return bool(Gtk.Settings.get_default().get_property("gtk-enable-animations"))
        except Exception:
            return True

    @property
    def star_phase(self) -> float:
        return self._phase

    def trigger_hover_lap(self) -> None:
        if self._hover_mode == "lap" and self._lap < 0.0 and self._animations_enabled():
            self._lap = 0.0
            self._ensure_ticker()

    def trigger_click_pulse(self, x: float | None = None, y: float | None = None) -> None:
        if not self._click_pulse or not self._animations_enabled():
            return
        w = max(4.0, float(self.get_width() or 184))
        h = max(4.0, float(self.get_height() or 44))
        shape = _build_outline(
            max(1.0, w - self._thickness),
            max(1.0, h - self._thickness),
            self._radius - self._thickness * 0.5,
        )
        origin = (
            _project_point(shape, x - self._thickness * 0.5, y - self._thickness * 0.5)
            if (x is not None and y is not None)
            else self._phase
        )
        self._pulses.append(_Pulse(origin=origin, age=0.0))
        if len(self._pulses) > 4:
            self._pulses.pop(0)
        self._flash = 1.0
        self._ensure_ticker()

    def _on_pointer_enter(self, _c: Gtk.EventControllerMotion, x: float, y: float) -> None:
        self._pointer_x = x
        self._pointer_y = y
        self._hovered = True
        if self._hover_mode == "reveal" and self._reveal < 0.15:
            w = max(4.0, float(self.get_width() or 184))
            h = max(4.0, float(self.get_height() or 44))
            shape = _build_outline(
                max(1.0, w - self._thickness),
                max(1.0, h - self._thickness),
                self._radius - self._thickness * 0.5,
            )
            self._phase = _project_point(shape, x - self._thickness * 0.5, y - self._thickness * 0.5)
            self._velocity = 0.0
        self.trigger_hover_lap()
        self._ensure_ticker()

    def _on_pointer_motion(self, _c: Gtk.EventControllerMotion, x: float, y: float) -> None:
        self._pointer_x = x
        self._pointer_y = y

    def _on_pointer_leave(self, _c: Gtk.EventControllerMotion) -> None:
        self._hovered = False
        self._ensure_ticker()

    def _on_pressed(self, _g: Gtk.GestureClick, _n: int, x: float, y: float) -> None:
        self.trigger_click_pulse(x, y)

    def _on_focus_changed(self, *_a: object) -> None:
        self._focused = self.has_focus()
        if self._focused:
            self.trigger_hover_lap()
        self._ensure_ticker()

    def _on_mapped(self, _w: Gtk.Widget) -> None:
        self._ensure_ticker()

    def _on_unmapped(self, _w: Gtk.Widget) -> None:
        if self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0

    def _ensure_ticker(self) -> None:
        if not self._animations_enabled():
            if self._tick_id != 0:
                self.remove_tick_callback(self._tick_id)
                self._tick_id = 0
            self.queue_draw()
            return
        if self._tick_id == 0 and self.get_mapped():
            self._last_us = 0
            self._tick_id = self.add_tick_callback(self._on_tick)

    def _on_tick(self, _w: Gtk.Widget, frame_clock: Gdk.FrameClock) -> bool:
        if not self.get_mapped() or not self._animations_enabled():
            self._tick_id = 0
            return GLib.SOURCE_REMOVE

        now_us = frame_clock.get_frame_time()
        dt = min(0.05, max(0.001, (now_us - self._last_us) / 1_000_000.0)) if self._last_us > 0 else 0.016
        self._last_us = now_us
        self._time += dt

        w = max(4.0, float(self.get_width() or 184))
        h = max(4.0, float(self.get_height() or 44))
        shape = _build_outline(
            max(1.0, w - self._thickness),
            max(1.0, h - self._thickness),
            self._radius - self._thickness * 0.5,
        )
        total = shape.total
        cruise = (self._direction * total) / self._duration
        engaged = self._hovered or self._focused

        reveal_target = 0.0 if (self._hover_mode == "reveal" and not engaged) else 1.0
        self._reveal += (reveal_target - self._reveal) * (
            1.0 - math.exp(-dt / (0.16 if reveal_target > self._reveal else 0.45))
        )
        boost_target = 1.0 if (self._hover_mode == "brighten" and engaged) else 0.0
        self._boost += (boost_target - self._boost) * (
            1.0 - math.exp(-dt / (0.18 if boost_target > self._boost else 0.50))
        )
        self._flash *= math.exp(-dt / 0.22)

        self._velocity += (cruise - self._velocity) * (1.0 - math.exp(-dt / 0.45))
        extra = 0.0
        if self._lap >= 0.0:
            before = _ease_cubic_io(min(1.0, self._lap / _LAP_S))
            self._lap += dt
            extra = (_ease_cubic_io(min(1.0, self._lap / _LAP_S)) - before) * total * self._direction
            if self._lap >= _LAP_S:
                self._lap = -1.0

        self._motion = self._velocity + extra / dt
        self._phase = _wrap(self._phase + self._velocity * dt + extra, total)

        for i in range(len(self._pulses) - 1, -1, -1):
            self._pulses[i].age += dt
            if self._pulses[i].age >= 0.65:
                self._pulses.pop(i)

        self.queue_draw()
        return GLib.SOURCE_CONTINUE

    # ------------------------------------------------------------------
    # Rendering (<StarBorder /> Surface + Bleed Light + Trail + Star Head)
    # ------------------------------------------------------------------
    def _draw_trail(
        self,
        cr: cairo.Context,
        shape: _Outline,
        head: float,
        length: float,
        sign: float,
        intensity: float,
        glow: float,
        tip: bool = True,
    ) -> None:
        if length < 0.5 or intensity <= 0.0:
            return
        steps = max(2, min(72, math.ceil(length / 3.0)))
        px, py, _nx, _ny = _point_at(shape, head)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        for i in range(1, steps + 1):
            nx_p, ny_p, _, _ = _point_at(shape, head - sign * length * (i / steps))
            u = 1.0 - (i - 0.5) / steps
            fade = u * u * intensity
            tone = _mix_rgb(self._tail_rgb, self._head_rgb, u)
            if not self._is_light:
                tone = _mix_rgb(tone, (1.0, 1.0, 1.0), (u ** 6) * 0.65)

            cr.set_line_cap(cairo.LINE_CAP_ROUND if (tip and i == 1) else cairo.LINE_CAP_BUTT)

            # Soft glow aura stroke
            cr.set_line_width(2.0 + 6.0 * glow)
            cr.set_source_rgba(tone[0], tone[1], tone[2], fade * (0.10 if self._is_light else 0.22) * glow)
            cr.move_to(px, py)
            cr.line_to(nx_p, ny_p)
            cr.stroke()

            # Crisp core perimeter stroke
            cr.set_line_width(self._thickness)
            cr.set_source_rgba(tone[0], tone[1], tone[2], min(1.0, fade))
            cr.move_to(px, py)
            cr.line_to(nx_p, ny_p)
            cr.stroke()

            px, py = nx_p, ny_p

    def _draw_head(
        self,
        cr: cairo.Context,
        x: float,
        y: float,
        intensity: float,
        glow: float,
        twinkle: float,
    ) -> None:
        if intensity <= 0.0:
            return
        tone = self._head_rgb
        reach = (12.0 + 40.0 * glow) * (0.6 if self._is_light else 1.0)
        strength = (0.08 if self._is_light else 0.44) * glow * intensity

        pat = cairo.RadialGradient(x, y, 0.0, x, y, reach)
        pat.add_color_stop_rgba(0.0, tone[0], tone[1], tone[2], min(1.0, strength))
        pat.add_color_stop_rgba(0.22, tone[0], tone[1], tone[2], min(1.0, strength * 0.42))
        pat.add_color_stop_rgba(0.55, tone[0], tone[1], tone[2], min(1.0, strength * 0.12))
        pat.add_color_stop_rgba(1.0, tone[0], tone[1], tone[2], 0.0)
        cr.set_source(pat)
        cr.arc(x, y, reach, 0.0, _TAU)
        cr.fill()

        # Hot star point right on the border
        core_r = (1.5 + self._thickness * 0.9) * (0.9 if self._is_light else 1.15)
        core = cairo.RadialGradient(x, y, 0.0, x, y, core_r * 2.2)
        c_col = tone if self._is_light else (1.0, 1.0, 1.0)
        core.add_color_stop_rgba(0.0, c_col[0], c_col[1], c_col[2], min(1.0, intensity))
        core.add_color_stop_rgba(0.45, tone[0], tone[1], tone[2], min(1.0, intensity * 0.65))
        core.add_color_stop_rgba(1.0, tone[0], tone[1], tone[2], 0.0)
        cr.set_source(core)
        cr.arc(x, y, core_r * 2.2, 0.0, _TAU)
        cr.fill()

        if self._sparkle:
            spike = (3.0 + 4.0 * glow + self._thickness * 1.5) * twinkle
            cr.set_line_width(0.9)
            cr.set_source_rgba(c_col[0], c_col[1], c_col[2], min(1.0, intensity * 0.9))
            cr.move_to(x - spike, y)
            cr.line_to(x + spike, y)
            cr.move_to(x, y - spike)
            cr.line_to(x, y + spike)
            cr.stroke()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        w = float(self.get_width())
        h = float(self.get_height())
        if w < 4.0 or h < 4.0:
            Gtk.Button.do_snapshot(self, snapshot)
            return

        # 1. Surface + outer bleed glow + animated border lights behind child text
        bounds = Graphene.Rect().init(-_BLEED, -_BLEED, w + _BLEED * 2.0, h + _BLEED * 2.0)
        cr = snapshot.append_cairo(bounds)

        shape_w = max(1.0, w - self._thickness)
        shape_h = max(1.0, h - self._thickness)
        shape_r = self._radius - self._thickness * 0.5
        shape = _build_outline(shape_w, shape_h, shape_r)
        total = shape.total
        spacing = total / self._stars

        glow = min(1.5, self._glow + 0.4 * self._boost)
        speed = abs(self._motion) if abs(self._motion) > 0.5 else (total / self._duration)
        sign = self._motion >= 0.0 and 1.0 or -1.0
        if not self._animations_enabled():
            speed = total / self._duration * 0.55
            sign = 1.0
        span = self._trail_length * self._duration
        length = min(speed * span, spacing * 0.92, total * 0.6)
        intensity = self._reveal * (1.0 + 0.4 * self._boost + 0.6 * self._flash)

        # Draw dark obsidian pill/rounded surface + resting track border
        sr, sg, sb = self._surface_rgb
        if self._hovered:
            sr = min(1.0, sr + 0.03)
            sg = min(1.0, sg + 0.03)
            sb = min(1.0, sb + 0.04)
        cr.set_source_rgba(sr, sg, sb, 0.96)
        _rounded_rect_path(cr, 0.0, 0.0, w, h, self._radius)
        cr.fill()

        # Subtle resting border hairline
        tr, tg, tb, ta = self._track_rgba
        cr.set_source_rgba(tr, tg, tb, ta)
        cr.set_line_width(self._thickness)
        _rounded_rect_path(cr, self._thickness * 0.5, self._thickness * 0.5, shape_w, shape_h, shape_r)
        cr.stroke()

        # Shift origin by thickness/2 so trails ride directly along the resting border ring
        cr.save()
        cr.translate(self._thickness * 0.5, self._thickness * 0.5)
        if not self._is_light:
            cr.set_operator(cairo.OPERATOR_ADD)

        ring = self._flash * (0.18 if self._is_light else 0.32) + self._boost * self._reveal * (
            0.07 if self._is_light else 0.12
        )
        if ring > 0.005:
            cr.set_line_width(self._thickness + 2.0 * glow)
            cr.set_source_rgba(self._head_rgb[0], self._head_rgb[1], self._head_rgb[2], min(1.0, ring))
            _rounded_rect_path(cr, 0.0, 0.0, shape_w, shape_h, shape_r)
            cr.stroke()

        for i in range(self._stars):
            head = self._phase + i * spacing
            self._draw_trail(cr, shape, head, length, sign, min(1.0, intensity), glow, tip=True)

        for pulse in self._pulses:
            prog = pulse.age / 0.65
            fade = (1.0 - prog) ** 2
            travel = (total * 0.5) * (1.0 - (1.0 - min(1.0, pulse.age / 0.5)) ** 2)
            tail = min(travel, total * 0.16)
            for way in (1.0, -1.0):
                front = pulse.origin + way * travel
                self._draw_trail(cr, shape, front, tail, way, fade, glow)
                px, py, _, _ = _point_at(shape, front)
                self._draw_head(cr, px, py, fade * 0.8, glow, 0.8)

        for i in range(self._stars):
            px, py, _, _ = _point_at(shape, self._phase + i * spacing)
            twinkle = 0.82 + 0.18 * math.sin(self._time * 6.1 + i * 2.3) * math.sin(
                self._time * 2.7 + i
            )
            self._draw_head(cr, px, py, min(1.3, intensity), glow, twinkle)

        cr.restore()

        # 2. Composite child label cleanly on top without duplicate theme button box bleed
        child = self.get_child()
        if child is not None:
            self.snapshot_child(child, snapshot)
        else:
            Gtk.Button.do_snapshot(self, snapshot)
