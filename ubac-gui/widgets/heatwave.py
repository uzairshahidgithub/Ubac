"""Native GTK4 port of React Bits <Heatwave /> WebGL2 thermal-arc shader widget.

Renders the full GLSL ES 3.00 fragment shader via Gtk.GLArea + libepoxy when hardware/EGL
OpenGL ES is active, and seamlessly falls back to a vectorized NumPy software rasterizer
when running under GSK_RENDERER=cairo or headless/driverless environments.
"""

from __future__ import annotations

import ctypes
import math
import os
from dataclasses import dataclass

import numpy as np
import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, GLib, Graphene, Gtk  # noqa: E402

from theming import AccentGradientPair, ThemingHook  # noqa: E402

MAX_COLORS = 8
MAX_WAVES = 3
INTRO_SECONDS = 3.4
WAVE_SECONDS = 2.8
DEFAULT_HEATWAVE_COLORS: tuple[str, ...] = (
    "#2d1f7a",
    "#3d6df2",
    "#5eb8e8",
    "#cfe6ff",
    "#f6dfb2",
)

_VERTEX_SHADER = b"""#version 300 es
void main() {
  vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

_FRAGMENT_SHADER = b"""#version 300 es
precision highp float;

uniform vec2 uRes;
uniform float uTime;
uniform vec3 uColors[8];
uniform float uColorCount;
uniform vec4 uBackground;
uniform vec2 uOrigin;
uniform float uScale;
uniform float uAngle;
uniform float uSpacing;
uniform float uSpread;
uniform float uStretch;
uniform float uSharpness;
uniform float uHeat;
uniform float uFill;
uniform float uHaze;
uniform float uGrain;
uniform float uSeed;
uniform float uShimmer;
uniform float uFlow;
uniform vec4 uCursor;
uniform vec2 uDrag;
uniform vec2 uWaves[3];
uniform vec2 uIntro;
uniform float uFade;
uniform float uOpacity;
out vec4 outColor;

uint hashu(uint x) {
  x ^= x >> 16u; x *= 0x7feb352du;
  x ^= x >> 15u; x *= 0x846ca68bu;
  x ^= x >> 16u; return x;
}
float hash12(vec2 p) {
  ivec2 c = ivec2(floor(p));
  uint h = hashu(uint(c.x) * 0x9e3779b9u ^ hashu(uint(c.y) + 0x7f4a7c15u));
  return float(h) / 4294967295.0;
}
float speckle(vec2 p) {
  ivec2 c = ivec2(floor(p));
  uint h = hashu(uint(c.x) * 0x9e3779b9u ^ hashu(uint(c.y) + 0x7f4a7c15u + uint(uSeed) * 0x632be5abu));
  return float(h) / 4294967295.0;
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  float a = hash12(i);
  float b = hash12(i + vec2(1.0, 0.0));
  float c = hash12(i + vec2(0.0, 1.0));
  float d = hash12(i + vec2(1.0, 1.0));
  return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

vec4 ramp(float v) {
  float x = clamp(v, 0.0, 1.0) * uColorCount;
  vec3 c = vec3(0.0);
  float keep = 1.0;
  for (int i = 0; i < 8; i++) {
    if (float(i) >= uColorCount) break;
    float w = smoothstep(float(i), float(i) + 1.0, x);
    c = mix(c, uColors[i], w);
    keep *= 1.0 - w;
  }
  return vec4(c, 1.0 - keep);
}

float feather(float x, float w) {
  if (w <= 0.0) return 1.0;
  float t = clamp(min(x, 1.0 - x) / w, 0.0, 1.0);
  return t * t * t * (t * (t * 6.0 - 15.0) + 10.0);
}

void main() {
  vec2 R = max(uRes, vec2(1.0));
  vec2 uv = gl_FragCoord.xy / R;
  float t = uTime;

  vec2 P = (uv - uOrigin) * vec2(R.x / R.y, 1.0) * uScale;
  vec2 toCursor = P - uCursor.xy;
  float spot = dot(toCursor, toCursor);
  float near = exp(-spot / 0.035);
  P -= toCursor * uCursor.w * near + uDrag * exp(-spot / 0.07);
  if (uShimmer > 0.0) {
    vec2 drift = vec2(0.0, -uFlow);
    float n1 = noise(P * vec2(6.0, 4.0) + drift) + 0.5 * noise(P * vec2(13.0, 9.0) + drift * 1.7 + 17.0);
    float n2 = noise(P * vec2(5.0, 7.0) + drift * 1.3 + 31.0);
    P += uShimmer * vec2(0.02 * (n1 - 0.75), 0.01 * (n2 - 0.5));
  }
  float ca = cos(uAngle);
  float sa = sin(uAngle);
  P = vec2(ca * P.x - sa * P.y, sa * P.x + ca * P.y);
  vec2 Q = P * vec2(uStretch, 1.0);
  float r = length(Q);
  float th = atan(Q.x, Q.y);

  float rise = pow(max(r, 1e-4), 0.65) * 6.5;
  float u = rise / uSpacing - t * 0.15;
  float f = fract(u);

  float sp = f < 0.6 ? 0.5 * f / 0.6 : 0.5 + 0.5 * (f - 0.6) / 0.4;

  float ang = exp(-pow(abs(th) / (0.68 * uSpread), 2.4));
  float wave = pow(sin(3.14159265 * sp), (1.6 + 2.6 * (1.0 - ang)) * uSharpness);

  float amp = 0.55 + 0.10 * smoothstep(0.14, 0.28, r)
                   + 0.10 * smoothstep(0.28, 0.43, r)
                   + 0.13 * smoothstep(0.43, 0.63, r)
                   + 0.12 * smoothstep(0.63, 0.85, r);
  float core = smoothstep(0.02, 0.12, r);
  amp *= core;

  float floorv = uFill * smoothstep(0.45, 0.85, r);
  float v = amp * ang * mix(wave, 1.0, floorv);
  v += uHaze * exp(-pow(th / uSpread, 2.0)) * smoothstep(0.03, 0.3, r);
  v *= uHeat;

  for (int k = 0; k < 3; k++) {
    vec2 pulse = uWaves[k];
    if (pulse.y <= 0.0) continue;
    float band = rise - pulse.x;
    v += pulse.y * exp(-band * band / 0.2) * ang * core * mix(0.35, 1.0, wave);
  }
  v *= 1.0 + uCursor.z * near;
  v += uCursor.z * near * 0.05 * ang;
  v *= 1.0 - smoothstep(uIntro.x - 1.1, uIntro.x, rise);
  v += uIntro.y * exp(-pow((rise - uIntro.x + 0.45) / 0.4, 2.0)) * ang * core * mix(0.3, 1.0, wave) * 0.5;

  vec4 ink = ramp(v);
  ink *= feather(uv.x, uFade * 0.34) * feather(uv.y, uFade * 0.44);
  float speck = (speckle(gl_FragCoord.xy) - 0.5) * uGrain + (hash12(gl_FragCoord.xy) - 0.5) / 255.0;
  if (uBackground.a > 0.5) {
    vec3 col = ink.rgb + uBackground.rgb * (1.0 - ink.a) + speck;
    outColor = vec4(clamp(col, 0.0, 1.0), 1.0) * uOpacity;
    return;
  }
  vec3 col = ink.rgb + speck * ink.a;
  outColor = vec4(clamp(col, 0.0, ink.a), ink.a) * uOpacity;
}
"""


def _hex_to_rgb_float(hex_str: str) -> tuple[float, float, float]:
    s = hex_str.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) < 6:
        return (0.29, 0.23, 0.61)
    r = int(s[0:2], 16) / 255.0
    g = int(s[2:4], 16) / 255.0
    b = int(s[4:6], 16) / 255.0
    return (r, g, b)


def _clamp(v: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, v))


def _place_source(source: str, aspect: float) -> tuple[float, float, float, float]:
    if source == "top":
        return (0.5, 0.92, math.pi, 1.0)
    if source == "left":
        return (0.08, 0.5, math.pi / 2.0, 1.0 / max(aspect, 1e-3))
    if source == "right":
        return (0.92, 0.5, -math.pi / 2.0, 1.0 / max(aspect, 1e-3))
    if source == "center":
        return (0.5, 0.5, 0.0, 1.84)
    return (0.5, 0.08, 0.0, 1.0)


@dataclass
class _WavePulse:
    start: float
    strength: float


class _EpoxyGLBindings:
    """Lazy ctypes bindings onto libepoxy's resolved GLES3 function pointers."""

    _GL_VERTEX_SHADER = 0x8B31
    _GL_FRAGMENT_SHADER = 0x8B30
    _GL_COMPILE_STATUS = 0x8B81
    _GL_LINK_STATUS = 0x8B82
    _GL_TRIANGLES = 0x0004
    _GL_BLEND = 0x0BE2
    _GL_COLOR_BUFFER_BIT = 0x00004000

    def __init__(self) -> None:
        self._lib = ctypes.CDLL("libepoxy.so.0")
        c_uint = ctypes.c_uint
        c_int = ctypes.c_int
        c_float = ctypes.c_float
        c_char_p = ctypes.c_char_p
        c_void_p = ctypes.c_void_p

        self.glCreateShader = self._fn("epoxy_glCreateShader", c_uint, c_uint)
        self.glShaderSource = self._fn(
            "epoxy_glShaderSource", None, c_uint, c_int, ctypes.POINTER(c_char_p), ctypes.POINTER(c_int)
        )
        self.glCompileShader = self._fn("epoxy_glCompileShader", None, c_uint)
        self.glGetShaderiv = self._fn("epoxy_glGetShaderiv", None, c_uint, c_uint, ctypes.POINTER(c_int))
        self.glDeleteShader = self._fn("epoxy_glDeleteShader", None, c_uint)

        self.glCreateProgram = self._fn("epoxy_glCreateProgram", c_uint)
        self.glAttachShader = self._fn("epoxy_glAttachShader", None, c_uint, c_uint)
        self.glLinkProgram = self._fn("epoxy_glLinkProgram", None, c_uint)
        self.glGetProgramiv = self._fn("epoxy_glGetProgramiv", None, c_uint, c_uint, ctypes.POINTER(c_int))
        self.glDeleteProgram = self._fn("epoxy_glDeleteProgram", None, c_uint)
        self.glUseProgram = self._fn("epoxy_glUseProgram", None, c_uint)

        self.glGetUniformLocation = self._fn("epoxy_glGetUniformLocation", c_int, c_uint, c_char_p)
        self.glUniform1f = self._fn("epoxy_glUniform1f", None, c_int, c_float)
        self.glUniform2f = self._fn("epoxy_glUniform2f", None, c_int, c_float, c_float)
        self.glUniform4f = self._fn("epoxy_glUniform4f", None, c_int, c_float, c_float, c_float, c_float)
        self.glUniform2fv = self._fn("epoxy_glUniform2fv", None, c_int, c_int, ctypes.POINTER(c_float))
        self.glUniform3fv = self._fn("epoxy_glUniform3fv", None, c_int, c_int, ctypes.POINTER(c_float))

        self.glGenVertexArrays = self._fn("epoxy_glGenVertexArrays", None, c_int, ctypes.POINTER(c_uint))
        self.glBindVertexArray = self._fn("epoxy_glBindVertexArray", None, c_uint)
        self.glDeleteVertexArrays = self._fn("epoxy_glDeleteVertexArrays", None, c_int, ctypes.POINTER(c_uint))

        self.glViewport = self._fn("epoxy_glViewport", None, c_int, c_int, c_int, c_int)
        self.glDisable = self._fn("epoxy_glDisable", None, c_uint)
        self.glClearColor = self._fn("epoxy_glClearColor", None, c_float, c_float, c_float, c_float)
        self.glClear = self._fn("epoxy_glClear", None, c_uint)
        self.glDrawArrays = self._fn("epoxy_glDrawArrays", None, c_uint, c_int, c_int)

    def _fn(self, sym: str, restype: object, *argtypes: object) -> object:
        addr = ctypes.c_void_p.in_dll(self._lib, sym).value
        if not addr:
            raise RuntimeError(f"Unresolved epoxy GL function: {sym}")
        proto = ctypes.CFUNCTYPE(restype, *argtypes)
        return proto(addr)


class _HeatwaveState:
    """Shared interactive + temporal simulation state matching React Bits <Heatwave />."""

    def __init__(
        self,
        colors: tuple[str, ...],
        source: str,
        spacing: float,
        spread: float,
        stretch: float,
        sharpness: float,
        heat: float,
        fill: float,
        haze: float,
        shimmer: float,
        speed: float,
        grain: float,
        fade: float,
        opacity: float,
        intro: bool,
        mouse_interaction: bool,
        mouse_strength: float,
        click_wave: bool,
        tilt: float,
    ) -> None:
        self.colors = tuple(colors[:MAX_COLORS]) or DEFAULT_HEATWAVE_COLORS
        self.color_rgb = np.array([_hex_to_rgb_float(c) for c in self.colors], dtype=np.float32)
        self.bg_rgba: tuple[float, float, float, float] = (0.04, 0.05, 0.09, 1.0)
        self.source = source if source in {"bottom", "top", "left", "right", "center"} else "bottom"
        self.tilt = _clamp(tilt, -180.0, 180.0)
        self.spacing = _clamp(spacing, 0.2, 4.0)
        self.spread = _clamp(spread, 0.1, 6.0)
        self.stretch = _clamp(stretch, 0.25, 4.0)
        self.sharpness = _clamp(sharpness, 0.1, 6.0)
        self.heat = _clamp(heat, 0.0, 4.0)
        self.fill = _clamp(fill, 0.0, 1.0)
        self.haze = _clamp(haze, 0.0, 1.0)
        self.shimmer = _clamp(shimmer, 0.0, 2.0)
        self.speed = _clamp(speed, -10.0, 10.0)
        self.grain = _clamp(grain, 0.0, 1.0)
        self.fade = _clamp(fade, 0.0, 1.0)
        self.opacity = _clamp(opacity, 0.0, 1.0)
        self.intro_enabled = intro
        self.mouse_interaction = mouse_interaction
        self.mouse_strength = _clamp(mouse_strength, 0.0, 3.0)
        self.click_wave = click_wave
        self.paused = False

        self.time = 1.65 if not intro else 0.0
        self.flow = 0.0
        self.clock = 0.0
        self.frame = 0
        self.surge = 0.0
        self.intro = 0.0 if intro else (INTRO_SECONDS + 1.0)

        self.pointer_nx = 0.5
        self.pointer_ny = 0.5
        self.pointer_inside = False
        self.pointer_placed = False
        self.cursor_x = 0.5
        self.cursor_y = 0.5
        self.cursor_glow = 0.0
        self.cursor_energy = 0.0
        self.trail_x = 0.5
        self.trail_y = 0.5
        self.drag_x = 0.0
        self.drag_y = 0.0
        self.waves: list[_WavePulse] = []

    def set_colors(self, colors: tuple[str, ...]) -> None:
        self.colors = tuple(colors[:MAX_COLORS]) or DEFAULT_HEATWAVE_COLORS
        self.color_rgb = np.array([_hex_to_rgb_float(c) for c in self.colors], dtype=np.float32)
        self.bg_rgba: tuple[float, float, float, float] = (0.04, 0.05, 0.09, 1.0)

    def advance(self, dt: float, width: float, height: float, animations_enabled: bool) -> bool:
        moving = not self.paused and animations_enabled
        if moving:
            self.clock += dt
            self.frame = (self.frame + 1) % 4096
            self.intro += dt
            self.surge *= math.exp(-dt / 0.6)
            self.time += dt * self.speed * (1.0 + self.surge * 2.5)
            self.flow += dt * (0.7 + abs(self.speed) * 0.3)
            self.waves = [w for w in self.waves if (self.clock - w.start) < WAVE_SECONDS]
        else:
            if self.intro < INTRO_SECONDS:
                self.intro = INTRO_SECONDS + 1.0
            if not animations_enabled:
                self.time = max(self.time, 2.1)

        active = self.mouse_interaction and self.pointer_inside and animations_enabled
        glow_goal = 1.0 if active else 0.0
        if dt > 0.0:
            if active:
                px = self.pointer_nx
                py = 1.0 - self.pointer_ny
                follow = 1.0 - math.exp(-dt / 0.06)
                sx = (px - self.cursor_x) * follow
                sy = (py - self.cursor_y) * follow
                self.cursor_x += sx
                self.cursor_y += sy
                aspect = max(width, 1.0) / max(height, 1.0)
                pace = math.hypot(sx * aspect, sy) / max(dt, 1e-4)
                self.cursor_energy += (min(1.0, pace * 0.8) - self.cursor_energy) * (1.0 - math.exp(-dt / 0.25))
            else:
                self.cursor_energy *= math.exp(-dt / 0.4)

            lag = 1.0 - math.exp(-dt / 0.22)
            self.trail_x += (self.cursor_x - self.trail_x) * lag
            self.trail_y += (self.cursor_y - self.trail_y) * lag
            limit = 0.035 * min(self.mouse_strength, 2.0) * self.cursor_glow
            aspect = max(width, 1.0) / max(height, 1.0)
            pull_x = (self.cursor_x - self.trail_x) * 0.7
            pull_y = (self.cursor_y - self.trail_y) * 0.7
            pull = math.hypot(pull_x * aspect, pull_y)
            scale = (limit / pull) if pull > limit and pull > 1e-6 else 1.0
            self.drag_x = pull_x * scale
            self.drag_y = pull_y * scale
            self.cursor_glow += (glow_goal - self.cursor_glow) * (
                1.0 - math.exp(-dt / (0.3 if active else 0.55))
            )

        settling = (
            math.hypot(self.cursor_x - self.trail_x, self.cursor_y - self.trail_y) > 0.0005
            or self.cursor_energy > 0.002
            or abs(glow_goal - self.cursor_glow) > 0.002
        )
        return moving or settling


class _HeatwaveSoftwareCanvas(Gtk.Widget):
    """Vectorized NumPy software renderer for Cairo/Xvfb fallback & static snapshots."""

    def __init__(self, state: _HeatwaveState) -> None:
        super().__init__(hexpand=True, vexpand=True, can_target=False, can_focus=False)
        self._state = state
        self._cached_grid_shape: tuple[int, int] | None = None
        self._grid_uv: tuple[np.ndarray, np.ndarray] | None = None

    @staticmethod
    def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
        t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    @staticmethod
    def _feather(x: np.ndarray, w: float) -> np.ndarray:
        if w <= 0.0:
            return np.ones_like(x, dtype=np.float32)
        t = np.clip(np.minimum(x, 1.0 - x) / w, 0.0, 1.0)
        return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)

    def _render_texture(self, width: float, height: float) -> Gdk.Texture:
        aspect = max(width, 1.0) / max(height, 1.0)
        gw = 240
        gh = max(120, min(220, round(gw / max(aspect, 0.4))))

        if self._cached_grid_shape != (gw, gh) or self._grid_uv is None:
            xs = (np.arange(gw, dtype=np.float32) + 0.5) / gw
            ys = 1.0 - (np.arange(gh, dtype=np.float32) + 0.5) / gh
            uvx, uvy = np.meshgrid(xs, ys)
            self._grid_uv = (uvx, uvy)
            self._cached_grid_shape = (gw, gh)
        uvx, uvy = self._grid_uv

        s = self._state
        ox, oy, base_angle, base_scale = _place_source(s.source, aspect)
        angle = base_angle + math.radians(s.tilt)
        px = (uvx - ox) * aspect * base_scale
        py = (uvy - oy) * base_scale

        lens = s.cursor_glow * min(0.3, 0.1 * s.mouse_strength)
        warmth = s.cursor_glow * s.mouse_strength * (0.28 + 0.5 * s.cursor_energy)
        ucx = (s.cursor_x - ox) * aspect * base_scale
        ucy = (s.cursor_y - oy) * base_scale
        tcx = px - ucx
        tcy = py - ucy
        spot = tcx * tcx + tcy * tcy
        near = np.exp(-spot / 0.035)
        drag_exp = np.exp(-spot / 0.07)
        px = px - tcx * lens * near - (s.drag_x * aspect * base_scale) * drag_exp
        py = py - tcy * lens * near - (s.drag_y * base_scale) * drag_exp

        ca = math.cos(angle)
        sa = math.sin(angle)
        rx = ca * px - sa * py
        ry = sa * px + ca * py
        qx = rx * (0.68 / s.stretch)
        qy = ry
        r = np.hypot(qx, qy)
        th = np.arctan2(qx, qy)

        rise = np.power(np.maximum(r, 1e-4), 0.65) * 6.5
        u = rise / s.spacing - s.time * 0.15
        f = np.mod(u, 1.0)
        sp = np.where(f < 0.6, 0.5 * f / 0.6, 0.5 + 0.5 * (f - 0.6) / 0.4)

        ang = np.exp(-np.power(np.abs(th) / (0.68 * s.spread), 2.4))
        wave = np.power(np.maximum(0.0, np.sin(math.pi * sp)), (1.6 + 2.6 * (1.0 - ang)) * s.sharpness)

        amp = (
            0.55
            + 0.10 * self._smoothstep(0.14, 0.28, r)
            + 0.10 * self._smoothstep(0.28, 0.43, r)
            + 0.13 * self._smoothstep(0.43, 0.63, r)
            + 0.12 * self._smoothstep(0.63, 0.85, r)
        )
        core = self._smoothstep(0.02, 0.12, r)
        amp *= core

        floorv = s.fill * self._smoothstep(0.45, 0.85, r)
        v = amp * ang * (wave + (1.0 - wave) * floorv)
        v += (s.haze * 0.1) * np.exp(-np.power(th / s.spread, 2.0)) * self._smoothstep(0.03, 0.3, r)
        v *= s.heat

        for pulse in s.waves:
            age = s.clock - pulse.start
            life = _clamp(1.0 - age / WAVE_SECONDS, 0.0, 1.0)
            if life <= 0.0:
                continue
            strength = 0.7 * (life ** 1.6) * pulse.strength
            band = rise - (-0.4 + age * 3.8)
            v += strength * np.exp(-band * band / 0.2) * ang * core * (0.35 + 0.65 * wave)

        v *= 1.0 + warmth * near
        v += warmth * near * 0.05 * ang

        ramp_t = _clamp(s.intro / INTRO_SECONDS, 0.0, 1.0)
        eased = 1.0 - (1.0 - ramp_t) ** 2
        intro_x = 1000.0 if ramp_t >= 1.0 else (-0.6 + eased * 10.6)
        intro_y = 0.0 if ramp_t >= 1.0 else (1.0 - eased)
        v *= 1.0 - self._smoothstep(intro_x - 1.1, intro_x, rise)
        if intro_y > 0.0:
            v += intro_y * np.exp(-((rise - intro_x + 0.45) / 0.4) ** 2) * ang * core * (0.3 + 0.7 * wave) * 0.5

        # Ramp palette interpolation
        n_colors = len(s.color_rgb)
        x_ramp = np.clip(v, 0.0, 1.0) * float(n_colors)
        col = np.zeros((gh, gw, 3), dtype=np.float32)
        keep = np.ones((gh, gw), dtype=np.float32)
        for i in range(n_colors):
            w = self._smoothstep(float(i), float(i) + 1.0, x_ramp)
            w3 = w[..., None]
            col = col * (1.0 - w3) + s.color_rgb[i] * w3
            keep *= 1.0 - w
        alpha = 1.0 - keep

        fade_mask = self._feather(uvx, s.fade * 0.34) * self._feather(uvy, s.fade * 0.44)
        alpha = np.clip(alpha * fade_mask * s.opacity, 0.0, 1.0)
        col = np.clip(col * fade_mask[..., None] * s.opacity, 0.0, 1.0)

        if s.grain > 0.0:
            rng = np.random.default_rng(s.frame + 17)
            noise_grain = (rng.random((gh, gw), dtype=np.float32) - 0.5) * (s.grain * 0.14)
            col = np.clip(col + noise_grain[..., None] * alpha[..., None], 0.0, 1.0)

        # Deep MacBook obsidian / soft silver substrate behind luminous thermal arcs
        pair = self._state.bg_rgba
        bg_r, bg_g, bg_b, bg_a = pair
        col = np.clip(col + np.array([bg_r, bg_g, bg_b], dtype=np.float32) * (1.0 - alpha[..., None]), 0.0, 1.0)
        out_alpha = np.ones((gh, gw), dtype=np.float32) if bg_a > 0.5 else alpha

        rgba = np.empty((gh, gw, 4), dtype=np.uint8)
        rgba[..., :3] = np.clip(col * 255.0, 0.0, 255.0).astype(np.uint8)
        rgba[..., 3] = np.clip(out_alpha * 255.0, 0.0, 255.0).astype(np.uint8)
        gbytes = GLib.Bytes.new(rgba.tobytes())
        return Gdk.MemoryTexture.new(gw, gh, Gdk.MemoryFormat.R8G8B8A8, gbytes, gw * 4)

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:  # type: ignore[override]
        w = float(self.get_width())
        h = float(self.get_height())
        if w <= 2.0 or h <= 2.0:
            return
        tex = self._render_texture(w, h)
        snapshot.append_texture(tex, Graphene.Rect().init(0.0, 0.0, w, h))


class HeatwaveBackdrop(Gtk.Box):
    """Adaptive native GTK4 <Heatwave /> backdrop supporting GLES3 shaders and Cairo fallback."""

    def __init__(
        self,
        theming: ThemingHook,
        colors: tuple[str, ...] = DEFAULT_HEATWAVE_COLORS,
        source: str = "bottom",
        spacing: float = 1.0,
        spread: float = 1.0,
        stretch: float = 1.0,
        sharpness: float = 1.0,
        heat: float = 1.0,
        fill: float = 0.3,
        haze: float = 0.25,
        shimmer: float = 0.0,
        speed: float = 1.0,
        grain: float = 0.25,
        fade: float = 0.22,
        opacity: float = 1.0,
        intro: bool = True,
        mouse_interaction: bool = True,
        mouse_strength: float = 1.0,
        click_wave: bool = True,
        tilt: float = 0.0,
    ) -> None:
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            hexpand=True,
            vexpand=True,
            can_target=False,
            can_focus=False,
        )
        self._theming = theming
        self._cached_pair: AccentGradientPair | None = None
        self._state = _HeatwaveState(
            colors=colors,
            source=source,
            spacing=spacing,
            spread=spread,
            stretch=stretch,
            sharpness=sharpness,
            heat=heat,
            fill=fill,
            haze=haze,
            shimmer=shimmer,
            speed=speed,
            grain=grain,
            fade=fade,
            opacity=opacity,
            intro=intro,
            mouse_interaction=mouse_interaction,
            mouse_strength=mouse_strength,
            click_wave=click_wave,
            tilt=tilt,
        )

        self._tick_id = 0
        self._last_us = 0
        self._gl: _EpoxyGLBindings | None = None
        self._gl_program = 0
        self._gl_vao = 0
        self._gl_uniforms: dict[str, int] = {}
        self._gl_area: Gtk.GLArea | None = None

        self._stack = Gtk.Stack(hexpand=True, vexpand=True)
        self.append(self._stack)

        self._sw_canvas = _HeatwaveSoftwareCanvas(self._state)
        self._stack.add_named(self._sw_canvas, "software")

        prefer_software = os.environ.get("GSK_RENDERER", "").lower() == "cairo" or os.environ.get(
            "UBAC_SOFTWARE_SHADERS"
        ) == "1"
        if not prefer_software:
            try:
                self._gl = _EpoxyGLBindings()
                area = Gtk.GLArea(use_es=True, hexpand=True, vexpand=True, can_target=False)
                area.set_auto_render(True)
                area.set_required_version(3, 0)
                area.connect("realize", self._on_gl_realize)
                area.connect("unrealize", self._on_gl_unrealize)
                area.connect("render", self._on_gl_render)
                self._gl_area = area
                self._stack.add_named(area, "gl")
                self._stack.set_visible_child_name("gl")
            except Exception:
                self._gl = None
                self._gl_area = None
                self._stack.set_visible_child_name("software")
        else:
            self._stack.set_visible_child_name("software")

        self.connect("map", self._on_mapped)
        self.connect("unmap", self._on_unmapped)

    @property
    def current_gradient_pair(self) -> AccentGradientPair:
        if self._cached_pair is None:
            self.refresh_from_theme()
        assert self._cached_pair is not None
        return self._cached_pair

    def refresh_from_theme(self, accent_override: str | None = None) -> AccentGradientPair:
        pair = self._theming.resolve_accent_gradient_pair(accent_override=accent_override)
        self._cached_pair = pair
        self._state.bg_rgba = (0.04, 0.05, 0.09, 1.0) if pair.is_dark else (0.10, 0.12, 0.19, 1.0)
        self.queue_draw()
        return pair

    def handle_pointer_move(self, x: float, y: float) -> None:
        w = max(float(self.get_width()), 1.0)
        h = max(float(self.get_height()), 1.0)
        nx = _clamp(x / w, 0.0, 1.0)
        ny = _clamp(y / h, 0.0, 1.0)
        if not self._state.pointer_placed and self._state.cursor_glow < 0.05:
            self._state.cursor_x = nx
            self._state.cursor_y = 1.0 - ny
            self._state.trail_x = nx
            self._state.trail_y = 1.0 - ny
        self._state.pointer_nx = nx
        self._state.pointer_ny = ny
        self._state.pointer_inside = True
        self._state.pointer_placed = True
        self._wake_ticker()

    def handle_pointer_leave(self) -> None:
        self._state.pointer_inside = False
        self._state.pointer_placed = False
        self._wake_ticker()

    def trigger_click_wave(self) -> None:
        if not self._state.mouse_interaction or not self._state.click_wave:
            return
        if not self._theming.animations_enabled():
            return
        self._state.surge = min(1.5, self._state.surge + 1.0)
        strength = min(1.5, 0.5 + 0.5 * self._state.mouse_strength)
        self._state.waves.append(_WavePulse(start=self._state.clock, strength=strength))
        while len(self._state.waves) > MAX_WAVES:
            self._state.waves.pop(0)
        self._wake_ticker()

    def _on_mapped(self, _w: Gtk.Widget) -> None:
        self.refresh_from_theme()
        self._wake_ticker()

    def _on_unmapped(self, _w: Gtk.Widget) -> None:
        if self._tick_id != 0:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0

    def _wake_ticker(self) -> None:
        if self._tick_id == 0 and self.get_mapped():
            self._last_us = 0
            self._tick_id = self.add_tick_callback(self._on_tick)

    def _on_tick(self, _w: Gtk.Widget, frame_clock: Gdk.FrameClock) -> bool:
        if not self.get_mapped():
            self._tick_id = 0
            return GLib.SOURCE_REMOVE
        now_us = frame_clock.get_frame_time()
        dt = min(0.05, (now_us - self._last_us) / 1_000_000.0) if self._last_us > 0 else 0.016
        self._last_us = now_us

        w = float(self.get_width() or 700)
        h = float(self.get_height() or 500)
        keep_going = self._state.advance(dt, w, h, self._theming.animations_enabled())
        if self._stack.get_visible_child_name() == "gl" and self._gl_area is not None:
            self._gl_area.queue_render()
        else:
            self._sw_canvas.queue_draw()

        if not keep_going:
            self._tick_id = 0
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    # ------------------------------------------------------------------
    # Hardware Gtk.GLArea GLSL Path (libepoxy)
    # ------------------------------------------------------------------
    def _compile_shader(self, gl: _EpoxyGLBindings, stype: int, src: bytes) -> int:
        shader = int(gl.glCreateShader(stype))
        if not shader:
            return 0
        c_src = ctypes.c_char_p(src)
        c_len = ctypes.c_int(len(src))
        gl.glShaderSource(shader, 1, ctypes.byref(c_src), ctypes.byref(c_len))
        gl.glCompileShader(shader)
        status = ctypes.c_int(0)
        gl.glGetShaderiv(shader, gl._GL_COMPILE_STATUS, ctypes.byref(status))
        if status.value == 0:
            gl.glDeleteShader(shader)
            return 0
        return shader

    def _on_gl_realize(self, area: Gtk.GLArea) -> None:
        if self._gl is None:
            self._stack.set_visible_child_name("software")
            return
        area.make_current()
        if area.get_error() is not None:
            self._stack.set_visible_child_name("software")
            return
        gl = self._gl
        vs = self._compile_shader(gl, gl._GL_VERTEX_SHADER, _VERTEX_SHADER)
        fs = self._compile_shader(gl, gl._GL_FRAGMENT_SHADER, _FRAGMENT_SHADER)
        prog = int(gl.glCreateProgram()) if (vs and fs) else 0
        if not prog:
            if vs:
                gl.glDeleteShader(vs)
            if fs:
                gl.glDeleteShader(fs)
            self._stack.set_visible_child_name("software")
            return
        gl.glAttachShader(prog, vs)
        gl.glAttachShader(prog, fs)
        gl.glLinkProgram(prog)
        gl.glDeleteShader(vs)
        gl.glDeleteShader(fs)

        linked = ctypes.c_int(0)
        gl.glGetProgramiv(prog, gl._GL_LINK_STATUS, ctypes.byref(linked))
        if linked.value == 0:
            gl.glDeleteProgram(prog)
            self._stack.set_visible_child_name("software")
            return

        vao = ctypes.c_uint(0)
        gl.glGenVertexArrays(1, ctypes.byref(vao))
        self._gl_program = prog
        self._gl_vao = int(vao.value)

        uniform_names = (
            "uRes",
            "uTime",
            "uColors",
            "uColorCount",
            "uBackground",
            "uOrigin",
            "uScale",
            "uAngle",
            "uSpacing",
            "uSpread",
            "uStretch",
            "uSharpness",
            "uHeat",
            "uFill",
            "uHaze",
            "uGrain",
            "uSeed",
            "uShimmer",
            "uFlow",
            "uCursor",
            "uDrag",
            "uWaves",
            "uIntro",
            "uFade",
            "uOpacity",
        )
        self._gl_uniforms = {
            name: int(gl.glGetUniformLocation(prog, name.encode("ascii")))
            for name in uniform_names
        }

    def _on_gl_unrealize(self, area: Gtk.GLArea) -> None:
        if self._gl is None:
            return
        try:
            area.make_current()
        except Exception:
            return
        gl = self._gl
        if self._gl_vao:
            vao = ctypes.c_uint(self._gl_vao)
            gl.glDeleteVertexArrays(1, ctypes.byref(vao))
            self._gl_vao = 0
        if self._gl_program:
            gl.glDeleteProgram(self._gl_program)
            self._gl_program = 0

    def _on_gl_render(self, area: Gtk.GLArea, _ctx: object) -> bool:
        if self._gl is None or not self._gl_program:
            self._stack.set_visible_child_name("software")
            return True
        gl = self._gl
        scale = max(1, int(area.get_scale_factor() or 1))
        w = max(1, int(area.get_width()) * scale)
        h = max(1, int(area.get_height()) * scale)
        aspect = max(float(area.get_width()), 1.0) / max(float(area.get_height()), 1.0)
        s = self._state
        ox, oy, base_angle, base_scale = _place_source(s.source, aspect)
        u = self._gl_uniforms

        gl.glViewport(0, 0, w, h)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(gl._GL_COLOR_BUFFER_BIT)
        gl.glDisable(gl._GL_BLEND)
        gl.glUseProgram(self._gl_program)
        gl.glBindVertexArray(self._gl_vao)

        gl.glUniform2f(u["uRes"], float(w), float(h))
        gl.glUniform1f(u["uTime"], float(s.time))

        col_flat = (ctypes.c_float * (MAX_COLORS * 3))()
        for idx, rgb in enumerate(s.color_rgb[:MAX_COLORS]):
            col_flat[idx * 3] = float(rgb[0])
            col_flat[idx * 3 + 1] = float(rgb[1])
            col_flat[idx * 3 + 2] = float(rgb[2])
        gl.glUniform3fv(u["uColors"], MAX_COLORS, col_flat)
        gl.glUniform1f(u["uColorCount"], float(len(s.color_rgb)))
        bg = s.bg_rgba
        gl.glUniform4f(u["uBackground"], float(bg[0]), float(bg[1]), float(bg[2]), float(bg[3]))

        gl.glUniform2f(u["uOrigin"], ox, oy)
        gl.glUniform1f(u["uScale"], base_scale)
        gl.glUniform1f(u["uAngle"], base_angle + math.radians(s.tilt))
        gl.glUniform1f(u["uSpacing"], s.spacing)
        gl.glUniform1f(u["uSpread"], s.spread)
        gl.glUniform1f(u["uStretch"], 0.68 / s.stretch)
        gl.glUniform1f(u["uSharpness"], s.sharpness)
        gl.glUniform1f(u["uHeat"], s.heat)
        gl.glUniform1f(u["uFill"], s.fill)
        gl.glUniform1f(u["uHaze"], s.haze * 0.1)
        gl.glUniform1f(u["uGrain"], s.grain)
        gl.glUniform1f(u["uSeed"], float(s.frame))
        gl.glUniform1f(u["uShimmer"], s.shimmer)
        gl.glUniform1f(u["uFlow"], s.flow)

        lens = s.cursor_glow * min(0.3, 0.1 * s.mouse_strength)
        warmth = s.cursor_glow * s.mouse_strength * (0.28 + 0.5 * s.cursor_energy)
        gl.glUniform4f(
            u["uCursor"],
            (s.cursor_x - ox) * aspect * base_scale,
            (s.cursor_y - oy) * base_scale,
            warmth,
            lens,
        )
        gl.glUniform2f(u["uDrag"], s.drag_x * aspect * base_scale, s.drag_y * base_scale)

        wave_flat = (ctypes.c_float * (MAX_WAVES * 2))()
        for idx, pulse in enumerate(s.waves[:MAX_WAVES]):
            age = s.clock - pulse.start
            life = _clamp(1.0 - age / WAVE_SECONDS, 0.0, 1.0)
            wave_flat[idx * 2] = -0.4 + age * 3.8
            wave_flat[idx * 2 + 1] = 0.7 * (life ** 1.6) * pulse.strength
        gl.glUniform2fv(u["uWaves"], MAX_WAVES, wave_flat)

        ramp = _clamp(s.intro / INTRO_SECONDS, 0.0, 1.0)
        eased = 1.0 - (1.0 - ramp) ** 2
        gl.glUniform2f(
            u["uIntro"],
            1000.0 if ramp >= 1.0 else (-0.6 + eased * 10.6),
            0.0 if ramp >= 1.0 else (1.0 - eased),
        )
        gl.glUniform1f(u["uFade"], s.fade)
        gl.glUniform1f(u["uOpacity"], s.opacity)

        gl.glDrawArrays(gl._GL_TRIANGLES, 0, 3)
        gl.glBindVertexArray(0)
        return True
