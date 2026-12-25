import type { IAccentSwatch } from "@/shared/api-client";

export const FALLBACK_ACCENT_PALETTE: IAccentSwatch[] = [
  { slug: "blue", name: "Blue", hex: "#007AFF" },
  { slug: "purple", name: "Purple", hex: "#AF52DE" },
  { slug: "pink", name: "Pink", hex: "#FF2D55" },
  { slug: "red", name: "Red", hex: "#FF3B30" },
  { slug: "orange", name: "Orange", hex: "#FF9500" },
  { slug: "green", name: "Green", hex: "#34C759" },
  { slug: "teal", name: "Teal", hex: "#30B0C7" },
  { slug: "slate", name: "Graphite", hex: "#6E7F91" },
];

export interface IAccentAurora {
  baseBg: string;
  primaryHex: string;
  secondaryHex: string;
  primaryRgba: string;
  secondaryRgba: string;
  glowRgba: string;
}

function clamp(v: number, min = 0, max = 1): number {
  return Math.min(max, Math.max(min, v));
}

function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.trim().replace(/^#/, "");
  const full =
    clean.length === 3
      ? clean
          .split("")
          .map((ch) => ch + ch)
          .join("")
      : clean;
  if (!/^[0-9a-fA-F]{6}$/.test(full)) {
    return [0, 122, 255];
  }
  return [
    parseInt(full.slice(0, 2), 16),
    parseInt(full.slice(2, 4), 16),
    parseInt(full.slice(4, 6), 16),
  ];
}

function rgbToHsl(r: number, g: number, b: number): [number, number, number] {
  const rn = r / 255;
  const gn = g / 255;
  const bn = b / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const delta = max - min;
  const l = (max + min) / 2;
  let h = 0;
  let s = 0;

  if (delta !== 0) {
    s = l > 0.5 ? delta / (2 - max - min) : delta / (max + min);
    switch (max) {
      case rn:
        h = (gn - bn) / delta + (gn < bn ? 6 : 0);
        break;
      case gn:
        h = (bn - rn) / delta + 2;
        break;
      default:
        h = (rn - gn) / delta + 4;
        break;
    }
    h /= 6;
  }
  return [h, s, l];
}

function hslToRgb(h: number, s: number, l: number): [number, number, number] {
  const hn = ((h % 1) + 1) % 1;
  if (s === 0) {
    const val = Math.round(l * 255);
    return [val, val, val];
  }
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;
  const hue2rgb = (t: number) => {
    let tn = t;
    if (tn < 0) tn += 1;
    if (tn > 1) tn -= 1;
    if (tn < 1 / 6) return p + (q - p) * 6 * tn;
    if (tn < 1 / 2) return q;
    if (tn < 2 / 3) return p + (q - p) * (2 / 3 - tn) * 6;
    return p;
  };
  return [
    Math.round(hue2rgb(hn + 1 / 3) * 255),
    Math.round(hue2rgb(hn) * 255),
    Math.round(hue2rgb(hn - 1 / 3) * 255),
  ];
}

function rgbToHex(r: number, g: number, b: number): string {
  const toHex = (n: number) => Math.max(0, Math.min(255, n)).toString(16).padStart(2, "0");
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`;
}

export function resolveAccentHex(slug: string, palette?: IAccentSwatch[]): string {
  const list = palette && palette.length > 0 ? palette : FALLBACK_ACCENT_PALETTE;
  return list.find((s) => s.slug === slug)?.hex ?? "#007AFF";
}

export function buildAccentAurora(
  slug: string,
  isDark: boolean,
  palette?: IAccentSwatch[],
): IAccentAurora {
  const baseHex = resolveAccentHex(slug, palette);
  const [r, g, b] = hexToRgb(baseHex);
  const [h, s, l] = rgbToHsl(r, g, b);

  // Pair primary accent with a soft analogous hue shift for calm macOS aurora depth.
  const c1 = hslToRgb(h - 0.035, clamp(s * 1.02, 0.25, 0.92), isDark ? clamp(l, 0.48, 0.66) : clamp(l, 0.45, 0.62));
  const c2 = hslToRgb(h + 0.115, clamp(s * 0.92, 0.22, 0.88), isDark ? clamp(l + 0.06, 0.52, 0.72) : clamp(l + 0.1, 0.55, 0.74));

  const a1 = isDark ? 0.36 : 0.24;
  const a2 = isDark ? 0.28 : 0.18;
  const ag = isDark ? 0.42 : 0.26;

  return {
    baseBg: isDark ? "#0D1017" : "#F3F5FA",
    primaryHex: rgbToHex(c1[0], c1[1], c1[2]),
    secondaryHex: rgbToHex(c2[0], c2[1], c2[2]),
    primaryRgba: `rgba(${c1[0]}, ${c1[1]}, ${c1[2]}, ${a1})`,
    secondaryRgba: `rgba(${c2[0]}, ${c2[1]}, ${c2[2]}, ${a2})`,
    glowRgba: `rgba(${c1[0]}, ${c1[1]}, ${c1[2]}, ${ag})`,
  };
}
