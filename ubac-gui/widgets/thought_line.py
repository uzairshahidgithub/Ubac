"""Native GTK4 port of React Bits <ThoughtLine /> for live Ubac installation progress.

Preserves the sparkle breath glyph, sweeping text shimmer, tabular-nums elapsed clock,
collapsible chevron toggle, progressive tick/pulse trace rows, and settle fold transition
while displaying clear action descriptions of what Ubac is installing and what runs next.
"""

from __future__ import annotations

import math
import time

import gi

gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

_BREATH_PERIOD_S = 1.6
_BREATH_DEPTH = 0.45
_SHIMMER_DURATION_S = 1.8
_GLYPH_DONE_ALPHA = 0.55


def _animations_enabled() -> bool:
    try:
        return bool(Gtk.Settings.get_default().get_property("gtk-enable-animations"))
    except Exception:
        return True


class _SparkleGlyph(Gtk.DrawingArea):
    """4-point crisp vector sparkle mark matching ThoughtLine's breathing glyph."""

    def __init__(self, size: int = 16) -> None:
        super().__init__(
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )
        self._size = size
        self._alpha = 1.0
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._on_draw)

    def set_glyph_alpha(self, alpha: float) -> None:
        self._alpha = max(0.0, min(1.0, float(alpha)))
        self.queue_draw()

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        rgba = self.get_color()
        cx = width * 0.5
        cy = height * 0.5
        r = min(width, height) * 0.44
        inner = r * 0.28

        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, rgba.alpha * self._alpha)
        cr.set_line_width(1.5)
        cr.set_line_cap(1)
        cr.set_line_join(1)

        # Primary 4-point sparkle
        cr.move_to(cx, cy - r)
        cr.curve_to(cx + inner * 0.35, cy - inner * 0.35, cx + inner * 0.35, cy - inner * 0.35, cx + r, cy)
        cr.curve_to(cx + inner * 0.35, cy + inner * 0.35, cx + inner * 0.35, cy + inner * 0.35, cx, cy + r)
        cr.curve_to(cx - inner * 0.35, cy + inner * 0.35, cx - inner * 0.35, cy + inner * 0.35, cx - r, cy)
        cr.curve_to(cx - inner * 0.35, cy - inner * 0.35, cx - inner * 0.35, cy - inner * 0.35, cx, cy - r)
        cr.close_path()
        cr.fill_preserve()
        cr.stroke()


class _ChevronGlyph(Gtk.DrawingArea):
    """Smoothly rotating disclosure chevron."""

    def __init__(self, expanded: bool = True, size: int = 14) -> None:
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._expanded = expanded
        self._angle = math.pi if expanded else 0.0
        self._alpha = 0.0
        self._rot_anim: Adw.TimedAnimation | None = None
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._on_draw)

    def set_has_trace(self, has_trace: bool) -> None:
        self._alpha = 0.58 if has_trace else 0.0
        self.queue_draw()

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        self._expanded = bool(expanded)
        target = math.pi if self._expanded else 0.0
        if animate and _animations_enabled():
            if self._rot_anim is not None:
                self._rot_anim.skip()
            t = Adw.CallbackAnimationTarget.new(lambda v: (setattr(self, "_angle", float(v)), self.queue_draw()))
            anim = Adw.TimedAnimation.new(self, self._angle, target, 200, t)
            anim.set_easing(Adw.Easing.EASE_OUT_CUBIC)
            self._rot_anim = anim
            anim.play()
        else:
            self._angle = target
            self.queue_draw()

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        if self._alpha <= 0.01:
            return
        rgba = self.get_color()
        cx = width * 0.5
        cy = height * 0.5
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(self._angle)
        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, rgba.alpha * self._alpha)
        cr.set_line_width(1.7)
        cr.set_line_cap(1)
        cr.set_line_join(1)
        cr.move_to(-3.8, -1.6)
        cr.line_to(0.0, 2.2)
        cr.line_to(3.8, -1.6)
        cr.stroke()
        cr.restore()


class _ShimmerHeadline(Gtk.Widget):
    """Headline label with sweeping linear-gradient sheen while working."""

    def __init__(self, text: str = "") -> None:
        super().__init__(halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        self._text = text
        self._working = True
        self._shimmer_pos = 0.0  # 0.0 .. 1.0 sweep
        self._opacity = 1.0
        self._layout: Pango.Layout | None = None

    @property
    def text(self) -> str:
        return self._text

    def set_text(self, value: str) -> None:
        if self._text != value:
            self._text = value
            self._layout = None
            self.queue_resize()
            self.queue_draw()

    def set_working(self, working: bool) -> None:
        self._working = bool(working)
        self._opacity = 1.0 if working else 0.78
        self.queue_draw()

    def set_shimmer_phase(self, pos: float) -> None:
        self._shimmer_pos = pos
        self.queue_draw()

    def _ensure_layout(self) -> Pango.Layout:
        if self._layout is None:
            layout = self.create_pango_layout(self._text)
            fd = self.get_pango_context().get_font_description()
            if fd is None:
                fd = Pango.FontDescription.from_string("Sans 11")
            else:
                fd = fd.copy()
            fd.set_weight(Pango.Weight.SEMIBOLD)
            fd.set_size(14 * Pango.SCALE)
            layout.set_font_description(fd)
            self._layout = layout
        return self._layout

    def do_measure(  # type: ignore[override]
        self,
        orientation: Gtk.Orientation,
        _for_size: int,
    ) -> tuple[int, int, int, int]:
        layout = self._ensure_layout()
        ink_w, ink_h = layout.get_pixel_size()
        if orientation == Gtk.Orientation.HORIZONTAL:
            return (max(20, ink_w), max(20, ink_w), -1, -1)
        return (max(20, ink_h), max(20, ink_h), -1, -1)

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        if not self._text:
            return
        w = float(max(1, self.get_width()))
        h = float(max(1, self.get_height()))
        layout = self._ensure_layout()
        _, lh = layout.get_pixel_size()
        y_off = max(0.0, (h - float(lh)) * 0.5)

        fg = self.get_color()
        base = Gdk.RGBA()
        base.red = fg.red
        base.green = fg.green
        base.blue = fg.blue
        base.alpha = fg.alpha * self._opacity

        if not self._working or not _animations_enabled():
            snapshot.save()
            snapshot.translate(Graphene.Point().init(0.0, y_off))
            snapshot.append_layout(layout, base)
            snapshot.restore()
            return

        # Mask the sweeping shimmer gradient strictly to the glyph silhouettes
        snapshot.push_mask(Gsk.MaskMode.ALPHA)
        snapshot.save()
        snapshot.translate(Graphene.Point().init(0.0, y_off))
        solid = Gdk.RGBA()
        solid.red = 1.0
        solid.green = 1.0
        solid.blue = 1.0
        solid.alpha = 1.0
        snapshot.append_layout(layout, solid)
        snapshot.restore()
        snapshot.pop()

        rect = Graphene.Rect().init(0.0, 0.0, w, h)
        mid = -0.35 + 1.70 * self._shimmer_pos
        s_lo = max(0.0, min(1.0, mid - 0.24))
        s_md = max(0.0, min(1.0, mid))
        s_hi = max(0.0, min(1.0, mid + 0.24))

        muted = Gdk.RGBA()
        muted.red = fg.red
        muted.green = fg.green
        muted.blue = fg.blue
        muted.alpha = fg.alpha * 0.84

        bright = Gdk.RGBA()
        bright.red = fg.red
        bright.green = fg.green
        bright.blue = fg.blue
        bright.alpha = fg.alpha

        stops = []
        if s_lo > 0.01:
            st = Gsk.ColorStop()
            st.offset = 0.0
            st.color = muted
            stops.append(st)
        st_lo = Gsk.ColorStop()
        st_lo.offset = s_lo
        st_lo.color = muted
        stops.append(st_lo)
        st_md = Gsk.ColorStop()
        st_md.offset = s_md
        st_md.color = bright
        stops.append(st_md)
        st_hi = Gsk.ColorStop()
        st_hi.offset = s_hi
        st_hi.color = muted
        stops.append(st_hi)
        if s_hi < 0.99:
            st_end = Gsk.ColorStop()
            st_end.offset = 1.0
            st_end.color = muted
            stops.append(st_end)

        snapshot.append_linear_gradient(
            rect,
            Graphene.Point().init(0.0, 0.0),
            Graphene.Point().init(w, h * 0.16),
            stops,
        )
        snapshot.pop()


class _StepMark(Gtk.DrawingArea):
    """Pulsing dot for the current step, switching to crisp checkmark when completed."""

    def __init__(self, size: int = 14) -> None:
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._done = False
        self._pulse_alpha = 1.0
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._on_draw)

    @property
    def is_done(self) -> bool:
        return self._done

    def set_done(self, done: bool) -> None:
        if self._done != done:
            self._done = bool(done)
            self.queue_draw()

    def set_pulse_alpha(self, alpha: float) -> None:
        if not self._done:
            self._pulse_alpha = max(0.3, min(1.0, float(alpha)))
            self.queue_draw()

    def _on_draw(self, _area: Gtk.DrawingArea, cr: object, width: int, height: int) -> None:
        cx = width * 0.5
        cy = height * 0.5
        rgba = self.get_color()
        if self._done:
            cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, rgba.alpha * 0.72)
            cr.set_line_width(1.8)
            cr.set_line_cap(1)
            cr.set_line_join(1)
            cr.move_to(cx - 3.6, cy + 0.3)
            cr.line_to(cx - 1.1, cy + 2.9)
            cr.line_to(cx + 3.8, cy - 2.6)
            cr.stroke()
        else:
            cr.set_source_rgba(0.0, 0.478, 1.0, self._pulse_alpha)
            cr.arc(cx, cy, 3.0, 0.0, 2.0 * math.pi)
            cr.fill()


class _TraceStepRow(Gtk.Box):
    """Single progressive trace item in InstallTraceWidget."""

    def __init__(self, text: str) -> None:
        super().__init__(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            halign=Gtk.Align.START,
        )
        self.mark = _StepMark(size=14)
        self.label = Gtk.Label(
            label=text,
            xalign=0,
            wrap=True,
            max_width_chars=44,
            css_classes=["ubac-thought-step"],
        )
        self.append(self.mark)
        self.append(self.label)

    def mark_done(self) -> None:
        self.mark.set_done(True)
        self.label.set_opacity(0.58)

    def mark_active(self) -> None:
        self.mark.set_done(False)
        self.label.set_opacity(1.0)


class InstallTraceWidget(Gtk.Box):
    """Live action trace modeled faithfully on React Bits <ThoughtLine /> without 'Thinking...' text."""

    def __init__(self, collapsible: bool = True, collapse_on_settle: bool = True) -> None:
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            css_classes=["ubac-thought-line"],
        )
        self._collapsible = collapsible
        self._collapse_on_settle = collapse_on_settle
        self._working = False
        self._open = True
        self._started_at = 0.0
        self._elapsed_s = 0.0
        self._tick_id = 0
        self._last_us = 0
        self._phase = 0.0

        self.step_rows: list[_TraceStepRow] = []

        # Collapsible head row (sparkle + sweeping action text + tabular clock + chevron)
        head_content = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
            halign=Gtk.Align.START,
            valign=Gtk.Align.CENTER,
        )
        self.sparkle = _SparkleGlyph(size=16)
        head_content.append(self.sparkle)

        self.headline = _ShimmerHeadline("Preparing Ubac setup")
        head_content.append(self.headline)

        self.timer_label = Gtk.Label(
            label="0.0s",
            xalign=0,
            css_classes=["ubac-thought-timer"],
        )
        head_content.append(self.timer_label)

        self.chevron = _ChevronGlyph(expanded=True, size=14)
        head_content.append(self.chevron)

        self.head_button = Gtk.Button(
            child=head_content,
            halign=Gtk.Align.START,
            css_classes=["flat", "ubac-thought-head"],
        )
        self.head_button.connect("clicked", lambda _b: self.toggle_open())
        self.append(self.head_button)

        # Collapsible progressive trace fold
        self.trace_revealer = Gtk.Revealer(
            transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN,
            transition_duration=300,
            reveal_child=True,
        )
        self._steps_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            margin_start=26,
            margin_top=6,
            margin_bottom=4,
        )
        self.trace_revealer.set_child(self._steps_box)
        self.append(self.trace_revealer)

        self.connect("unmap", self._on_unmapped)

    @property
    def is_working(self) -> bool:
        return self._working

    def begin(self, initial_action: str = "Starting installation") -> None:
        self.clear_steps()
        self._working = True
        self._open = True
        self._started_at = time.monotonic()
        self._elapsed_s = 0.0
        self.headline.set_text(initial_action)
        self.headline.set_working(True)
        self.timer_label.set_text("0.0s")
        self.timer_label.set_opacity(0.55)
        self.trace_revealer.set_reveal_child(True)
        self.chevron.set_expanded(True, animate=False)
        self._start_ticker()

    def clear_steps(self) -> None:
        while child := self._steps_box.get_first_child():
            self._steps_box.remove(child)
        self.step_rows.clear()
        self.chevron.set_has_trace(False)

    def push_step(self, headline_text: str, trace_text: str) -> None:
        """Advance current headline (what is running now) and append step to trace."""
        for row in self.step_rows:
            row.mark_done()
        self.headline.set_text(headline_text)
        new_row = _TraceStepRow(trace_text)
        new_row.mark_active()
        self._steps_box.append(new_row)
        self.step_rows.append(new_row)
        self.chevron.set_has_trace(True)
        if not self._open and self._working:
            self._open = True
            self.trace_revealer.set_reveal_child(True)
            self.chevron.set_expanded(True)

    def settle(self, done_headline: str = "Setup applied in") -> None:
        if not self._working and self.headline.text == done_headline:
            return
        self._working = False
        self._elapsed_s = max(0.0, time.monotonic() - self._started_at) if self._started_at else self._elapsed_s
        for row in self.step_rows:
            row.mark_done()
        self.headline.set_text(done_headline)
        self.headline.set_working(False)
        self.sparkle.set_glyph_alpha(_GLYPH_DONE_ALPHA)
        self.timer_label.set_text(f"{self._elapsed_s:.1f}s")
        self.timer_label.set_opacity(0.76)
        self._stop_ticker()
        if self._collapse_on_settle:
            self._open = False
            self.trace_revealer.set_reveal_child(False)
            self.chevron.set_expanded(False)

    def toggle_open(self) -> None:
        if not self._collapsible or not self.step_rows:
            return
        self._open = not self._open
        self.trace_revealer.set_reveal_child(self._open)
        self.chevron.set_expanded(self._open)

    def _start_ticker(self) -> None:
        if self._tick_id == 0:
            self._last_us = 0
            self._tick_id = self.add_tick_callback(self._on_tick)

    def _stop_ticker(self) -> None:
        if self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0

    def _on_unmapped(self, _w: Gtk.Widget) -> None:
        self._stop_ticker()

    def _on_tick(self, _w: Gtk.Widget, frame_clock: Gdk.FrameClock) -> bool:
        if not self._working:
            self._tick_id = 0
            return GLib.SOURCE_REMOVE

        now_us = frame_clock.get_frame_time()
        dt = min(0.05, (now_us - self._last_us) / 1_000_000.0) if self._last_us > 0 else 0.016
        self._last_us = now_us
        self._phase += dt

        self._elapsed_s = max(0.0, time.monotonic() - self._started_at)
        self.timer_label.set_text(f"{self._elapsed_s:.1f}s")

        if _animations_enabled():
            # Smooth breath cycle (1 - depth .. 1.0 over 1.6s)
            wave = 0.5 * (1.0 + math.sin(2.0 * math.pi * self._phase / _BREATH_PERIOD_S))
            alpha = (1.0 - _BREATH_DEPTH) + _BREATH_DEPTH * wave
            self.sparkle.set_glyph_alpha(alpha)
            shimmer_pos = (self._phase / _SHIMMER_DURATION_S) % 1.0
            self.headline.set_shimmer_phase(shimmer_pos)
            if self.step_rows:
                self.step_rows[-1].mark.set_pulse_alpha(0.45 + 0.55 * wave)
        else:
            self.sparkle.set_glyph_alpha(1.0)
            self.headline.set_shimmer_phase(0.5)
            if self.step_rows:
                self.step_rows[-1].mark.set_pulse_alpha(1.0)

        return GLib.SOURCE_CONTINUE
