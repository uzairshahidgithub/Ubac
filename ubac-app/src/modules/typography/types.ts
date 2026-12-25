import type { IFontsWorkspace, ILanguageFontRule } from "@/shared/api-client";

export interface IDraftTypographyState {
  interfaceFamily: string;
  interfaceSize: number;
  documentFamily: string;
  documentSize: number;
  monospaceFamily: string;
  monospaceSize: number;
  emojiFamily: string;
  languageRules: ILanguageFontRule[];
  antialiasing: string;
  hinting: string;
  scalingFactor: number;
  syncBrowsers: boolean;
}

export const APPLE_DEFAULT_FAMILIES = {
  interface: ["SF Pro Display", "SF Pro", "Inter", "Ubuntu Sans"],
  document: ["New York", "Source Serif 4", "DejaVu Serif", "Noto Serif"],
  monospace: ["SF Mono", "JetBrainsMono Nerd Font", "JetBrains Mono", "Ubuntu Sans Mono"],
  emoji: ["Apple Color Emoji", "Noto Color Emoji"],
};

export const CANONICAL_SCRIPT_SAMPLES: Array<{
  langCode: string;
  label: string;
  sample: string;
  dir: "rtl" | "ltr";
}> = [
  {
    langCode: "ur",
    label: "Urdu",
    sample: "اُردو زبان میں خوبصورت نستعلیق خط",
    dir: "rtl",
  },
  {
    langCode: "ar",
    label: "Arabic",
    sample: "السَّلَامُ عَلَيْكُمْ وَرَحْمَةُ اللَّهِ",
    dir: "rtl",
  },
  {
    langCode: "hi",
    label: "Hindi",
    sample: "नमस्ते दुनिया",
    dir: "ltr",
  },
  {
    langCode: "ja",
    label: "Japanese",
    sample: "日本語フォント",
    dir: "ltr",
  },
];

export const OPEN_FONT_SUBSETS: Array<{ key: string; label: string }> = [
  { key: "all", label: "All" },
  { key: "latin", label: "Latin" },
  { key: "arabic", label: "Arabic" },
  { key: "devanagari", label: "Devanagari" },
  { key: "japanese", label: "Japanese" },
  { key: "korean", label: "Korean" },
  { key: "chinese", label: "Chinese" },
];

export function buildDraftFromWorkspace(ws: IFontsWorkspace): IDraftTypographyState {
  return {
    interfaceFamily: ws.profile.interface_family || "SF Pro Display",
    interfaceSize: clampSize(ws.profile.interface_size || 11),
    documentFamily: ws.profile.document_family || "New York",
    documentSize: clampSize(ws.profile.document_size || 11),
    monospaceFamily: ws.profile.monospace_family || "SF Mono",
    monospaceSize: clampSize(ws.profile.monospace_size || 11),
    emojiFamily: ws.profile.emoji_family || "Apple Color Emoji",
    languageRules: ws.languageRules.map((r) => ({ ...r })),
    antialiasing: ws.profile.antialiasing || "rgba",
    hinting: ws.profile.hinting || "slight",
    scalingFactor: Number((ws.profile.scaling_factor || 1).toFixed(2)),
    syncBrowsers: true,
  };
}

export function clampSize(value: number): number {
  if (!Number.isFinite(value)) return 11;
  return Math.max(8, Math.min(24, Math.round(value * 2) / 2));
}

export function isDraftEqual(a: IDraftTypographyState, b: IDraftTypographyState): boolean {
  if (
    a.interfaceFamily !== b.interfaceFamily ||
    a.interfaceSize !== b.interfaceSize ||
    a.documentFamily !== b.documentFamily ||
    a.documentSize !== b.documentSize ||
    a.monospaceFamily !== b.monospaceFamily ||
    a.monospaceSize !== b.monospaceSize ||
    a.emojiFamily !== b.emojiFamily ||
    a.antialiasing !== b.antialiasing ||
    a.hinting !== b.hinting ||
    a.scalingFactor !== b.scalingFactor ||
    a.syncBrowsers !== b.syncBrowsers
  ) {
    return false;
  }
  if (a.languageRules.length !== b.languageRules.length) return false;
  for (let i = 0; i < a.languageRules.length; i++) {
    const x = a.languageRules[i];
    const y = b.languageRules[i];
    if (
      x.lang_code !== y.lang_code ||
      x.sans_family !== y.sans_family ||
      x.serif_family !== y.serif_family ||
      x.mono_family !== y.mono_family
    ) {
      return false;
    }
  }
  return true;
}

export function pickFirstInstalled(installedFamilies: string[], candidates: string[], fallback: string): string {
  const map = new Map(installedFamilies.map((f) => [f.toLowerCase(), f]));
  for (const c of candidates) {
    const hit = map.get(c.toLowerCase());
    if (hit) return hit;
  }
  return fallback;
}

export function formatAntialiasingLabel(value: string): string {
  switch (value) {
    case "rgba":
      return "Subpixel (Crisp LCD)";
    case "grayscale":
      return "Grayscale (Smooth)";
    case "none":
      return "None (Sharp pixels)";
    default:
      return value;
  }
}

export function formatHintingLabel(value: string): string {
  switch (value) {
    case "slight":
      return "Slight (Recommended)";
    case "medium":
      return "Medium";
    case "full":
      return "Full (Grid-fitted)";
    case "none":
      return "None (Mac-style curves)";
    default:
      return value;
  }
}

export function formatTimeShort(iso: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}
