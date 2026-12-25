import { useCallback, useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertCircle,
  Check,
  FilePlus2,
  Globe,
  Loader2,
  LogOut,
  Minus,
  Plus,
  RotateCcw,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  getPreviewFontCssFamily,
  pickFontFilesNative,
  requestAppLogout,
  ubacCall,
  UbacRpcError,
  type IEmojiPack,
  type IFontsWorkspace,
  type IOpenFontEntry,
  type IProgressEvent,
} from "@/shared/api-client";
import {
  DisclosureGroup,
  EmojiPreviewMenu,
  FluidSparkBar,
  FontPreviewMenu,
  GroupedList,
  MacButton,
  MacPopover,
  MacSheet,
  MacSlider,
  MacSwitch,
  SegmentedControl,
  SettingsRow,
} from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE, MACOS_SPRING_SNAPPY } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { LivePreviewStage } from "./LivePreviewStage";
import { OpenFontLibraryTab } from "./OpenFontLibraryTab";
import {
  APPLE_DEFAULT_FAMILIES,
  buildDraftFromWorkspace,
  clampSize,
  formatAntialiasingLabel,
  formatHintingLabel,
  isDraftEqual,
  pickFirstInstalled,
  type IDraftTypographyState,
} from "./types";

function SizeStepper({
  value,
  onChange,
  label,
}: {
  value: number;
  onChange: (next: number) => void;
  label: string;
}) {
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  return (
    <div
      className={cn(
        "inline-flex items-center rounded-[7px] border overflow-hidden shrink-0",
        resolvedDark
          ? "bg-white/[0.06] border-white/[0.12]"
          : "bg-[#F5F5F7] border-black/[0.09]",
      )}
      role="group"
      aria-label={`${label} font size`}
    >
      <button
        type="button"
        disabled={value <= 8}
        onClick={() => onChange(clampSize(value - 1))}
        aria-label={`Decrease ${label} size`}
        className={cn(
          "w-7 h-7 flex items-center justify-center transition-colors disabled:opacity-35 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[var(--ubac-accent,#007AFF)]",
          resolvedDark ? "hover:bg-white/10 text-white/85" : "hover:bg-black/[0.07] text-[#1D1D1F]",
        )}
      >
        <Minus className="w-3 h-3" strokeWidth={2} />
      </button>
      <span
        className={cn(
          "px-2 text-[12px] font-medium tabular-nums min-w-[44px] text-center select-none",
          resolvedDark ? "text-white/[0.92]" : "text-[#1D1D1F]",
        )}
      >
        {value} pt
      </span>
      <button
        type="button"
        disabled={value >= 24}
        onClick={() => onChange(clampSize(value + 1))}
        aria-label={`Increase ${label} size`}
        className={cn(
          "w-7 h-7 flex items-center justify-center transition-colors disabled:opacity-35 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[var(--ubac-accent,#007AFF)]",
          resolvedDark ? "hover:bg-white/10 text-white/85" : "hover:bg-black/[0.07] text-[#1D1D1F]",
        )}
      >
        <Plus className="w-3 h-3" strokeWidth={2} />
      </button>
    </div>
  );
}

export function TypographyPage() {
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const reducedMotion = useAppStore((s) => s.reducedMotion);
  const pushToast = useAppStore((s) => s.pushToast);

  const [workspace, setWorkspace] = useState<IFontsWorkspace | null>(null);
  const [savedDraft, setSavedDraft] = useState<IDraftTypographyState | null>(null);
  const [draft, setDraft] = useState<IDraftTypographyState | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<"studio" | "library">("studio");
  const [isCompiling, setIsCompiling] = useState(false);
  const [progress, setProgress] = useState<IProgressEvent | null>(null);
  const [compileError, setCompileError] = useState<string | null>(null);
  const [logoutSheetOpen, setLogoutSheetOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  const [addLangOpen, setAddLangOpen] = useState(false);
  const [importingFiles, setImportingFiles] = useState(false);
  const [removingSlug, setRemovingSlug] = useState<string | null>(null);
  const [syncingCatalog, setSyncingCatalog] = useState(false);
  const [syncStatusMessage, setSyncStatusMessage] = useState<string | null>(null);
  const [installingEmojiId, setInstallingEmojiId] = useState<string | null>(null);
  const [installingFontId, setInstallingFontId] = useState<string | null>(null);
  const [resettingDefaults, setResettingDefaults] = useState(false);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const ws = await ubacCall<IFontsWorkspace>("fonts.getWorkspace");
      const initial = buildDraftFromWorkspace(ws);
      setWorkspace(ws);
      setSavedDraft(initial);
      setDraft(initial);
      if (!ws.compileStatus.last_compile_ok && ws.compileStatus.last_compile_error) {
        setCompileError(ws.compileStatus.last_compile_error);
      }
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Could not load typography workspace.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const isDirty = useMemo(() => {
    if (!draft || !savedDraft) return false;
    return !isDraftEqual(draft, savedDraft);
  }, [draft, savedDraft]);

  const installedFontNames = useMemo(
    () => (workspace?.installedFonts ?? []).map((f) => f.family),
    [workspace],
  );

  const customFonts = useMemo(
    () => (workspace?.installedFonts ?? []).filter((f) => f.source === "ubac-custom"),
    [workspace],
  );

  const availableLanguagesToAdd = useMemo(() => {
    if (!workspace || !draft) return [];
    const active = new Set(draft.languageRules.map((r) => r.lang_code.toLowerCase()));
    return workspace.languageCatalog.filter((lp) => !active.has(lp.code.toLowerCase()));
  }, [workspace, draft]);

  const langByCode = useMemo(() => {
    const map = new Map<string, IFontsWorkspace["languageCatalog"][number]>();
    for (const lp of workspace?.languageCatalog ?? []) {
      map.set(lp.code.toLowerCase(), lp);
    }
    return map;
  }, [workspace]);

  const fontUrlByFamily = useMemo(() => {
    const map = new Map<string, string>();
    for (const f of workspace?.installedFonts ?? []) {
      if (f.fontUrl) map.set(f.family.toLowerCase(), f.fontUrl);
    }
    return map;
  }, [workspace]);

  const updateDraft = useCallback(
    (patch: Partial<IDraftTypographyState>) => {
      setDraft((prev) => (prev ? { ...prev, ...patch } : prev));
      setCompileError(null);
    },
    [],
  );

  const handleUseAppleDefaults = useCallback(() => {
    if (!workspace || !draft) return;
    const emojiNames = [
      ...workspace.installedEmojiFonts.map((f) => f.family),
      ...workspace.emojiPacks.filter((p) => p.installed).map((p) => p.family),
    ];
    updateDraft({
      interfaceFamily: pickFirstInstalled(
        installedFontNames,
        APPLE_DEFAULT_FAMILIES.interface,
        draft.interfaceFamily,
      ),
      interfaceSize: 11,
      documentFamily: pickFirstInstalled(
        installedFontNames,
        APPLE_DEFAULT_FAMILIES.document,
        draft.documentFamily,
      ),
      documentSize: 11,
      monospaceFamily: pickFirstInstalled(
        installedFontNames,
        APPLE_DEFAULT_FAMILIES.monospace,
        draft.monospaceFamily,
      ),
      monospaceSize: 11,
      emojiFamily: pickFirstInstalled(
        emojiNames,
        APPLE_DEFAULT_FAMILIES.emoji,
        draft.emojiFamily,
      ),
      scalingFactor: 1.0,
    });
    pushToast("Loaded Apple defaults into live preview. Click Apply Fonts to save.", "info");
  }, [workspace, draft, installedFontNames, updateDraft, pushToast]);

  const handleImportCustomFiles = useCallback(async () => {
    setImportingFiles(true);
    try {
      const paths = await pickFontFilesNative();
      if (!paths || paths.length === 0) return;
      const res = await ubacCall<{
        addedFamilies: string[];
        workspace: IFontsWorkspace;
      }>("fonts.importCustomFiles", { paths });
      setWorkspace(res.workspace);
      pushToast(
        res.addedFamilies.length > 0
          ? `Added ${res.addedFamilies.join(", ")}`
          : "Font files imported",
        "success",
      );
    } catch (err) {
      pushToast(
        err instanceof Error ? err.message : "Could not import font files.",
        "error",
      );
    } finally {
      setImportingFiles(false);
    }
  }, [pushToast]);

  const handleRemoveCustomFont = useCallback(
    async (slug: string, family: string) => {
      setRemovingSlug(slug);
      try {
        const res = await ubacCall<{ removed: boolean; workspace: IFontsWorkspace }>(
          "fonts.removeCustomFont",
          { slug },
        );
        setWorkspace(res.workspace);
        pushToast(`Removed custom font ${family}`, "info");
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : "Failed to remove custom font.",
          "error",
        );
      } finally {
        setRemovingSlug(null);
      }
    },
    [pushToast],
  );

  const handleApplyDraft = useCallback(async () => {
    if (!draft) return;
    setIsCompiling(true);
    setCompileError(null);
    setProgress({ id: "start", fraction: 0.08, message: "Preparing unified font stack…" });
    try {
      const res = await ubacCall<{
        warnings: string[];
        glyphCount: number;
        workspace: IFontsWorkspace;
      }>(
        "fonts.applyDraft",
        { ...draft },
        (ev) => setProgress(ev),
      );
      const nextSaved = buildDraftFromWorkspace(res.workspace);
      setWorkspace(res.workspace);
      setSavedDraft(nextSaved);
      setDraft(nextSaved);
      setProgress(null);
      pushToast(
        res.glyphCount > 0
          ? `Compiled ${res.glyphCount.toLocaleString()} glyphs into Ubac Sans`
          : "Fonts applied system-wide",
        "success",
      );
      setLogoutSheetOpen(true);
    } catch (err) {
      const detail =
        err instanceof UbacRpcError && err.details
          ? `${err.message}: ${err.details}`
          : err instanceof Error
            ? err.message
            : "Unknown compilation error";
      setCompileError(detail);
      setProgress(null);
      pushToast("Compilation failed. Kept your previous working Ubac Sans font.", "error");
    } finally {
      setIsCompiling(false);
    }
  }, [draft, pushToast]);

  const handleResetToUbuntuDefault = useCallback(async () => {
    setResettingDefaults(true);
    setCompileError(null);
    try {
      const res = await ubacCall<{
        actions: string[];
        workspace: IFontsWorkspace;
      }>("fonts.resetDefaults", { removeCustom: false });
      const nextSaved = buildDraftFromWorkspace(res.workspace);
      setWorkspace(res.workspace);
      setSavedDraft(nextSaved);
      setDraft(nextSaved);
      pushToast("Restored Ubuntu default fonts", "info");
    } catch (err) {
      pushToast(
        err instanceof Error ? err.message : "Could not reset fonts to Ubuntu default.",
        "error",
      );
    } finally {
      setResettingDefaults(false);
    }
  }, [pushToast]);

  const handleDiscard = useCallback(() => {
    if (!savedDraft) return;
    setDraft({
      ...savedDraft,
      languageRules: savedDraft.languageRules.map((r) => ({ ...r })),
    });
    setCompileError(null);
    pushToast("Discarded unsaved preview changes", "info");
  }, [savedDraft, pushToast]);

  const handleAddLanguage = useCallback(
    (langCode: string) => {
      if (!draft || !workspace) return;
      const defaultSans =
        workspace.installedFonts.find((f) =>
          f.langs.some((l) => l.toLowerCase().startsWith(langCode.toLowerCase())),
        )?.family || draft.interfaceFamily;
      updateDraft({
        languageRules: [
          ...draft.languageRules,
          {
            lang_code: langCode,
            sans_family: defaultSans,
            serif_family: draft.documentFamily,
            mono_family: draft.monospaceFamily,
          },
        ],
      });
      setAddLangOpen(false);
    },
    [draft, workspace, updateDraft],
  );

  const handleUpdateLanguageFont = useCallback(
    (langCode: string, sansFamily: string) => {
      if (!draft) return;
      updateDraft({
        languageRules: draft.languageRules.map((r) =>
          r.lang_code === langCode ? { ...r, sans_family: sansFamily } : r,
        ),
      });
    },
    [draft, updateDraft],
  );

  const handleRemoveLanguage = useCallback(
    (langCode: string) => {
      if (!draft) return;
      updateDraft({
        languageRules: draft.languageRules.filter((r) => r.lang_code !== langCode),
      });
    },
    [draft, updateDraft],
  );

  const handleSyncOpenCatalog = useCallback(async () => {
    setSyncingCatalog(true);
    setSyncStatusMessage(null);
    try {
      const res = await ubacCall<{
        statusMessage: string;
        openFonts: IOpenFontEntry[];
      }>("fonts.syncOpenCatalog");
      setWorkspace((prev) =>
        prev ? { ...prev, openFonts: res.openFonts } : prev,
      );
      setSyncStatusMessage(
        res.statusMessage || `Synced ${res.openFonts.length.toLocaleString()} open-source fonts.`,
      );
    } catch (err) {
      pushToast(
        err instanceof Error ? err.message : "Could not sync font catalog.",
        "error",
      );
    } finally {
      setSyncingCatalog(false);
    }
  }, [pushToast]);

  const handleInstallOpenFont = useCallback(
    async (entry: IOpenFontEntry) => {
      setInstallingFontId(entry.id);
      try {
        const res = await ubacCall<{
          installedFamily: string;
          workspace: IFontsWorkspace;
        }>("fonts.installOpenFont", { id: entry.id });
        setWorkspace(res.workspace);
        pushToast(`Installed ${res.installedFamily}, ready to preview`, "success");
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : `Failed to install ${entry.family}.`,
          "error",
        );
      } finally {
        setInstallingFontId(null);
      }
    },
    [pushToast],
  );

  const handleInstallEmojiPack = useCallback(
    async (pack: IEmojiPack) => {
      setInstallingEmojiId(pack.id);
      try {
        const res = await ubacCall<{
          installedFamily: string;
          workspace: IFontsWorkspace;
        }>("fonts.installEmojiPack", { id: pack.id });
        setWorkspace(res.workspace);
        updateDraft({ emojiFamily: res.installedFamily });
        pushToast(`Installed ${res.installedFamily}, previewing live now`, "success");
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : `Failed to install ${pack.family}.`,
          "error",
        );
      } finally {
        setInstallingEmojiId(null);
      }
    },
    [updateDraft, pushToast],
  );

  const handleLogoutNow = useCallback(async () => {
    setLoggingOut(true);
    try {
      await requestAppLogout(350);
    } catch (err) {
      pushToast(
        err instanceof Error ? err.message : "Could not trigger logout automatically.",
        "error",
      );
      setLoggingOut(false);
    }
  }, [pushToast]);

  const primaryText = resolvedDark ? "text-white/[0.92]" : "text-[#1D1D1F]";
  const mutedText = resolvedDark ? "text-[#EBEBF5]/64" : "text-[#1D1D1F]/64";
  const selectClass = cn(
    "h-8 rounded-[7px] border px-2.5 text-[12px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
    resolvedDark
      ? "bg-[#323234] border-white/[0.14] text-white/[0.92]"
      : "bg-white border-black/[0.12] text-[#1D1D1F]",
  );

  if (loading) {
    return (
      <div className="py-20 flex flex-col items-center justify-center gap-3">
        <Loader2 className={cn("w-5 h-5 animate-spin", mutedText)} strokeWidth={2} />
        <p className={cn("text-[13px]", mutedText)}>Loading your fonts and emoji studio…</p>
      </div>
    );
  }

  if (loadError || !workspace || !draft) {
    return (
      <div
        className={cn(
          "rounded-[12px] border p-6 space-y-3",
          resolvedDark
            ? "bg-[#FF453A]/10 border-[#FF453A]/25 text-[#FF9B95]"
            : "bg-[#FF3B30]/8 border-[#FF3B30]/20 text-[#9B1C14]",
        )}
      >
        <div className="flex items-center gap-2 font-semibold text-[14px]">
          <AlertCircle className="w-4 h-4" strokeWidth={2} />
          <span>Unable to load Fonts &amp; Emojis</span>
        </div>
        <p className="text-[12px] leading-[1.45]">{loadError}</p>
        <MacButton size="sm" variant="secondary" onClick={() => void loadWorkspace()}>
          Try Again
        </MacButton>
      </div>
    );
  }

  const totalBrowserProfiles =
    workspace.browserTargets.chromiumCount + workspace.browserTargets.firefoxCount;

  return (
    <div className="space-y-5 pb-8">
      {/* Page Heading */}
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className={cn("text-[22px] font-bold tracking-[-0.02em] leading-tight", primaryText)}>
            Fonts &amp; Emojis
          </h1>
          <p className={cn("text-[13px] max-w-[60ch]", mutedText)}>
            Preview every typeface and emoji style live right here before applying across Ubuntu and your browsers.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MacButton
            size="sm"
            variant="secondary"
            onClick={handleUseAppleDefaults}
          >
            <span className="inline-flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" strokeWidth={1.75} />
              Use Apple Defaults
            </span>
          </MacButton>
          <MacButton
            size="sm"
            variant="secondary"
            disabled={importingFiles}
            onClick={() => void handleImportCustomFiles()}
          >
            <span className="inline-flex items-center gap-1.5">
              {importingFiles ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
              ) : (
                <FilePlus2 className="w-3.5 h-3.5" strokeWidth={1.75} />
              )}
              Add Font File…
            </span>
          </MacButton>
        </div>
      </header>

      {/* Non-blocking compilation failure recovery banner */}
      <AnimatePresence>
        {compileError && (
          <motion.div
            initial={reducedMotion ? false : { opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reducedMotion ? undefined : { opacity: 0, y: -4 }}
            transition={{ duration: 0.18, ease: MACOS_EASE }}
            role="alert"
            className={cn(
              "rounded-[10px] border p-3.5 flex items-start justify-between gap-3",
              resolvedDark
                ? "bg-[#FF453A]/12 border-[#FF453A]/30 text-[#FFB4AF]"
                : "bg-[#FF3B30]/8 border-[#FF3B30]/25 text-[#8F1A13]",
            )}
          >
            <div className="flex items-start gap-2.5 min-w-0">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={2} />
              <div className="space-y-0.5 min-w-0">
                <p className="text-[13px] font-semibold">
                  Could not apply the new font stack. Kept your previous working Ubac Sans font safely.
                </p>
                <p className="text-[12px] opacity-90 break-words">{compileError}</p>
              </div>
            </div>
            <MacButton size="sm" variant="ghost" onClick={() => setCompileError(null)}>
              Dismiss
            </MacButton>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Live compilation progress bar */}
      {isCompiling && progress && (
        <div
          className={cn(
            "rounded-[10px] border px-4 py-3 space-y-2",
            resolvedDark
              ? "bg-white/[0.05] border-white/10"
              : "bg-white border-black/[0.08]",
          )}
        >
          <div className="flex items-center justify-between text-[12px]">
            <span className={cn("font-medium", primaryText)}>
              {progress.message || "Compiling unified Ubac font…"}
            </span>
            <span className={cn("tabular-nums", mutedText)}>
              {Math.round(Math.max(0.05, Math.min(1, progress.fraction)) * 100)}%
            </span>
          </div>
          <FluidSparkBar fraction={progress.fraction} />
        </div>
      )}

      {/* Pinned Interactive Editable Live Demo Stage */}
      <LivePreviewStage
        workspace={workspace}
        draft={draft}
        isDirty={isDirty}
        isCompiling={isCompiling}
        compileError={compileError}
      />

      {/* Sub-tabs */}
      <div className="flex items-center justify-between gap-3 pt-1">
        <SegmentedControl
          value={activeTab}
          onChange={(v) => setActiveTab(v as "studio" | "library")}
          options={[
            { value: "studio", label: "Fonts & Emojis" },
            { value: "library", label: "Get More Fonts & Emojis" },
          ]}
        />
        {workspace.compileStatus.last_compiled_summary && (
          <span className={cn("text-[11px] tabular-nums hidden sm:inline truncate max-w-[260px]", mutedText)}>
            {workspace.compileStatus.glyph_count > 0
              ? `${workspace.compileStatus.glyph_count.toLocaleString()} glyphs active`
              : workspace.compileStatus.last_compiled_summary}
          </span>
        )}
      </div>

      {activeTab === "studio" ? (
        <div className="space-y-5">
          {/* Base Fonts & Emoji */}
          <GroupedList title="Base Fonts & Emoji">
            <SettingsRow
              title="System Interface Font"
              description="Menus, sidebars, buttons, dialogs, and app labels"
              control={
                <div className="flex items-center gap-2 flex-wrap justify-end">
                  <FontPreviewMenu
                    fonts={workspace.installedFonts}
                    value={draft.interfaceFamily}
                    sampleText="The quick brown fox · 0123456789"
                    onSelect={(family) => updateDraft({ interfaceFamily: family })}
                    ariaLabel="System Interface Font"
                  />
                  <SizeStepper
                    label="System Interface"
                    value={draft.interfaceSize}
                    onChange={(size) => updateDraft({ interfaceSize: size })}
                  />
                </div>
              }
            />

            <SettingsRow
              title="Reading & Books Font"
              description="Documents, articles, notes, and serif web pages"
              control={
                <div className="flex items-center gap-2 flex-wrap justify-end">
                  <FontPreviewMenu
                    fonts={workspace.installedFonts}
                    value={draft.documentFamily}
                    sampleText="Good typography lets the story breathe."
                    onSelect={(family) => updateDraft({ documentFamily: family })}
                    ariaLabel="Reading and Books Font"
                  />
                  <SizeStepper
                    label="Reading & Books"
                    value={draft.documentSize}
                    onChange={(size) => updateDraft({ documentSize: size })}
                  />
                </div>
              }
            />

            <SettingsRow
              title="Coding & Terminal Font"
              description="Code editors, terminal windows, and fixed-width logs"
              control={
                <div className="flex items-center gap-2 flex-wrap justify-end">
                  <FontPreviewMenu
                    fonts={workspace.installedFonts}
                    value={draft.monospaceFamily}
                    sampleText="const ok = 0O1lI != <=>;"
                    onSelect={(family) => updateDraft({ monospaceFamily: family })}
                    ariaLabel="Coding and Terminal Font"
                  />
                  <SizeStepper
                    label="Coding & Terminal"
                    value={draft.monospaceSize}
                    onChange={(size) => updateDraft({ monospaceSize: size })}
                  />
                </div>
              }
            />

            <SettingsRow
              title="Emoji Style"
              description="Color emojis shown across chats, browsers, and pickers"
              control={
                <EmojiPreviewMenu
                  installedEmojiFonts={workspace.installedEmojiFonts}
                  packs={workspace.emojiPacks}
                  value={draft.emojiFamily}
                  onSelect={(family) => updateDraft({ emojiFamily: family })}
                  ariaLabel="Emoji Style"
                />
              }
            />
          </GroupedList>

          {/* Clarity, Hinting & Browsers */}
          <DisclosureGroup title="Clarity, Hinting & Browsers" defaultOpen={false}>
            <div className="divide-y divide-black/[0.06] dark:divide-white/[0.08]">
              <SettingsRow
                title="Font Smoothing (Antialiasing)"
                description="Choose subpixel clarity for LCD displays or Mac-style grayscale smoothing"
                control={
                  <select
                    aria-label="Font smoothing antialiasing"
                    value={draft.antialiasing}
                    onChange={(e) => updateDraft({ antialiasing: e.target.value })}
                    className={selectClass}
                  >
                    {workspace.antialiasingOptions.map((opt) => (
                      <option key={opt} value={opt}>
                        {formatAntialiasingLabel(opt)}
                      </option>
                    ))}
                  </select>
                }
              />

              <SettingsRow
                title="Shape Hinting"
                description="How tightly glyph stems snap to the display pixel grid"
                control={
                  <select
                    aria-label="Font hinting"
                    value={draft.hinting}
                    onChange={(e) => updateDraft({ hinting: e.target.value })}
                    className={selectClass}
                  >
                    {workspace.hintingOptions.map((opt) => (
                      <option key={opt} value={opt}>
                        {formatHintingLabel(opt)}
                      </option>
                    ))}
                  </select>
                }
              />

              <SettingsRow
                title="Text Scale"
                description="Resize interface text gently without changing screen resolution"
                control={
                  <div className="flex items-center gap-3 min-w-[200px]">
                    <div className="flex-1">
                      <MacSlider
                        min={0.75}
                        max={1.75}
                        step={0.05}
                        value={draft.scalingFactor}
                        onChange={(val) => updateDraft({ scalingFactor: Number(val.toFixed(2)) })}
                        ariaLabel="Text scaling factor"
                      />
                    </div>
                    <span className={cn("text-[12px] font-medium tabular-nums w-11 text-right", primaryText)}>
                      {Math.round(draft.scalingFactor * 100)}%
                    </span>
                  </div>
                }
              />

              <SettingsRow
                title="Sync compiled Ubac font with Chrome, Brave & Firefox"
                description={
                  totalBrowserProfiles > 0
                    ? `Detected ${workspace.browserTargets.chromiumCount} Chromium and ${workspace.browserTargets.firefoxCount} Firefox profile${totalBrowserProfiles === 1 ? "" : "s"}.`
                    : "Applies automatically when browser profiles are present."
                }
                control={
                  <MacSwitch
                    checked={draft.syncBrowsers}
                    onCheckedChange={(checked) => updateDraft({ syncBrowsers: checked })}
                    ariaLabel="Sync compiled Ubac font with Chrome, Brave & Firefox"
                  />
                }
              />
            </div>
          </DisclosureGroup>

          {/* World Language Fonts */}
          <section className="space-y-2.5">
            <div className="flex items-center justify-between gap-2 px-1">
              <div className="flex items-center gap-2">
                <Globe className={cn("w-4 h-4", mutedText)} strokeWidth={1.75} />
                <h3 className={cn("text-[14px] font-semibold", primaryText)}>
                  World Language Fonts
                </h3>
              </div>

              <MacPopover
                open={addLangOpen}
                onOpenChange={setAddLangOpen}
                trigger={
                  <MacButton
                    size="sm"
                    variant="secondary"
                    disabled={availableLanguagesToAdd.length === 0}
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <Plus className="w-3.5 h-3.5" strokeWidth={2} />
                      Add Language…
                    </span>
                  </MacButton>
                }
              >
                <div className="w-[260px] max-h-[280px] overflow-y-auto p-1 space-y-0.5">
                  {availableLanguagesToAdd.length === 0 ? (
                    <p className={cn("text-[12px] px-2.5 py-2", mutedText)}>
                      Every supported language already has a rule.
                    </p>
                  ) : (
                    availableLanguagesToAdd.map((lp) => (
                      <button
                        key={lp.code}
                        type="button"
                        onClick={() => handleAddLanguage(lp.code)}
                        className={cn(
                          "w-full text-left px-2.5 py-2 rounded-[6px] transition-colors flex flex-col gap-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                          resolvedDark
                            ? "hover:bg-white/[0.09] text-white/[0.92]"
                            : "hover:bg-black/[0.05] text-[#1D1D1F]",
                        )}
                      >
                        <span className="text-[12px] font-medium">{lp.name}</span>
                        <span className={cn("text-[11px] truncate", mutedText)}>
                          {lp.sample_text}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              </MacPopover>
            </div>

            <GroupedList>
              {draft.languageRules.length === 0 ? (
                <div className="px-4 py-6 text-center space-y-1">
                  <p className={cn("text-[13px] font-medium", primaryText)}>
                    Using automatic system language fallbacks
                  </p>
                  <p className={cn("text-[12px]", mutedText)}>
                    Add Urdu, Arabic, Hindi, Japanese, or another script to pick its exact typeface.
                  </p>
                </div>
              ) : (
                draft.languageRules.map((rule) => {
                  const meta = langByCode.get(rule.lang_code.toLowerCase());
                  const sampleText = meta?.sample_text || "The quick brown fox 123";
                  const isRtl = ["ur", "ar", "fa", "he"].includes(rule.lang_code.toLowerCase());
                  const previewCss = getPreviewFontCssFamily(
                    rule.sans_family,
                    fontUrlByFamily.get(rule.sans_family.toLowerCase()),
                  );

                  return (
                    <div
                      key={rule.lang_code}
                      className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-4 py-3"
                    >
                      <div className="min-w-0 flex-1">
                        <div className={cn("text-[13px] font-medium leading-snug", primaryText)}>
                          {meta?.name || rule.lang_code.toUpperCase()}
                        </div>
                        <span
                          dir={isRtl ? "rtl" : "ltr"}
                          style={{ fontFamily: previewCss }}
                          className={cn(
                            "block text-[13.5px] mt-0.5 py-0.5 truncate",
                            rule.lang_code.toLowerCase() === "ur" ? "leading-[2.2]" : "leading-[1.6]",
                            isRtl ? "text-right" : "text-left",
                            primaryText,
                          )}
                        >
                          {sampleText}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <FontPreviewMenu
                          fonts={workspace.installedFonts}
                          value={rule.sans_family}
                          sampleText={sampleText}
                          preferredLang={rule.lang_code}
                          onSelect={(fam) => handleUpdateLanguageFont(rule.lang_code, fam)}
                          ariaLabel={`Font for ${meta?.name || rule.lang_code}`}
                        />
                        <button
                          type="button"
                          onClick={() => handleRemoveLanguage(rule.lang_code)}
                          aria-label={`Reset ${meta?.name || rule.lang_code} to default`}
                          title="Reset language to default"
                          className={cn(
                            "w-7 h-7 rounded-[6px] inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                            mutedText,
                            resolvedDark
                              ? "hover:bg-[#FF453A]/20 hover:text-[#FF8780]"
                              : "hover:bg-[#FF3B30]/12 hover:text-[#B82018]",
                          )}
                        >
                          <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </GroupedList>
          </section>

          {/* Imported Custom Fonts (Collapsed by default) */}
          <DisclosureGroup
            title={`Imported Custom Fonts (${customFonts.length})`}
            defaultOpen={false}
          >
            {customFonts.length === 0 ? (
              <div className="px-4 py-5 flex flex-wrap items-center justify-between gap-3">
                <p className={cn("text-[12px]", mutedText)}>
                  No custom font files imported yet. Add `.ttf`, `.otf`, or `.woff2` files anytime.
                </p>
                <MacButton
                  size="sm"
                  variant="secondary"
                  disabled={importingFiles}
                  onClick={() => void handleImportCustomFiles()}
                >
                  Add Font File…
                </MacButton>
              </div>
            ) : (
              <div className="divide-y divide-black/[0.06] dark:divide-white/[0.08]">
                {customFonts.map((font) => (
                  <div
                    key={font.slug}
                    className="flex items-center justify-between gap-4 px-4 py-3"
                  >
                    <div className="min-w-0 flex-1">
                      <div
                        style={{ fontFamily: getPreviewFontCssFamily(font.family, font.fontUrl) }}
                        className={cn("text-[13.5px] font-medium truncate", primaryText)}
                      >
                        {font.family}
                      </div>
                      <div className={cn("text-[12px]", mutedText)}>
                        {font.styles.length} style{font.styles.length === 1 ? "" : "s"} · {font.category}
                      </div>
                    </div>
                    <MacButton
                      size="sm"
                      variant="ghost"
                      disabled={removingSlug === font.slug}
                      onClick={() => void handleRemoveCustomFont(font.slug, font.family)}
                    >
                      {removingSlug === font.slug ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[#FF453A]">
                          <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                          Remove
                        </span>
                      )}
                    </MacButton>
                  </div>
                ))}
              </div>
            )}
          </DisclosureGroup>

          {/* Accessible Reset button when clean */}
          {!isDirty && (
            <div className="flex items-center justify-end pt-1">
              <MacButton
                size="sm"
                variant="ghost"
                disabled={resettingDefaults || isCompiling}
                onClick={() => void handleResetToUbuntuDefault()}
              >
                <span className="inline-flex items-center gap-1.5">
                  {resettingDefaults ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                  ) : (
                    <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} />
                  )}
                  Reset to Ubuntu Default
                </span>
              </MacButton>
            </div>
          )}
        </div>
      ) : (
        <OpenFontLibraryTab
          workspace={workspace}
          draftEmojiFamily={draft.emojiFamily}
          draftInterfaceFamily={draft.interfaceFamily}
          onPreviewEmoji={(family) => {
            updateDraft({ emojiFamily: family });
            pushToast(`Previewing ${family} live above. Click Apply Fonts to save.`, "info");
          }}
          onInstallEmojiPack={handleInstallEmojiPack}
          onSyncOpenCatalog={handleSyncOpenCatalog}
          onInstallOpenFont={handleInstallOpenFont}
          onPreviewInstalledFont={(entry) => {
            const patch: Partial<IDraftTypographyState> =
              entry.category === "serif"
                ? { documentFamily: entry.family }
                : entry.category === "monospace"
                  ? { monospaceFamily: entry.family }
                  : { interfaceFamily: entry.family };
            updateDraft(patch);
            pushToast(`Previewing ${entry.family} live above. Click Apply Fonts to save.`, "info");
          }}
          syncingCatalog={syncingCatalog}
          installingEmojiId={installingEmojiId}
          installingFontId={installingFontId}
          syncStatusMessage={syncStatusMessage}
        />
      )}

      {/* Docked Frosted Draft Action Bar */}
      <AnimatePresence>
        {isDirty && (
          <motion.div
            initial={reducedMotion ? false : { opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reducedMotion ? undefined : { opacity: 0, y: 8 }}
            transition={reducedMotion ? { duration: 0.01 } : MACOS_SPRING_SNAPPY}
            className={cn(
              "sticky bottom-0 -mx-6 -mb-5 z-40 border-t px-6 py-3 flex flex-wrap items-center justify-between gap-3 backdrop-blur-2xl backdrop-saturate-150",
              resolvedDark
                ? "bg-[#232326]/96 border-white/[0.12] shadow-[0_-10px_28px_rgba(0,0,0,0.42)]"
                : "bg-[#F5F5F7]/96 border-black/[0.10] shadow-[0_-8px_24px_rgba(0,0,0,0.10)]",
            )}
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="w-2 h-2 rounded-full bg-[#FF9F0A] shrink-0" aria-hidden="true" />
              <span className={cn("text-[13px] font-medium truncate", primaryText)}>
                Unsaved font preview changes
              </span>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              <MacButton
                size="sm"
                variant="ghost"
                disabled={isCompiling || resettingDefaults}
                onClick={handleDiscard}
              >
                Discard
              </MacButton>
              <MacButton
                size="sm"
                variant="secondary"
                disabled={isCompiling || resettingDefaults}
                onClick={() => void handleResetToUbuntuDefault()}
              >
                Reset to Ubuntu Default
              </MacButton>
              <MacButton
                size="sm"
                variant="primary"
                disabled={isCompiling}
                onClick={() => void handleApplyDraft()}
              >
                {isCompiling ? (
                  <span className="inline-flex items-center gap-1.5">
                    <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                    Compiling…
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5">
                    <Check className="w-3.5 h-3.5" strokeWidth={2} />
                    Apply Fonts
                  </span>
                )}
              </MacButton>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Post-Apply Session Logout Prompt Sheet */}
      <MacSheet
        open={logoutSheetOpen}
        onOpenChange={setLogoutSheetOpen}
        title="Your new fonts are compiled"
      >
        <div className="space-y-4">
          <p className={cn("text-[13px] leading-[1.5]", mutedText)}>
            Ubac compiled and activated your unified font stack across desktop settings and browsers. Log out and sign back in so already-open apps pick up every glyph and emoji cleanly.
          </p>
          <div className="flex items-center justify-end gap-2 pt-1">
            <MacButton
              size="sm"
              variant="secondary"
              disabled={loggingOut}
              onClick={() => setLogoutSheetOpen(false)}
            >
              Later
            </MacButton>
            <MacButton
              size="sm"
              variant="primary"
              disabled={loggingOut}
              onClick={() => void handleLogoutNow()}
            >
              <span className="inline-flex items-center gap-1.5">
                {loggingOut ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                ) : (
                  <LogOut className="w-3.5 h-3.5" strokeWidth={1.75} />
                )}
                Log Out Now to Update Every App
              </span>
            </MacButton>
          </div>
        </div>
      </MacSheet>
    </div>
  );
}
