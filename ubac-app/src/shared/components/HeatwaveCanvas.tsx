import React, { useEffect, useMemo, useRef, useState } from "react";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface IHeatwaveCanvasProps {
  colors?: string[];
  accentHex?: string;
  reducedMotion?: boolean;
  className?: string;
}

const DEFAULT_COLORS = ["#081226", "#163b7a", "#2f6fed", "#58a6ff", "#1c1f4a"];

function hexToRgbNorm(hex: string): [number, number, number] {
  const clean = hex.replace("#", "").trim();
  const full =
    clean.length === 3
      ? clean
          .split("")
          .map((c) => c + c)
          .join("")
      : clean.padEnd(6, "0").slice(0, 6);
  const num = Number.parseInt(full, 16);
  if (Number.isNaN(num)) return [0.05, 0.45, 0.95];
  return [((num >> 16) & 255) / 255, ((num >> 8) & 255) / 255, (num & 255) / 255];
}

const VERT_SRC = `#version 300 es
precision highp float;
in vec2 a_pos;
out vec2 v_uv;
void main() {
  v_uv = a_pos * 0.5 + 0.5;
  gl_Position = vec4(a_pos, 0.0, 1.0);
}
`;

const FRAG_SRC = `#version 300 es
precision highp float;

in vec2 v_uv;
out vec4 fragColor;

uniform vec2 u_res;
uniform float u_time;
uniform vec2 u_cursor;
uniform vec2 u_click;
uniform float u_click_time;
uniform vec3 u_c0;
uniform vec3 u_c1;
uniform vec3 u_c2;
uniform vec3 u_c3;
uniform vec3 u_accent;

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash(i + vec2(0.0, 0.0)), hash(i + vec2(1.0, 0.0)), u.x),
    mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

float fbm(vec2 p) {
  float value = 0.0;
  float amp = 0.52;
  mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
  for (int i = 0; i < 4; i++) {
    value += amp * noise(p);
    p = rot * p * 2.02 + vec2(1.7, 9.2);
    amp *= 0.5;
  }
  return value;
}

void main() {
  vec2 uv = v_uv;
  float aspect = u_res.x / max(u_res.y, 1.0);
  vec2 p = vec2((uv.x - 0.5) * aspect, uv.y - 0.5);

  vec2 cursorOffset = (u_cursor - 0.5) * vec2(aspect, 1.0);
  float distCursor = length(p - cursorOffset);
  vec2 warpDir = normalize(p - cursorOffset + 0.0001);
  p -= warpDir * exp(-distCursor * 3.1) * 0.11;

  // Click shockwave ripple
  float dt = max(0.0, u_time - u_click_time);
  if (u_click_time > 0.0 && dt < 2.6) {
    vec2 clickP = (u_click - 0.5) * vec2(aspect, 1.0);
    float dClick = length(p - clickP);
    float ring = sin((dClick - dt * 0.72) * 28.0) * exp(-abs(dClick - dt * 0.72) * 9.0) * exp(-dt * 1.45);
    p += normalize(p - clickP + 0.0001) * ring * 0.045;
  }

  float t = u_time * 0.22;
  vec2 q = vec2(fbm(p * 1.9 + vec2(0.0, t)), fbm(p * 1.9 + vec2(5.2, -t * 0.8)));
  vec2 r = vec2(
    fbm(p * 2.2 + 2.4 * q + vec2(1.7, 9.2 + t * 0.7)),
    fbm(p * 2.2 + 2.4 * q + vec2(8.3, 2.8 - t * 0.6))
  );

  float f = fbm(p * 1.7 + r * 1.55);
  float ribbon = smoothstep(0.18, 0.86, sin(p.y * 3.2 + r.x * 4.5 + t * 1.6) * 0.5 + 0.5);

  vec3 col = mix(u_c0, u_c1, smoothstep(0.12, 0.78, f));
  col = mix(col, u_c2, ribbon * 0.58 * smoothstep(0.25, 0.9, r.x));
  col = mix(col, u_c3, smoothstep(0.56, 0.98, f * 0.8 + r.y * 0.4) * 0.62);

  // Accent luminous bloom near cursor and crest
  float bloom = exp(-distCursor * 2.4) * 0.36;
  col += u_accent * bloom;
  col += u_c3 * pow(max(0.0, ribbon * f), 2.1) * 0.28;

  // Soft filmic vignette to keep foreground typography crisp
  float vig = 1.0 - smoothstep(0.32, 1.18, length((uv - 0.5) * vec2(1.15, 1.25)));
  col *= mix(0.58, 1.06, vig);

  // Subtle anti-banding dither
  col += (hash(gl_FragCoord.xy + fract(u_time)) - 0.5) * 0.012;

  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

function compileShader(gl: WebGL2RenderingContext, type: number, source: string): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) return null;
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

export const HeatwaveCanvas: React.FC<IHeatwaveCanvasProps> = ({
  colors,
  accentHex,
  reducedMotion: reducedMotionProp,
  className,
}) => {
  const storeReduced = useUbacReducedMotion();
  const reducedMotion = reducedMotionProp ?? storeReduced;
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [fallbackMode, setFallbackMode] = useState(false);

  const palette = useMemo(() => {
    const base = colors && colors.length >= 4 ? colors : DEFAULT_COLORS;
    return {
      c0: base[0] || DEFAULT_COLORS[0],
      c1: base[1] || DEFAULT_COLORS[1],
      c2: base[2] || DEFAULT_COLORS[2],
      c3: base[3] || DEFAULT_COLORS[3],
      accent: accentHex || base[3] || "#0A84FF",
    };
  }, [colors, accentHex]);

  const interactionRef = useRef({
    targetX: 0.52,
    targetY: 0.44,
    cursorX: 0.52,
    cursorY: 0.44,
    clickX: 0.5,
    clickY: 0.5,
    clickTime: -10,
    elapsed: 1.8,
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    let gl: WebGL2RenderingContext | null = null;
    try {
      gl = canvas.getContext("webgl2", {
        alpha: false,
        antialias: false,
        depth: false,
        stencil: false,
        powerPreference: "high-performance",
        preserveDrawingBuffer: true,
      });
    } catch {
      gl = null;
    }

    if (!gl) {
      setFallbackMode(true);
      return;
    }

    const vert = compileShader(gl, gl.VERTEX_SHADER, VERT_SRC);
    const frag = compileShader(gl, gl.FRAGMENT_SHADER, FRAG_SRC);
    if (!vert || !frag) {
      if (vert) gl.deleteShader(vert);
      if (frag) gl.deleteShader(frag);
      setFallbackMode(true);
      return;
    }

    const program = gl.createProgram();
    if (!program) {
      gl.deleteShader(vert);
      gl.deleteShader(frag);
      setFallbackMode(true);
      return;
    }

    gl.attachShader(program, vert);
    gl.attachShader(program, frag);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      gl.deleteProgram(program);
      gl.deleteShader(vert);
      gl.deleteShader(frag);
      setFallbackMode(true);
      return;
    }

    const quad = new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, quad, gl.STATIC_DRAW);

    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const posLoc = gl.getAttribLocation(program, "a_pos");
    gl.enableVertexAttribArray(posLoc);
    gl.vertexAttribPointer(posLoc, 2, gl.FLOAT, false, 0, 0);

    const uniforms = {
      res: gl.getUniformLocation(program, "u_res"),
      time: gl.getUniformLocation(program, "u_time"),
      cursor: gl.getUniformLocation(program, "u_cursor"),
      click: gl.getUniformLocation(program, "u_click"),
      clickTime: gl.getUniformLocation(program, "u_click_time"),
      c0: gl.getUniformLocation(program, "u_c0"),
      c1: gl.getUniformLocation(program, "u_c1"),
      c2: gl.getUniformLocation(program, "u_c2"),
      c3: gl.getUniformLocation(program, "u_c3"),
      accent: gl.getUniformLocation(program, "u_accent"),
    };

    const rgb0 = hexToRgbNorm(palette.c0);
    const rgb1 = hexToRgbNorm(palette.c1);
    const rgb2 = hexToRgbNorm(palette.c2);
    const rgb3 = hexToRgbNorm(palette.c3);
    const rgbA = hexToRgbNorm(palette.accent);

    const resize = () => {
      if (!gl) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      const rect = canvas.getBoundingClientRect();
      const w = Math.max(1, Math.round(rect.width * dpr));
      const h = Math.max(1, Math.round(rect.height * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      gl.viewport(0, 0, canvas.width, canvas.height);
    };

    const renderFrame = (timeSec: number) => {
      if (!gl) return;
      const st = interactionRef.current;
      st.cursorX += (st.targetX - st.cursorX) * 0.08;
      st.cursorY += (st.targetY - st.cursorY) * 0.08;

      gl.useProgram(program);
      gl.bindVertexArray(vao);
      gl.uniform2f(uniforms.res, canvas.width, canvas.height);
      gl.uniform1f(uniforms.time, timeSec);
      gl.uniform2f(uniforms.cursor, st.cursorX, st.cursorY);
      gl.uniform2f(uniforms.click, st.clickX, st.clickY);
      gl.uniform1f(uniforms.clickTime, st.clickTime);
      gl.uniform3f(uniforms.c0, rgb0[0], rgb0[1], rgb0[2]);
      gl.uniform3f(uniforms.c1, rgb1[0], rgb1[1], rgb1[2]);
      gl.uniform3f(uniforms.c2, rgb2[0], rgb2[1], rgb2[2]);
      gl.uniform3f(uniforms.c3, rgb3[0], rgb3[1], rgb3[2]);
      gl.uniform3f(uniforms.accent, rgbA[0], rgbA[1], rgbA[2]);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    };

    resize();
    setFallbackMode(false);
    renderFrame(interactionRef.current.elapsed);

    const onContextLost = (e: Event) => {
      e.preventDefault();
      setFallbackMode(true);
    };
    canvas.addEventListener("webglcontextlost", onContextLost);

    let rafId = 0;
    let lastTs = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTs) / 1000));
      lastTs = now;
      interactionRef.current.elapsed += dt;
      renderFrame(interactionRef.current.elapsed);
      rafId = window.requestAnimationFrame(tick);
    };

    const resizeObs = new ResizeObserver(() => {
      resize();
      if (reducedMotion) renderFrame(interactionRef.current.elapsed);
    });
    resizeObs.observe(canvas);

    if (!reducedMotion) {
      rafId = window.requestAnimationFrame(tick);
    }

    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      resizeObs.disconnect();
      canvas.removeEventListener("webglcontextlost", onContextLost);
      gl.deleteBuffer(buffer);
      gl.deleteVertexArray(vao);
      gl.deleteProgram(program);
      gl.deleteShader(vert);
      gl.deleteShader(frag);
    };
  }, [palette, reducedMotion]);

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    interactionRef.current.targetX = (e.clientX - rect.left) / rect.width;
    interactionRef.current.targetY = 1 - (e.clientY - rect.top) / rect.height;
  };

  const handleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    interactionRef.current.clickX = (e.clientX - rect.left) / rect.width;
    interactionRef.current.clickY = 1 - (e.clientY - rect.top) / rect.height;
    interactionRef.current.clickTime = interactionRef.current.elapsed;
  };

  return (
    <div
      onPointerMove={handlePointerMove}
      onClick={handleClick}
      aria-hidden="true"
      className={cn("relative h-full w-full overflow-hidden", className)}
      style={
        fallbackMode
          ? {
              backgroundColor: palette.c0,
              backgroundImage: `radial-gradient(62% 58% at 24% 28%, ${palette.c2}aa 0%, transparent 68%), radial-gradient(58% 55% at 78% 72%, ${palette.accent}99 0%, transparent 66%), radial-gradient(52% 48% at 52% 50%, ${palette.c1}cc 0%, ${palette.c0} 100%)`,
              backgroundSize: "145% 145%, 145% 145%, 120% 120%",
            }
          : undefined
      }
    >
      {fallbackMode ? (
        <div
          className={cn(
            "absolute inset-0 opacity-75",
            !reducedMotion && "ubac-heatwave-css",
          )}
          style={{
            backgroundImage: `radial-gradient(45% 45% at 68% 30%, ${palette.c3}66 0%, transparent 72%), radial-gradient(40% 42% at 30% 76%, ${palette.c2}55 0%, transparent 70%)`,
            backgroundSize: "160% 160%, 160% 160%",
          }}
        />
      ) : (
        <canvas
          ref={canvasRef}
          className="block h-full w-full"
        />
      )}
    </div>
  );
};
