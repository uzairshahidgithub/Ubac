import type { IAccentSwatch } from "@/shared/api-client";
import { UbacRpcError } from "@/shared/api-client";

export const FALLBACK_ACCENTS: IAccentSwatch[] = [
  { slug: "blue", name: "Blue", hex: "#007AFF" },
  { slug: "purple", name: "Purple", hex: "#AF52DE" },
  { slug: "pink", name: "Pink", hex: "#FF2D55" },
  { slug: "red", name: "Red", hex: "#FF3B30" },
  { slug: "orange", name: "Orange", hex: "#FF9500" },
  { slug: "yellow", name: "Yellow", hex: "#FFCC00" },
  { slug: "green", name: "Green", hex: "#34C759" },
  { slug: "teal", name: "Teal", hex: "#30B0C7" },
  { slug: "slate", name: "Graphite", hex: "#6E7F91" },
];

export const PREVIEW_ICON_ORDER: Array<{ key: string; label: string }> = [
  { key: "folder", label: "Folder" },
  { key: "user-home", label: "Home" },
  { key: "application-x-executable", label: "App" },
  { key: "preferences-system", label: "Settings" },
];

export const PICTURE_OPTION_LABELS: Record<string, string> = {
  zoom: "Fill Screen",
  scaled: "Fit to Screen",
  stretched: "Stretch",
  centered: "Center",
  wallpaper: "Tile",
  spanned: "Span Displays",
  none: "Solid Color",
};

export function formatPictureOption(option: string): string {
  return PICTURE_OPTION_LABELS[option] ?? option.replace(/[-_]/g, " ");
}

export function extractFriendlyError(err: unknown, fallback: string): string {
  if (err instanceof UbacRpcError) return err.message || fallback;
  if (err instanceof Error) return err.message || fallback;
  return fallback;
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
  if (!/^[0-9a-fA-F]{6}$/.test(full)) return [0, 122, 255];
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

export interface IHeroGradient {
  baseBg: string;
  orb1: string;
  orb2: string;
  accentHex: string;
}

export function buildHeroGradient(
  slug: string,
  isDark: boolean,
  palette?: IAccentSwatch[],
): IHeroGradient {
  const list = palette && palette.length > 0 ? palette : FALLBACK_ACCENTS;
  const accentHex = list.find((s) => s.slug === slug)?.hex ?? "#007AFF";
  const [r, g, b] = hexToRgb(accentHex);
  const [h, s, l] = rgbToHsl(r, g, b);
  const c1 = hslToRgb(h - 0.03, clamp(s * 1.04, 0.3, 0.92), isDark ? clamp(l, 0.46, 0.62) : clamp(l, 0.48, 0.64));
  const c2 = hslToRgb(h + 0.13, clamp(s * 0.9, 0.25, 0.88), isDark ? clamp(l + 0.06, 0.5, 0.68) : clamp(l + 0.12, 0.56, 0.76));

  return {
    baseBg: isDark ? "#131722" : "#EEF2FA",
    orb1: `rgba(${c1[0]}, ${c1[1]}, ${c1[2]}, ${isDark ? 0.42 : 0.34})`,
    orb2: `rgba(${c2[0]}, ${c2[1]}, ${c2[2]}, ${isDark ? 0.34 : 0.28})`,
    accentHex,
  };
}

export function normalizeSuiteChecklist(
  items?: Array<{ key: string; label: string; applied: boolean }>,
): Array<{ key: string; label: string; applied: boolean }> {
  const friendly: Array<{ key: string; label: string; match: string[] }> = [
    { key: "theme", label: "Theme", match: ["theme", "gtk", "shell"] },
    { key: "icons", label: "Icons", match: ["icon"] },
    { key: "extensions", label: "Desktop Features", match: ["ext", "blur", "feature"] },
    { key: "dock", label: "Dock & Controls", match: ["dock", "button", "layout", "control"] },
    { key: "wallpapers", label: "Wallpapers", match: ["wall", "picture", "bg"] },
  ];

  const source = items ?? [];
  return friendly.map((entry) => {
    const matched = source.filter((it) => {
      const hay = `${it.key} ${it.label}`.toLowerCase();
      return entry.match.some((m) => hay.includes(m));
    });
    const applied = matched.length > 0 ? matched.every((m) => m.applied) : false;
    return { key: entry.key, label: entry.label, applied };
  });
}
