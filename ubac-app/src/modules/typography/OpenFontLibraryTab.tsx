import { useEffect, useMemo, useRef, useState } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  Check,
  Download,
  Eye,
  Loader2,
  RefreshCw,
  SmilePlus,
  Sparkles,
} from "lucide-react";
import {
  ensureFontFaceLoaded,
  ensureGoogleFontPreviewCss,
  getPreviewFontCssFamily,
  type IEmojiPack,
  type IFontsWorkspace,
  type IOpenFontEntry,
} from "@/shared/api-client";
import { MacButton, SearchField } from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { cn } from "@/shared/utils/cn";
import { OPEN_FONT_SUBSETS } from "./types";

interface OpenFontLibraryTabProps {
  workspace: IFontsWorkspace;
  draftEmojiFamily: string;
  draftInterfaceFamily: string;
  onPreviewEmoji: (family: string) => void;
  onInstallEmojiPack: (pack: IEmojiPack) => Promise<void>;
  onSyncOpenCatalog: () => Promise<void>;
  onInstallOpenFont: (entry: IOpenFontEntry) => Promise<void>;
  onPreviewInstalledFont: (entry: IOpenFontEntry) => void;
  syncingCatalog: boolean;
  installingEmojiId: string | null;
  installingFontId: string | null;
  syncStatusMessage: string | null;
}

export function OpenFontLibraryTab({
  workspace,
  draftEmojiFamily,
  draftInterfaceFamily,
  onPreviewEmoji,
  onInstallEmojiPack,
  onSyncOpenCatalog,
  onInstallOpenFont,
  onPreviewInstalledFont,
  syncingCatalog,
  installingEmojiId,
  installingFontId,
  syncStatusMessage,
}: OpenFontLibraryTabProps) {
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const [search, setSearch] = useState("");
  const [subset, setSubset] = useState("all");
  const [, setEmojiFontTick] = useState(0);
  const scrollParentRef = useRef<HTMLDivElement | null>(null);

  // Load any installed emoji pack font faces so their cards render authentically
  useEffect(() => {
    const loads = workspace.emojiPacks
      .filter((pk) => pk.fontUrl)
      .map((pk) => ensureFontFaceLoaded(pk.family, pk.fontUrl));
    if (loads.length > 0) {
      void Promise.allSettled(loads).then(() => setEmojiFontTick((t) => t + 1));
    }
  }, [workspace.emojiPacks]);

  const filteredFonts = useMemo(() => {
    const q = search.trim().toLowerCase();
    return workspace.openFonts.filter((entry) => {
      if (subset !== "all") {
        const hasSubset = entry.subsets.some((s) => s.toLowerCase().includes(subset));
        if (!hasSubset) return false;
      }
      if (!q) return true;
      return (
        entry.family.toLowerCase().includes(q) ||
        entry.category.toLowerCase().includes(q) ||
        entry.description.toLowerCase().includes(q)
      );
    });
  }, [workspace.openFonts, search, subset]);

  const rowVirtualizer = useVirtualizer({
    count: filteredFonts.length,
    getScrollElement: () => scrollParentRef.current,
    estimateSize: () => 68,
    overscan: 6,
  });

  const virtualItems = rowVirtualizer.getVirtualItems();

  // Trigger Google Fonts stylesheet loads only for visible virtualized rows
  useEffect(() => {
    for (const v of virtualItems) {
      const entry = filteredFonts[v.index];
      if (entry) {
        ensureGoogleFontPreviewCss(entry.family);
      }
    }
  }, [virtualItems, filteredFonts]);

  const cardSurface = resolvedDark
    ? "bg-white/[0.05] border-white/10"
    : "bg-white border-black/[0.08] shadow-[0_1px_4px_rgba(0,0,0,0.04)]";
  const mutedText = resolvedDark ? "text-[#EBEBF5]/64" : "text-[#1D1D1F]/64";
  const primaryText = resolvedDark ? "text-white/[0.92]" : "text-[#1D1D1F]";
  const dividerClass = resolvedDark ? "border-white/[0.08]" : "border-black/[0.07]";

  return (
    <div className="space-y-6">
      {/* Emoji Packs Section */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className={cn("text-[15px] font-semibold tracking-[-0.012em]", primaryText)}>
              Emoji Packs
            </h3>
            <p className={cn("text-[12px]", mutedText)}>
              Switch or download expressive color emoji sets for every chat, editor, and browser.
            </p>
          </div>
          <span className={cn("text-[11px] tabular-nums inline-flex items-center gap-1.5", mutedText)}>
            <SmilePlus className="w-3.5 h-3.5" strokeWidth={1.75} />
            {workspace.emojiPacks.length} available
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {workspace.emojiPacks.map((pack) => {
            const isDraftActive =
              draftEmojiFamily.toLowerCase() === pack.family.toLowerCase();
            const isInstalling = installingEmojiId === pack.id;
            const packFontCss = getPreviewFontCssFamily(pack.family, pack.fontUrl);

            return (
              <div
                key={pack.id}
                className={cn(
                  "rounded-[10px] border p-4 flex flex-col justify-between gap-3 transition-colors",
                  cardSurface,
                  isDraftActive &&
                    (resolvedDark
                      ? "ring-1 ring-[var(--ubac-accent,#0A84FF)]/60 border-[var(--ubac-accent,#0A84FF)]/40"
                      : "ring-1 ring-[var(--ubac-accent,#007AFF)]/55 border-[var(--ubac-accent,#007AFF)]/35"),
                )}
              >
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <h4 className={cn("text-[14px] font-semibold truncate", primaryText)}>
                          {pack.family}
                        </h4>
                        <span
                          className={cn(
                            "text-[10px] font-medium px-2 py-0.5 rounded-full border shrink-0",
                            resolvedDark
                              ? "bg-white/[0.06] border-white/10 text-[#EBEBF5]/72"
                              : "bg-black/[0.04] border-black/[0.08] text-[#1D1D1F]/68",
                          )}
                        >
                          {pack.license}
                        </span>
                      </div>
                      <p className={cn("text-[12px] leading-[1.4] mt-1", mutedText)}>
                        {pack.description}
                      </p>
                    </div>
                  </div>

                  <div
                    style={{ fontFamily: packFontCss }}
                    className={cn(
                      "rounded-[8px] px-3 py-2 text-[22px] leading-[1.3] tracking-[0.06em] border select-text",
                      resolvedDark
                        ? "bg-black/25 border-white/[0.08]"
                        : "bg-[#F5F5F7] border-black/[0.06]",
                    )}
                    aria-label={`${pack.family} emoji glyphs`}
                  >
                    {pack.sampleEmojis}
                  </div>
                </div>

                <div className="flex items-center justify-between gap-2 pt-1">
                  <span className={cn("text-[11px]", mutedText)}>
                    {pack.active
                      ? "Active on Desktop"
                      : isDraftActive
                        ? "Selected in Draft"
                        : pack.installed
                          ? "Installed locally"
                          : "Ready to download"}
                  </span>

                  <div className="flex items-center gap-2">
                    {pack.installed ? (
                      <MacButton
                        size="sm"
                        variant={isDraftActive ? "primary" : "secondary"}
                        disabled={isDraftActive}
                        onClick={() => onPreviewEmoji(pack.family)}
                      >
                        {isDraftActive ? (
                          <span className="inline-flex items-center gap-1">
                            <Check className="w-3.5 h-3.5" strokeWidth={2} />
                            Active
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1">
                            <Eye className="w-3.5 h-3.5" strokeWidth={1.75} />
                            Preview
                          </span>
                        )}
                      </MacButton>
                    ) : (
                      <MacButton
                        size="sm"
                        variant="primary"
                        disabled={isInstalling}
                        onClick={() => void onInstallEmojiPack(pack)}
                      >
                        {isInstalling ? (
                          <span className="inline-flex items-center gap-1.5">
                            <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                            Installing…
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5">
                            <Download className="w-3.5 h-3.5" strokeWidth={1.75} />
                            Download
                          </span>
                        )}
                      </MacButton>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Open-Source Font Library Section */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className={cn("text-[15px] font-semibold tracking-[-0.012em]", primaryText)}>
              Open-Source Font Library
            </h3>
            <p className={cn("text-[12px]", mutedText)}>
              Preview Google &amp; Fontsource families in their real lettering before installing.
            </p>
          </div>
          <MacButton
            size="sm"
            variant="secondary"
            disabled={syncingCatalog}
            onClick={() => void onSyncOpenCatalog()}
          >
            {syncingCatalog ? (
              <span className="inline-flex items-center gap-1.5">
                <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                Syncing Catalog…
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5">
                <RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} />
                Sync 2,300+ Fonts
              </span>
            )}
          </MacButton>
        </div>

        {syncStatusMessage && (
          <div
            className={cn(
              "rounded-[8px] border px-3 py-2 text-[12px] flex items-center gap-2",
              resolvedDark
                ? "bg-[#0A84FF]/12 border-[#0A84FF]/25 text-[#91C8FF]"
                : "bg-[#007AFF]/8 border-[#007AFF]/20 text-[#0051B3]",
            )}
          >
            <Sparkles className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
            <span>{syncStatusMessage}</span>
          </div>
        )}

        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="w-full sm:max-w-[300px]">
            <SearchField
              value={search}
              onChange={setSearch}
              placeholder="Search fonts by name or style…"
            />
          </div>

          <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter fonts by writing system">
            {OPEN_FONT_SUBSETS.map((item) => {
              const active = subset === item.key;
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setSubset(item.key)}
                  className={cn(
                    "px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                    active
                      ? "bg-[var(--ubac-accent,#007AFF)] text-white border-transparent"
                      : resolvedDark
                        ? "bg-white/[0.04] border-white/10 text-[#EBEBF5]/75 hover:bg-white/[0.08]"
                        : "bg-white border-black/[0.09] text-[#1D1D1F]/72 hover:bg-black/[0.04]",
                  )}
                >
                  {item.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className={cn("rounded-[10px] border overflow-hidden", cardSurface)}>
          <div
            className={cn(
              "px-4 py-2 border-b flex items-center justify-between text-[11px] tabular-nums",
              dividerClass,
              mutedText,
              resolvedDark ? "bg-white/[0.02]" : "bg-[#F5F5F7]/70",
            )}
          >
            <span>Showing {filteredFonts.length.toLocaleString()} font families</span>
            <span>Real-time specimen previews</span>
          </div>

          {filteredFonts.length === 0 ? (
            <div className="px-6 py-10 text-center space-y-2">
              <p className={cn("text-[13px] font-medium", primaryText)}>
                No matching fonts found
              </p>
              <p className={cn("text-[12px]", mutedText)}>
                Try another search term, choose All scripts, or click Sync 2,300+ Fonts to refresh the library.
              </p>
            </div>
          ) : (
            <div
              ref={scrollParentRef}
              className="max-h-[420px] overflow-y-auto relative"
              style={{ contain: "strict" }}
            >
              <div
                style={{
                  height: `${rowVirtualizer.getTotalSize()}px`,
                  width: "100%",
                  position: "relative",
                }}
              >
                {virtualItems.map((virtualRow) => {
                  const entry = filteredFonts[virtualRow.index];
                  if (!entry) return null;
                  const isInstalling = installingFontId === entry.id;
                  const isCurrentDraft =
                    draftInterfaceFamily.toLowerCase() === entry.family.toLowerCase();

                  return (
                    <div
                      key={entry.id}
                      style={{
                        position: "absolute",
                        top: 0,
                        left: 0,
                        width: "100%",
                        height: `${virtualRow.size}px`,
                        transform: `translateY(${virtualRow.start}px)`,
                      }}
                      className={cn(
                        "px-4 flex items-center justify-between gap-4 border-b transition-colors",
                        dividerClass,
                        resolvedDark ? "hover:bg-white/[0.035]" : "hover:bg-black/[0.025]",
                      )}
                    >
                      <div className="min-w-0 flex-1 space-y-0.5">
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            style={{ fontFamily: `"${entry.family}", sans-serif` }}
                            className={cn("text-[16px] font-medium truncate leading-tight", primaryText)}
                          >
                            {entry.family}
                          </span>
                          <span
                            className={cn(
                              "text-[10px] px-1.5 py-0.5 rounded-[4px] border shrink-0 capitalize",
                              resolvedDark
                                ? "bg-white/[0.05] border-white/10 text-[#EBEBF5]/65"
                                : "bg-black/[0.035] border-black/[0.07] text-[#1D1D1F]/65",
                            )}
                          >
                            {entry.category}
                          </span>
                          {entry.variable && (
                            <span
                              className={cn(
                                "text-[10px] px-1.5 py-0.5 rounded-[4px] border shrink-0",
                                resolvedDark
                                  ? "bg-white/[0.05] border-white/10 text-[#EBEBF5]/65"
                                  : "bg-black/[0.035] border-black/[0.07] text-[#1D1D1F]/65",
                              )}
                            >
                              Variable
                            </span>
                          )}
                        </div>
                        <p
                          style={{ fontFamily: `"${entry.family}", sans-serif` }}
                          className={cn("text-[12px] truncate", mutedText)}
                        >
                          The quick brown fox jumps over 0123456789 · {entry.license}
                        </p>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        {entry.installed ? (
                          <MacButton
                            size="sm"
                            variant={isCurrentDraft ? "primary" : "secondary"}
                            disabled={isCurrentDraft}
                            onClick={() => onPreviewInstalledFont(entry)}
                          >
                            {isCurrentDraft ? (
                              <span className="inline-flex items-center gap-1">
                                <Check className="w-3.5 h-3.5" strokeWidth={2} />
                                Active
                              </span>
                            ) : (
                              "Preview"
                            )}
                          </MacButton>
                        ) : (
                          <MacButton
                            size="sm"
                            variant="secondary"
                            disabled={isInstalling}
                            onClick={() => void onInstallOpenFont(entry)}
                          >
                            {isInstalling ? (
                              <span className="inline-flex items-center gap-1.5">
                                <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                                Installing…
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1.5">
                                <Download className="w-3.5 h-3.5" strokeWidth={1.75} />
                                Install
                              </span>
                            )}
                          </MacButton>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
