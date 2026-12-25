import { useCallback, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Check,
  ChevronDown,
  Image as ImageIcon,
  Layers,
  Loader2,
  RotateCcw,
  Sparkles,
  Undo2,
} from "lucide-react";
import type { ColorSchemeMode, IAppearanceState } from "@/shared/api-client";
import { requestAppLogout, ubacCall } from "@/shared/api-client";
import {
  BlueTickItem,
  GroupedList,
  MacButton,
  MacSheet,
  SettingsRow,
} from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE, MACOS_SPRING_SNAPPY } from "@/shared/tokens";
import { DesktopPreviewCard } from "./DesktopPreviewCard";
import { WallpaperGallerySheet } from "./WallpaperGallerySheet";
import {
  buildHeroGradient,
  extractFriendlyError,
  FALLBACK_ACCENTS,
  formatPictureOption,
  normalizeSuiteChecklist,
  PREVIEW_ICON_ORDER,
} from "./appearanceUtils";

const SCHEME_CARDS: Array<{ mode: ColorSchemeMode; label: string }> = [
  { mode: "prefer-light", label: "Light" },
  { mode: "prefer-dark", label: "Dark" },
  { mode: "default", label: "Auto" },
];

export function AppearancePage() {
  const appearance = useAppStore((s) => s.appearance);
  const colorScheme = useAppStore((s) => s.colorScheme);
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const accentSlug = useAppStore((s) => s.accentSlug);
  const reducedMotion = useAppStore((s) => s.reducedMotion);
  const setAppearance = useAppStore((s) => s.setAppearance);
  const setThemePreview = useAppStore((s) => s.setThemePreview);
  const pushToast = useAppStore((s) => s.pushToast);

  const [heroExpanded, setHeroExpanded] = useState(false);
  const [applyingSuite, setApplyingSuite] = useState(false);
  const [updatingScheme, setUpdatingScheme] = useState(false);
  const [updatingAccent, setUpdatingAccent] = useState<string | null>(null);
  const [applyingIconPack, setApplyingIconPack] = useState<string | null>(null);
  const [undoingIcons, setUndoingIcons] = useState(false);
  const [updatingFit, setUpdatingFit] = useState(false);

  const [galleryOpen, setGalleryOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [uninstallPackage, setUninstallPackage] = useState(false);
  const [resetting, setResetting] = useState(false);

  const palette = useMemo(() => {
    const src = appearance?.accentPalette;
    return src && src.length > 0 ? src : FALLBACK_ACCENTS;
  }, [appearance?.accentPalette]);

  const heroGradient = useMemo(
    () => buildHeroGradient(accentSlug, resolvedDark, palette),
    [accentSlug, resolvedDark, palette],
  );

  const checklist = useMemo(
    () => normalizeSuiteChecklist(appearance?.suiteStatus.items),
    [appearance?.suiteStatus.items],
  );

  const suiteApplied = Boolean(appearance?.suiteStatus.allApplied || appearance?.suiteStatus.coreApplied);
  const iconPacks = appearance?.iconPacks ?? [];
  const previousIconRestore = appearance?.previousIconRestore ?? null;
  const wallpaperSummary = appearance?.wallpaperSummary;
  const availableOptions = wallpaperSummary?.availableOptions ?? ["zoom", "scaled", "centered", "stretched"];

  const handleApplySuite = useCallback(async () => {
    setApplyingSuite(true);
    try {
      const res = await ubacCall<{
        warnings: string[];
        appliedSteps: string[];
        shouldLogout: boolean;
        state: IAppearanceState;
      }>("appearance.applySuite");
      setAppearance(res.state);
      if (res.shouldLogout) {
        pushToast("Ubac applied. Logging out to finish setup…", "success");
        await requestAppLogout(450);
      } else {
        pushToast(
          res.warnings?.length
            ? "Ubac updated with a minor note."
            : "Ubac macOS Experience is up to date.",
          res.warnings?.length ? "warning" : "success",
        );
      }
    } catch (err) {
      pushToast(extractFriendlyError(err, "Could not apply the Ubac suite."), "error");
    } finally {
      setApplyingSuite(false);
    }
  }, [pushToast, setAppearance]);

  const handleSelectScheme = useCallback(
    async (mode: ColorSchemeMode) => {
      setThemePreview(mode, accentSlug);
      setUpdatingScheme(true);
      try {
        const res = await ubacCall<{ state: IAppearanceState }>("appearance.setColorScheme", {
          scheme: mode,
        });
        setAppearance(res.state);
      } catch (err) {
        pushToast(extractFriendlyError(err, "Could not update Light/Dark mode."), "error");
      } finally {
        setUpdatingScheme(false);
      }
    },
    [accentSlug, pushToast, setAppearance, setThemePreview],
  );

  const handleSelectAccent = useCallback(
    async (slug: string) => {
      setThemePreview(colorScheme, slug);
      setUpdatingAccent(slug);
      try {
        const res = await ubacCall<{
          variantAdjusted?: boolean;
          notice?: string;
          state: IAppearanceState;
        }>("appearance.setAccentColor", { accent: slug });
        setAppearance(res.state);
        if (res.variantAdjusted && res.notice) {
          pushToast(res.notice, "info");
        }
      } catch (err) {
        pushToast(extractFriendlyError(err, "Could not update the accent color."), "error");
      } finally {
        setUpdatingAccent(null);
      }
    },
    [colorScheme, pushToast, setAppearance, setThemePreview],
  );

  const handleApplyIconPack = useCallback(
    async (internalName: string, label: string) => {
      setApplyingIconPack(internalName);
      try {
        const res = await ubacCall<{ state: IAppearanceState }>("appearance.applyIconPack", {
          iconTheme: internalName,
        });
        setAppearance(res.state);
        pushToast(`Switched to ${label}`, "success");
      } catch (err) {
        pushToast(extractFriendlyError(err, "Could not switch icon style."), "error");
      } finally {
        setApplyingIconPack(null);
      }
    },
    [pushToast, setAppearance],
  );

  const handleUndoIcons = useCallback(async () => {
    setUndoingIcons(true);
    try {
      const res = await ubacCall<{ restoredId: string | null; state: IAppearanceState }>(
        "appearance.restorePreviousIcons",
      );
      setAppearance(res.state);
      pushToast("Previous icon style restored", "success");
    } catch (err) {
      pushToast(extractFriendlyError(err, "Could not undo the previous icon change."), "error");
    } finally {
      setUndoingIcons(false);
    }
  }, [pushToast, setAppearance]);

  const handleChangeFit = useCallback(
    async (option: string) => {
      setUpdatingFit(true);
      try {
        const res = await ubacCall<{ state: IAppearanceState }>("wallpapers.setPictureOptions", {
          option,
        });
        setAppearance(res.state);
      } catch (err) {
        pushToast(extractFriendlyError(err, "Could not change wallpaper fit."), "error");
      } finally {
        setUpdatingFit(false);
      }
    },
    [pushToast, setAppearance],
  );

  const handleConfirmReset = useCallback(async () => {
    setResetting(true);
    try {
      const res = await ubacCall<{ ok: boolean; message: string }>(
        "appearance.resetToUbuntuDefaults",
        { uninstallPackage },
      );
      if (!res.ok) {
        pushToast(res.message || "Reset was cancelled.", "warning");
        setResetting(false);
        return;
      }
      setResetOpen(false);
      pushToast("Ubuntu defaults restored. Signing out…", "info");
      await requestAppLogout(450);
    } catch (err) {
      pushToast(extractFriendlyError(err, "Could not restore Ubuntu defaults."), "error");
    } finally {
      setResetting(false);
    }
  }, [pushToast, uninstallPackage]);

  return (
    <div className="mx-auto flex w-full max-w-[820px] flex-col gap-7 pb-10">
      {/* Liquid-Glass Hero Banner */}
      <section
        className="relative overflow-hidden rounded-[14px]"
        style={{
          backgroundColor: heroGradient.baseBg,
          border: "1px solid var(--macos-separator)",
          boxShadow: resolvedDark
            ? "0 14px 36px rgba(0, 0, 0, 0.34)"
            : "0 12px 30px rgba(15, 23, 42, 0.08)",
        }}
      >
        {/* Live smooth 2-color accent gradient backdrop */}
        <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
          <div
            className="absolute -left-16 -top-20 h-[280px] w-[360px] rounded-full transition-colors duration-700"
            style={{
              background: `radial-gradient(circle, ${heroGradient.orb1} 0%, transparent 70%)`,
              filter: "blur(32px)",
            }}
          />
          <div
            className="absolute -bottom-24 right-0 h-[300px] w-[380px] rounded-full transition-colors duration-700"
            style={{
              background: `radial-gradient(circle, ${heroGradient.orb2} 0%, transparent 70%)`,
              filter: "blur(38px)",
            }}
          />
        </div>

        {/* Frosted glass inner surface */}
        <div
          className="relative z-10 p-6"
          style={{
            backgroundColor: resolvedDark
              ? "rgba(22, 24, 32, 0.44)"
              : "rgba(255, 255, 255, 0.56)",
            backdropFilter: "blur(28px) saturate(180%)",
          }}
        >
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 flex-1 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2.5">
                <h1
                  className="text-[22px] font-bold leading-[1.2] tracking-[-0.02em]"
                  style={{ color: "var(--macos-label)" }}
                >
                  Ubac macOS Experience
                </h1>
                <span
                  className="inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold"
                  style={{
                    backgroundColor: suiteApplied
                      ? resolvedDark
                        ? "rgba(48, 209, 88, 0.18)"
                        : "rgba(36, 138, 61, 0.14)"
                      : resolvedDark
                        ? "rgba(255, 255, 255, 0.12)"
                        : "rgba(0, 0, 0, 0.07)",
                    color: suiteApplied
                      ? resolvedDark
                        ? "#52E577"
                        : "#145E27"
                      : "var(--macos-secondary-label)",
                  }}
                >
                  {suiteApplied ? "Applied" : "Ready"}
                </span>
              </div>
              <p className="max-w-[520px] text-[13px]" style={{ color: "var(--macos-secondary-label)" }}>
                Keep your theme, icons, dock, desktop features, and wallpapers working together smoothly.
              </p>
            </div>

            {/* Expandable glass corner trigger */}
            <button
              type="button"
              aria-expanded={heroExpanded}
              onClick={() => setHeroExpanded((prev) => !prev)}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12.5px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2"
              style={{
                backgroundColor: resolvedDark
                  ? "rgba(255, 255, 255, 0.10)"
                  : "rgba(255, 255, 255, 0.72)",
                border: "1px solid var(--macos-separator)",
                color: "var(--macos-label)",
                boxShadow: "0 2px 8px rgba(0,0,0,0.06)",
              }}
            >
              <span>Actions</span>
              <motion.span
                animate={{ rotate: heroExpanded ? 180 : 0 }}
                transition={reducedMotion ? { duration: 0.05 } : { duration: 0.2, ease: MACOS_EASE }}
                className="flex items-center"
              >
                <ChevronDown size={14} strokeWidth={1.9} />
              </motion.span>
            </button>
          </div>

          {/* Checklist */}
          <div className="mt-5 flex flex-wrap gap-x-6 gap-y-2">
            {checklist.map((item) => (
              <BlueTickItem key={item.key} checked={item.applied} label={item.label} />
            ))}
          </div>

          {/* Expandable action tray */}
          <AnimatePresence initial={false}>
            {heroExpanded && (
              <motion.div
                key="hero-actions"
                initial={reducedMotion ? false : { opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={reducedMotion ? { opacity: 0 } : { opacity: 0, height: 0 }}
                transition={reducedMotion ? { duration: 0.06 } : MACOS_SPRING_SNAPPY}
                className="overflow-hidden"
              >
                <div
                  className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t pt-4"
                  style={{ borderColor: "var(--macos-separator)" }}
                >
                  <MacButton
                    variant="primary"
                    size="md"
                    disabled={applyingSuite}
                    onClick={() => void handleApplySuite()}
                    className="gap-2"
                  >
                    {applyingSuite ? (
                      <Loader2 size={14} className="animate-spin" />
                    ) : (
                      <Sparkles size={14} strokeWidth={1.85} />
                    )}
                    <span>{suiteApplied ? "Reapply" : "Apply"}</span>
                  </MacButton>

                  <MacButton
                    variant="destructive"
                    size="md"
                    onClick={() => {
                      setUninstallPackage(false);
                      setResetOpen(true);
                    }}
                    className="gap-1.5"
                  >
                    <RotateCcw size={14} strokeWidth={1.85} />
                    <span>Restore Ubuntu Defaults…</span>
                  </MacButton>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </section>

      {/* Look & Color */}
      <section className="flex flex-col gap-2.5">
        <div className="px-1">
          <h2 className="text-[15px] font-semibold" style={{ color: "var(--macos-label)" }}>
            Look & Color
          </h2>
        </div>

        <GroupedList>
          <div className="p-4">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-[13.5px] font-medium" style={{ color: "var(--macos-label)" }}>
                  Appearance
                </p>
                <p className="mt-0.5 text-[12px]" style={{ color: "var(--macos-secondary-label)" }}>
                  Choose Light, Dark, or follow the system schedule.
                </p>
              </div>
              {updatingScheme && (
                <Loader2
                  size={15}
                  className="mt-1 shrink-0 animate-spin"
                  style={{ color: "var(--macos-secondary-label)" }}
                />
              )}
            </div>

            <div
              role="radiogroup"
              aria-label="Appearance mode"
              className="mt-4 grid max-w-[460px] grid-cols-3 gap-4"
            >
              {SCHEME_CARDS.map((card) => (
                <DesktopPreviewCard
                  key={card.mode}
                  mode={card.mode}
                  label={card.label}
                  selected={colorScheme === card.mode}
                  accentHex={heroGradient.accentHex}
                  disabled={updatingScheme}
                  onSelect={(m) => void handleSelectScheme(m)}
                />
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 px-4 py-3.5">
            <div>
              <p className="text-[13.5px] font-medium" style={{ color: "var(--macos-label)" }}>
                Accent Color
              </p>
              <p className="mt-0.5 text-[12px]" style={{ color: "var(--macos-secondary-label)" }}>
                Highlights buttons, selection rings, and active controls.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5" role="radiogroup" aria-label="Accent color">
              {palette.map((swatch) => {
                const selected = swatch.slug === accentSlug;
                const busy = updatingAccent === swatch.slug;
                return (
                  <button
                    key={swatch.slug}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    aria-label={swatch.name}
                    title={swatch.name}
                    disabled={updatingAccent !== null}
                    onClick={() => void handleSelectAccent(swatch.slug)}
                    className="relative flex h-[24px] w-[24px] items-center justify-center rounded-full transition-transform hover:scale-105 focus-visible:outline-none focus-visible:ring-2"
                    style={{
                      backgroundColor: swatch.hex,
                      boxShadow: selected
                        ? `0 0 0 2px var(--macos-card-bg), 0 0 0 4px ${swatch.hex}`
                        : "inset 0 0 0 1px rgba(0, 0, 0, 0.14)",
                    }}
                  >
                    {busy ? (
                      <Loader2 size={11} className="animate-spin text-white" />
                    ) : selected ? (
                      <Check size={12.5} strokeWidth={2.7} className="text-white" />
                    ) : null}
                  </button>
                );
              })}
            </div>
          </div>
        </GroupedList>
      </section>

      {/* Icon Style */}
      <section className="flex flex-col gap-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2 px-1">
          <h2 className="text-[15px] font-semibold" style={{ color: "var(--macos-label)" }}>
            Icon Style
          </h2>
          {previousIconRestore && (
            <MacButton
              variant="secondary"
              size="sm"
              disabled={undoingIcons}
              onClick={() => void handleUndoIcons()}
              className="gap-1.5"
            >
              {undoingIcons ? (
                <Loader2 size={13} className="animate-spin" />
              ) : (
                <Undo2 size={13} strokeWidth={1.85} />
              )}
              <span>Undo Previous Icons</span>
            </MacButton>
          )}
        </div>

        {iconPacks.length === 0 ? (
          <GroupedList>
            <SettingsRow
              title="No icon packs detected"
              description="Apply the Ubac suite above to install Dark and Light icon packs."
              icon={<Layers size={15} strokeWidth={1.7} />}
            />
          </GroupedList>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {iconPacks.map((pack) => {
              const isBusy = applyingIconPack === pack.internalName;
              const isDarkPack = pack.internalName.toLowerCase().includes("dark");
              return (
                <div
                  key={pack.internalName}
                  className="flex flex-col justify-between gap-4 rounded-[12px] p-4 transition-all"
                  style={{
                    backgroundColor: "var(--macos-card-bg)",
                    border: pack.active
                      ? "1.5px solid var(--macos-accent)"
                      : "1px solid var(--macos-separator)",
                    boxShadow: pack.active
                      ? "0 8px 22px rgba(0, 0, 0, 0.10)"
                      : "0 4px 12px rgba(0, 0, 0, 0.04)",
                  }}
                >
                  {/* Real streamed SVG preview icons */}
                  <div
                    className="grid grid-cols-4 gap-2 rounded-[9px] px-3 py-3.5"
                    style={{
                      backgroundColor: isDarkPack
                        ? "rgba(22, 24, 30, 0.88)"
                        : "rgba(242, 244, 248, 0.96)",
                      border: "1px solid var(--macos-separator)",
                    }}
                  >
                    {PREVIEW_ICON_ORDER.map((icon) => {
                      const url = pack.previewUrls?.[icon.key];
                      return (
                        <div key={icon.key} className="flex flex-col items-center gap-1.5">
                          <div className="flex h-10 w-10 items-center justify-center">
                            {url ? (
                              <img
                                src={url}
                                alt={icon.label}
                                className="h-9 w-9 object-contain"
                                loading="lazy"
                              />
                            ) : (
                              <Layers
                                size={22}
                                strokeWidth={1.6}
                                style={{
                                  color: isDarkPack
                                    ? "rgba(255,255,255,0.45)"
                                    : "rgba(29,29,31,0.38)",
                                }}
                              />
                            )}
                          </div>
                          <span
                            className="truncate text-[10.5px]"
                            style={{
                              color: isDarkPack
                                ? "rgba(255,255,255,0.68)"
                                : "rgba(29,29,31,0.62)",
                            }}
                          >
                            {icon.label}
                          </span>
                        </div>
                      );
                    })}
                  </div>

                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-[13.5px] font-semibold" style={{ color: "var(--macos-label)" }}>
                        {pack.label}
                      </p>
                      <p className="text-[11.5px]" style={{ color: "var(--macos-secondary-label)" }}>
                        {pack.active ? "Currently active" : "Ready to apply"}
                      </p>
                    </div>

                    {pack.active ? (
                      <span
                        className="inline-flex h-[26px] shrink-0 items-center gap-1.5 rounded-[6px] border px-2.5 text-[12px] font-medium"
                        style={{
                          backgroundColor: "var(--macos-inset-bg)",
                          borderColor: "var(--macos-separator-strong)",
                          color: "var(--macos-label)",
                        }}
                      >
                        <Check
                          size={13}
                          strokeWidth={2.5}
                          style={{ color: resolvedDark ? "#52E577" : "#145E27" }}
                        />
                        <span>Active</span>
                      </span>
                    ) : (
                      <MacButton
                        variant="primary"
                        size="sm"
                        disabled={isBusy}
                        onClick={() => void handleApplyIconPack(pack.internalName, pack.label)}
                        className="shrink-0 gap-1.5"
                      >
                        {isBusy && <Loader2 size={13} className="animate-spin" />}
                        <span>Use These Icons</span>
                      </MacButton>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Wallpapers Summary */}
      <section className="flex flex-col gap-2.5">
        <div className="px-1">
          <h2 className="text-[15px] font-semibold" style={{ color: "var(--macos-label)" }}>
            Wallpapers
          </h2>
        </div>

        <GroupedList>
          <div className="flex flex-wrap items-center justify-between gap-4 p-4">
            <div className="flex min-w-0 items-center gap-3.5">
              <div
                className="relative h-[60px] w-[104px] shrink-0 overflow-hidden rounded-[8px]"
                style={{
                  backgroundColor: "var(--macos-control-bg)",
                  border: "1px solid var(--macos-separator)",
                }}
              >
                {wallpaperSummary?.activeThumbUrl ? (
                  <img
                    src={wallpaperSummary.activeThumbUrl}
                    alt={wallpaperSummary.activeTitle}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <div className="flex h-full w-full items-center justify-center">
                    <ImageIcon size={20} strokeWidth={1.6} style={{ color: "var(--macos-tertiary-label)" }} />
                  </div>
                )}
              </div>

              <div className="min-w-0">
                <p className="truncate text-[13.5px] font-semibold" style={{ color: "var(--macos-label)" }}>
                  {wallpaperSummary?.activeTitle || "Default Wallpaper"}
                </p>
                <p className="mt-0.5 text-[12px]" style={{ color: "var(--macos-secondary-label)" }}>
                  {wallpaperSummary?.activeSlideshowFolder
                    ? `Rotating through ${wallpaperSummary.activeSlideshowFolder}`
                    : "Choose a single picture or play a folder slideshow."}
                </p>
              </div>
            </div>

            <MacButton
              variant="primary"
              size="sm"
              onClick={() => setGalleryOpen(true)}
              className="shrink-0 gap-1.5"
            >
              <ImageIcon size={14} strokeWidth={1.8} />
              <span>Open Gallery</span>
            </MacButton>
          </div>

          <SettingsRow
            title="Background Fit"
            description="Controls how your wallpaper fills the display."
            control={
              <select
                aria-label="Wallpaper background fit"
                disabled={updatingFit}
                value={wallpaperSummary?.pictureOptions ?? "zoom"}
                onChange={(ev) => void handleChangeFit(ev.target.value)}
                className="h-[30px] rounded-[7px] px-2.5 text-[12.5px] outline-none focus-visible:ring-2"
                style={{
                  backgroundColor: "var(--macos-control-bg)",
                  border: "1px solid var(--macos-separator)",
                  color: "var(--macos-label)",
                }}
              >
                {availableOptions.map((opt) => (
                  <option key={opt} value={opt}>
                    {formatPictureOption(opt)}
                  </option>
                ))}
              </select>
            }
          />
        </GroupedList>
      </section>

      {/* Two-level Wallpaper Gallery Sheet */}
      <WallpaperGallerySheet
        open={galleryOpen}
        onOpenChange={setGalleryOpen}
        onAppearanceUpdated={setAppearance}
      />

      {/* Restore Ubuntu Defaults Confirmation Sheet */}
      <MacSheet
        open={resetOpen}
        onOpenChange={setResetOpen}
        title="Restore Ubuntu Defaults?"
        description="This will undo the Ubac desktop look and sign you out to apply the change."
      >
        <div className="flex max-w-[440px] flex-col gap-4">
          <ul
            className="space-y-1.5 rounded-[9px] px-3.5 py-3 text-[12.5px] leading-[1.45]"
            style={{
              backgroundColor: "var(--macos-control-bg)",
              border: "1px solid var(--macos-separator)",
              color: "var(--macos-secondary-label)",
            }}
          >
            <li>Resets your theme, icons, fonts, and wallpaper back to Ubuntu defaults.</li>
            <li>Turns off Ubac desktop extensions and dock styling.</li>
            <li>Logs out of your session right after resetting.</li>
          </ul>

          <label className="flex cursor-pointer items-center gap-2.5 text-[12.5px]">
            <input
              type="checkbox"
              checked={uninstallPackage}
              onChange={(ev) => setUninstallPackage(ev.target.checked)}
              className="h-4 w-4 rounded accent-[#FF3B30]"
            />
            <span style={{ color: "var(--macos-label)" }}>
              Also remove the Ubac package from this computer
            </span>
          </label>

          <div className="flex items-center justify-end gap-2.5 pt-1">
            <MacButton
              variant="secondary"
              size="sm"
              disabled={resetting}
              onClick={() => setResetOpen(false)}
            >
              Cancel
            </MacButton>
            <MacButton
              variant="destructive"
              size="sm"
              disabled={resetting}
              onClick={() => void handleConfirmReset()}
              className="gap-1.5"
            >
              {resetting && <Loader2 size={13} className="animate-spin" />}
              <span>Restore Defaults</span>
            </MacButton>
          </div>
        </div>
      </MacSheet>
    </div>
  );
}
