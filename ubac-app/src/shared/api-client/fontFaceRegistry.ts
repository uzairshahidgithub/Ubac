/**
 * Dynamic @font-face registry ensuring every font and emoji dropdown row renders
 * its own name and demo sample in that exact typeface BEFORE applying system-wide.
 */

const loadedFamilies = new Map<string, string>();
const pendingLoads = new Map<string, Promise<string>>();
const loadedGoogleLinks = new Set<string>();

function sanitizePreviewFamily(slug: string): string {
  return `UbacPreview_${slug.replace(/[^a-zA-Z0-9_]/g, "_")}`;
}

export function getPreviewFontCssFamily(family: string, fontUrl?: string): string {
  if (!family) return "inherit";
  const key = fontUrl ? `${family}::${fontUrl}` : family;
  const cached = loadedFamilies.get(key);
  if (cached) return `"${cached}", "${family}", sans-serif`;
  return `"${family}", sans-serif`;
}

export async function ensureFontFaceLoaded(family: string, fontUrl?: string): Promise<string> {
  if (!family || !fontUrl || typeof document === "undefined" || typeof FontFace === "undefined") {
    return family;
  }
  const key = `${family}::${fontUrl}`;
  const existing = loadedFamilies.get(key);
  if (existing) return existing;

  const inflight = pendingLoads.get(key);
  if (inflight) return inflight;

  const alias = sanitizePreviewFamily(`${family}_${Math.abs(hashString(fontUrl))}`);
  const promise = (async () => {
    try {
      const face = new FontFace(alias, `url("${fontUrl}")`);
      const loaded = await face.load();
      document.fonts.add(loaded);
      loadedFamilies.set(key, alias);
      return alias;
    } catch {
      return family;
    } finally {
      pendingLoads.delete(key);
    }
  })();

  pendingLoads.set(key, promise);
  return promise;
}

export function ensureGoogleFontPreviewCss(family: string): void {
  if (!family || typeof document === "undefined") return;
  const clean = family.trim();
  if (loadedGoogleLinks.has(clean)) return;
  loadedGoogleLinks.add(clean);
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(clean)}&display=swap`;
  link.crossOrigin = "anonymous";
  document.head.appendChild(link);
}

function hashString(input: string): number {
  let h = 0;
  for (let i = 0; i < input.length; i++) {
    h = (h * 31 + input.charCodeAt(i)) | 0;
  }
  return h;
}
