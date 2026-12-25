import { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { CheckCircle2, Clock3, Loader2, PencilLine, RotateCcw } from "lucide-react";
import {
  ensureFontFaceLoaded,
  getPreviewFontCssFamily,
  type IFontsWorkspace,
} from "@/shared/api-client";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { CANONICAL_SCRIPT_SAMPLES, type IDraftTypographyState } from "./types";

interface LivePreviewStageProps {
  workspace: IFontsWorkspace;
  draft: IDraftTypographyState;
  isDirty: boolean;
  isCompiling: boolean;
  compileError: string | null;
}

const SPECIMEN_PRESETS: Array<{
  id: string;
  label: string;
  heading: string;
  body: string;
  serif: string;
  code: string;
}> = [
  {
    id: "editorial",
    label: "Everyday UI",
    heading: "Designed for clarity at every glance",
    body: "Menus, windows, notifications, and web pages will all share this clean, balanced rhythm once you apply your changes.",
    serif: "Good typography stays out of the way. It lets the story breathe without straining your eyes during long evenings of reading.",
    code: 'const theme = await ubac.apply({ sans: "Ubac Sans", scale: 1.0 });',
  },
  {
    id: "meeting",
    label: "Notes & Numbers",
    heading: "Quarterly Summary (09:41 AM)",
    body: "Meeting room 14B · 28 attendees confirmed · Revenue rose 18.4% with zero latency regressions across 12,480 requests.",
    serif: "\"Simplicity is about subtracting the obvious and adding the meaningful.\" John Maeda",
    code: "SELECT lang, family, weight FROM font_rules ORDER BY priority ASC;",
  },
  {
    id: "custom",
    label: "Type Your Own",
    heading: "Live Headline Preview",
    body: "Start typing right here to test spacing, kerning, bold weight, and readability before changing your desktop.",
    serif: "Long-form books, articles, and PDF documents preview in your chosen reading typeface.",
    code: 'echo "Hello, Ubac 1.0 | 0O1lI != <=>"',
  },
];

export function LivePreviewStage({
  workspace,
  draft,
  isDirty,
  isCompiling,
  compileError,
}: LivePreviewStageProps) {
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const reducedMotion = useAppStore((s) => s.reducedMotion);

  const [presetId, setPresetId] = useState<string>("editorial");
  const [customHeading, setCustomHeading] = useState(SPECIMEN_PRESETS[2].heading);
  const [customBody, setCustomBody] = useState(SPECIMEN_PRESETS[2].body);
  const [isEditing, setIsEditing] = useState(false);
  const [, setFontRevision] = useState(0);

  const fontUrlMap = useMemo(() => {
    const map = new Map<string, string>();
    for (const f of workspace.installedFonts) {
      if (f.fontUrl) map.set(f.family.toLowerCase(), f.fontUrl);
    }
    for (const ef of workspace.installedEmojiFonts) {
      if (ef.fontUrl) map.set(ef.family.toLowerCase(), ef.fontUrl);
    }
    for (const pk of workspace.emojiPacks) {
      if (pk.fontUrl) map.set(pk.family.toLowerCase(), pk.fontUrl);
    }
    return map;
  }, [workspace]);

  const activePreset = SPECIMEN_PRESETS.find((p) => p.id === presetId) ?? SPECIMEN_PRESETS[0];

  const resolvedEmojiPack = useMemo(() => {
    return (
      workspace.emojiPacks.find(
        (pk) => pk.family.toLowerCase() === draft.emojiFamily.toLowerCase(),
      ) ?? workspace.emojiPacks[0]
    );
  }, [workspace.emojiPacks, draft.emojiFamily]);

  const scriptLines = useMemo(() => {
    return CANONICAL_SCRIPT_SAMPLES.map((item) => {
      const rule = draft.languageRules.find(
        (r) => r.lang_code.toLowerCase() === item.langCode.toLowerCase(),
      );
      const family = rule?.sans_family || draft.interfaceFamily;
      return { ...item, family };
    });
  }, [draft.languageRules, draft.interfaceFamily]);

  // Dynamically load every font face shown in the live specimen stage
  useEffect(() => {
    let cancelled = false;
    const familiesToLoad = new Set<string>([
      draft.interfaceFamily,
      draft.documentFamily,
      draft.monospaceFamily,
      draft.emojiFamily,
      ...scriptLines.map((s) => s.family),
    ]);

    const loads: Promise<string>[] = [];
    for (const fam of familiesToLoad) {
      const url = fontUrlMap.get(fam.toLowerCase());
      if (url) {
        loads.push(ensureFontFaceLoaded(fam, url));
      }
    }
    if (loads.length > 0) {
      void Promise.allSettled(loads).then(() => {
        if (!cancelled) setFontRevision((n) => n + 1);
      });
    }
    return () => {
      cancelled = true;
    };
  }, [
    draft.interfaceFamily,
    draft.documentFamily,
    draft.monospaceFamily,
    draft.emojiFamily,
    scriptLines,
    fontUrlMap,
  ]);

  const sansCss = getPreviewFontCssFamily(
    draft.interfaceFamily,
    fontUrlMap.get(draft.interfaceFamily.toLowerCase()),
  );
  const serifCss = getPreviewFontCssFamily(
    draft.documentFamily,
    fontUrlMap.get(draft.documentFamily.toLowerCase()),
  );
  const monoCss = getPreviewFontCssFamily(
    draft.monospaceFamily,
    fontUrlMap.get(draft.monospaceFamily.toLowerCase()),
  );
  const emojiCss = getPreviewFontCssFamily(
    draft.emojiFamily,
    fontUrlMap.get(draft.emojiFamily.toLowerCase()),
  );

  const scale = Math.max(0.85, Math.min(1.25, draft.scalingFactor || 1));
  const headingPx = Math.round(Math.max(18, Math.min(30, draft.interfaceSize * 2.05 * scale)));
  const bodyPx = Math.round(Math.max(12, Math.min(17, draft.interfaceSize * 1.18 * scale)));
  const serifPx = Math.round(Math.max(13, Math.min(18, draft.documentSize * 1.24 * scale)));
  const monoPx = Math.round(Math.max(11, Math.min(16, draft.monospaceSize * 1.12 * scale)));

  const statusTone = isCompiling
    ? "compiling"
    : compileError
      ? "error"
      : isDirty
        ? "draft"
        : "active";

  const surfaceClass = resolvedDark
    ? "bg-[#262628]/90 border-white/10 shadow-[0_8px_24px_rgba(0,0,0,0.34),inset_0_1px_0_rgba(255,255,255,0.08)]"
    : "bg-white/95 border-black/[0.08] shadow-[0_6px_20px_rgba(0,0,0,0.06),inset_0_1px_0_rgba(255,255,255,0.9)]";

  const dividerClass = resolvedDark ? "border-white/[0.08]" : "border-black/[0.07]";
  const mutedTextClass = resolvedDark ? "text-[#EBEBF5]/65" : "text-[#1D1D1F]/65";
  const primaryTextClass = resolvedDark ? "text-white/[0.92]" : "text-[#1D1D1F]";

  const displayedHeading = isEditing || presetId === "custom" ? customHeading : activePreset.heading;
  const displayedBody = isEditing || presetId === "custom" ? customBody : activePreset.body;

  const emojiSample =
    resolvedEmojiPack?.sampleEmojis || "😀 🚀 🎉 ❤️ ✨ 🍎 🇵🇰 🔥 🌈";

  return (
    <motion.section
      aria-label="Live Typography Preview Stage"
      initial={reducedMotion ? false : { opacity: 0.92, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, ease: MACOS_EASE }}
      className={cn(
        "rounded-[12px] border overflow-hidden transition-colors duration-200",
        surfaceClass,
      )}
    >
      {/* Top toolbar inside preview stage */}
      <div
        className={cn(
          "flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b",
          dividerClass,
          resolvedDark ? "bg-white/[0.025]" : "bg-[#F5F5F7]/70",
        )}
      >
        <div className="flex items-center gap-2">
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium tabular-nums border transition-colors",
              statusTone === "active" &&
                (resolvedDark
                  ? "bg-[#30D158]/15 text-[#66E588] border-[#30D158]/30"
                  : "bg-[#34C759]/12 text-[#1A7A34] border-[#34C759]/25"),
              statusTone === "draft" &&
                (resolvedDark
                  ? "bg-[#FF9F0A]/15 text-[#FFC057] border-[#FF9F0A]/30"
                  : "bg-[#FF9500]/12 text-[#9E5900] border-[#FF9500]/28"),
              statusTone === "compiling" &&
                (resolvedDark
                  ? "bg-[#0A84FF]/18 text-[#74B9FF] border-[#0A84FF]/35"
                  : "bg-[#007AFF]/12 text-[#0051B3] border-[#007AFF]/25"),
              statusTone === "error" &&
                (resolvedDark
                  ? "bg-[#FF453A]/18 text-[#FF8780] border-[#FF453A]/35"
                  : "bg-[#FF3B30]/12 text-[#B82018] border-[#FF3B30]/25"),
            )}
          >
            {statusTone === "compiling" ? (
              <Loader2 className="w-3 h-3 animate-spin" strokeWidth={2} />
            ) : statusTone === "draft" ? (
              <Clock3 className="w-3 h-3" strokeWidth={2} />
            ) : (
              <CheckCircle2 className="w-3 h-3" strokeWidth={2} />
            )}
            {statusTone === "compiling"
              ? "Compiling…"
              : statusTone === "draft"
                ? "Previewing Draft - Not Applied Yet"
                : statusTone === "error"
                  ? "Kept Previous Active Font"
                  : "Active on Desktop"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1">
          {SPECIMEN_PRESETS.map((preset) => {
            const active = presetId === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => {
                  setPresetId(preset.id);
                  if (preset.id === "custom") {
                    setIsEditing(true);
                  } else {
                    setIsEditing(false);
                  }
                }}
                className={cn(
                  "px-2.5 py-1 rounded-[6px] text-[11px] font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                  active
                    ? resolvedDark
                      ? "bg-white/14 text-white"
                      : "bg-black/[0.08] text-[#1D1D1F]"
                    : cn(
                        mutedTextClass,
                        resolvedDark ? "hover:bg-white/[0.06]" : "hover:bg-black/[0.04]",
                      ),
                )}
              >
                {preset.label}
              </button>
            );
          })}
          <button
            type="button"
            onClick={() => {
              if (!isEditing) {
                setCustomHeading(displayedHeading);
                setCustomBody(displayedBody);
                setPresetId("custom");
              }
              setIsEditing((prev) => !prev);
            }}
            aria-label={isEditing ? "Finish editing sample text" : "Edit sample text"}
            title={isEditing ? "Done editing" : "Edit preview text"}
            className={cn(
              "ml-1 inline-flex items-center gap-1 px-2 py-1 rounded-[6px] text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
              mutedTextClass,
              resolvedDark ? "hover:bg-white/[0.07]" : "hover:bg-black/[0.05]",
            )}
          >
            {isEditing ? (
              <RotateCcw className="w-3 h-3" strokeWidth={1.75} />
            ) : (
              <PencilLine className="w-3 h-3" strokeWidth={1.75} />
            )}
            <span>{isEditing ? "Presets" : "Edit"}</span>
          </button>
        </div>
      </div>

      {/* Main specimen canvas */}
      <div className="p-5 space-y-4">
        {/* Interface Font specimen */}
        <div className="space-y-1.5">
          {isEditing ? (
            <div className="space-y-2">
              <input
                type="text"
                value={customHeading}
                onChange={(e) => setCustomHeading(e.target.value)}
                aria-label="Editable preview heading"
                style={{ fontFamily: sansCss, fontSize: `${headingPx}px` }}
                className={cn(
                  "w-full bg-transparent font-bold tracking-[-0.02em] leading-[1.16] rounded-[6px] px-2 py-1 -mx-2 border focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                  resolvedDark
                    ? "border-white/15 text-white/[0.94] bg-white/[0.04]"
                    : "border-black/15 text-[#1D1D1F] bg-black/[0.02]",
                )}
              />
              <textarea
                rows={2}
                value={customBody}
                onChange={(e) => setCustomBody(e.target.value)}
                aria-label="Editable preview body text"
                style={{ fontFamily: sansCss, fontSize: `${bodyPx}px` }}
                className={cn(
                  "w-full bg-transparent leading-[1.48] rounded-[6px] px-2 py-1.5 -mx-2 border resize-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                  resolvedDark
                    ? "border-white/15 text-[#EBEBF5]/85 bg-white/[0.04]"
                    : "border-black/15 text-[#1D1D1F]/85 bg-black/[0.02]",
                )}
              />
            </div>
          ) : (
            <>
              <h2
                style={{ fontFamily: sansCss, fontSize: `${headingPx}px` }}
                className={cn(
                  "font-bold tracking-[-0.022em] leading-[1.16] text-balance break-words",
                  primaryTextClass,
                )}
              >
                {displayedHeading}
              </h2>
              <p
                style={{ fontFamily: sansCss, fontSize: `${bodyPx}px` }}
                className={cn("max-w-[68ch] leading-[1.5]", mutedTextClass)}
              >
                {displayedBody}
              </p>
            </>
          )}
          <div className={cn("flex flex-wrap items-center gap-3 text-[11px] tabular-nums pt-0.5", mutedTextClass)}>
            <span>
              Interface: <strong className={primaryTextClass}>{draft.interfaceFamily}</strong> · {draft.interfaceSize} pt
            </span>
            <span>
              Scale: <strong className={primaryTextClass}>{Math.round((draft.scalingFactor || 1) * 100)}%</strong>
            </span>
          </div>
        </div>

        {/* Multilingual live script line */}
        <div className={cn("pt-3 border-t grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-2.5", dividerClass)}>
          {scriptLines.map((item) => {
            const cssFamily = getPreviewFontCssFamily(
              item.family,
              fontUrlMap.get(item.family.toLowerCase()),
            );
            return (
              <div key={item.langCode} className="flex flex-col gap-0.5 min-w-0">
                <div className={cn("flex items-center justify-between gap-2 text-[11px]", mutedTextClass)}>
                  <span className="font-medium">{item.label}</span>
                  <span className="truncate opacity-80">{item.family}</span>
                </div>
                <div
                  dir={item.dir}
                  style={{ fontFamily: cssFamily, fontSize: item.langCode === "ur" ? "16px" : "15px" }}
                  className={cn(
                    "truncate py-0.5",
                    item.langCode === "ur" ? "leading-[2.15]" : "leading-[1.65]",
                    item.dir === "rtl" ? "text-right" : "text-left",
                    primaryTextClass,
                  )}
                >
                  {item.sample}
                </div>
              </div>
            );
          })}
        </div>

        {/* Reading Serif + Monospace + Emoji split row */}
        <div className={cn("pt-3 border-t grid grid-cols-1 lg:grid-cols-12 gap-4 items-start", dividerClass)}>
          <div className="lg:col-span-5 space-y-1 min-w-0">
            <div className={cn("text-[11px] flex items-center justify-between gap-2 tabular-nums", mutedTextClass)}>
              <span>Reading &amp; Books</span>
              <span className="truncate">{draft.documentFamily} · {draft.documentSize} pt</span>
            </div>
            <p
              style={{ fontFamily: serifCss, fontSize: `${serifPx}px` }}
              className={cn("leading-[1.52] break-words", primaryTextClass)}
            >
              {activePreset.serif}
            </p>
          </div>

          <div className="lg:col-span-4 space-y-1 min-w-0">
            <div className={cn("text-[11px] flex items-center justify-between gap-2 tabular-nums", mutedTextClass)}>
              <span>Coding &amp; Terminal</span>
              <span className="truncate">{draft.monospaceFamily} · {draft.monospaceSize} pt</span>
            </div>
            <pre
              style={{ fontFamily: monoCss, fontSize: `${monoPx}px` }}
              className={cn(
                "rounded-[8px] px-3 py-2 whitespace-pre-wrap break-words leading-[1.45] font-normal not-italic border",
                resolvedDark
                  ? "bg-black/30 border-white/[0.08] text-[#EBEBF5]/90"
                  : "bg-[#F5F5F7] border-black/[0.06] text-[#1D1D1F]/90",
              )}
            >
              <code className="font-normal not-italic">{activePreset.code}</code>
            </pre>
          </div>

          <div className="lg:col-span-3 space-y-1 min-w-0">
            <div className={cn("text-[11px] flex items-center justify-between gap-2", mutedTextClass)}>
              <span>Emoji Style</span>
              <span className="truncate">{draft.emojiFamily}</span>
            </div>
            <div
              style={{ fontFamily: emojiCss }}
              className={cn(
                "rounded-[8px] px-3 py-2.5 border text-[19px] leading-none flex flex-wrap items-center gap-1.5 select-text",
                resolvedDark
                  ? "bg-black/25 border-white/[0.08]"
                  : "bg-[#F5F5F7] border-black/[0.06]",
              )}
              aria-label={`Emoji preview rendered in ${draft.emojiFamily}`}
            >
              {emojiSample.trim().split(/\s+/).slice(0, 6).join(" ")}
            </div>
          </div>
        </div>
      </div>
    </motion.section>
  );
}
