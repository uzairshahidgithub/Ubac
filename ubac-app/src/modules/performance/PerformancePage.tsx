import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  AlertCircle,
  Check,
  Feather,
  Gauge,
  History,
  Loader2,
  RotateCcw,
  Zap,
} from "lucide-react";
import {
  ubacCall,
  type IPerformanceProfileDef,
  type IPerformanceState,
} from "@/shared/api-client";
import {
  GroupedList,
  MacButton,
  MacSwitch,
  SettingsRow,
} from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_SPRING_SNAPPY } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";

function getProfileMeta(slug: string, fallbackTitle: string, fallbackSubtitle: string) {
  switch (slug) {
    case "balanced":
      return {
        label: "Balanced",
        badge: "Default",
        description:
          fallbackSubtitle ||
          "Full macOS glass, smooth spring motion, and responsive everyday performance.",
        Icon: Gauge,
      };
    case "max_speed":
    case "performance":
    case "fast":
      return {
        label: "Maximum Speed",
        badge: null,
        description:
          "Turns off animations and heavy blur effects for smoother frame rates on integrated graphics.",
        Icon: Zap,
      };
    case "minimal":
      return {
        label: "Minimal",
        badge: null,
        description:
          fallbackSubtitle ||
          "Calm, distraction-free desktop with heavy visual effects and animations paused.",
        Icon: Feather,
      };
    default:
      return {
        label: fallbackTitle,
        badge: null,
        description: fallbackSubtitle,
        Icon: Gauge,
      };
  }
}

function formatJournalTime(iso: string): string {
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

function formatValueSummary(val: unknown): string {
  if (typeof val === "boolean") return val ? "On" : "Off";
  if (val === null || val === undefined || val === "") return "None";
  return String(val);
}

export function PerformancePage() {
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const reducedMotion = useAppStore((s) => s.reducedMotion);
  const setReducedMotion = useAppStore((s) => s.setReducedMotion);
  const pushToast = useAppStore((s) => s.pushToast);

  const [state, setState] = useState<IPerformanceState | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [applyingSlug, setApplyingSlug] = useState<string | null>(null);
  const [togglingAnim, setTogglingAnim] = useState(false);
  const [undoingId, setUndoingId] = useState<string | null>(null);

  const loadState = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await ubacCall<IPerformanceState>("performance.getState");
      setState(res);
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Could not load speed settings.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadState();
  }, [loadState]);

  const handleApplyProfile = useCallback(
    async (profile: IPerformanceProfileDef) => {
      setApplyingSlug(profile.slug);
      try {
        const res = await ubacCall<{
          warnings: string[];
          actionsApplied: string[];
          performance: IPerformanceState;
        }>("performance.applyProfile", { profile: profile.slug });
        setState(res.performance);
        setReducedMotion(!res.performance.animationsEnabled);
        pushToast(`Switched to ${profile.title}`, "success");
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : "Could not switch performance profile.",
          "error",
        );
      } finally {
        setApplyingSlug(null);
      }
    },
    [pushToast, setReducedMotion],
  );

  const handleToggleAnimations = useCallback(
    async (enabled: boolean) => {
      setTogglingAnim(true);
      try {
        const res = await ubacCall<{ performance: IPerformanceState }>(
          "performance.setAnimations",
          { enabled },
        );
        setState(res.performance);
        setReducedMotion(!enabled);
        pushToast(
          enabled ? "Smooth desktop animations enabled" : "Desktop animations paused",
          "info",
        );
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : "Could not update animation preference.",
          "error",
        );
      } finally {
        setTogglingAnim(false);
      }
    },
    [pushToast, setReducedMotion],
  );

  const handleUndoEntry = useCallback(
    async (entryId: string) => {
      setUndoingId(entryId);
      try {
        const res = await ubacCall<{
          ok: boolean;
          performance: IPerformanceState;
        }>("performance.undoEntry", { entryId });
        setState(res.performance);
        setReducedMotion(!res.performance.animationsEnabled);
        pushToast(
          res.ok ? "Reverted change cleanly" : "Change could not be reverted automatically",
          res.ok ? "success" : "warning",
        );
      } catch (err) {
        pushToast(
          err instanceof Error ? err.message : "Failed to undo change.",
          "error",
        );
      } finally {
        setUndoingId(null);
      }
    },
    [pushToast, setReducedMotion],
  );

  const primaryText = resolvedDark ? "text-white/[0.92]" : "text-[#1D1D1F]";
  const mutedText = resolvedDark ? "text-[#EBEBF5]/64" : "text-[#1D1D1F]/64";

  if (loading) {
    return (
      <div className="py-20 flex flex-col items-center justify-center gap-3">
        <Loader2 className={cn("w-5 h-5 animate-spin", mutedText)} strokeWidth={2} />
        <p className={cn("text-[13px]", mutedText)}>Loading speed and smoothness…</p>
      </div>
    );
  }

  if (loadError || !state) {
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
          <span>Unable to load Speed &amp; Smoothness</span>
        </div>
        <p className="text-[12px]">{loadError}</p>
        <MacButton size="sm" variant="secondary" onClick={() => void loadState()}>
          Try Again
        </MacButton>
      </div>
    );
  }

  const displayedProfiles = state.profiles.slice(0, 3);

  return (
    <div className="space-y-6 pb-10">
      <header className="space-y-1">
        <h1 className={cn("text-[22px] font-bold tracking-[-0.02em] leading-tight", primaryText)}>
          Speed &amp; Smoothness
        </h1>
        <p className={cn("text-[13px] max-w-[62ch]", mutedText)}>
          Balance visual polish with battery life and responsiveness. Every switch is recorded below so you can undo in one click.
        </p>
      </header>

      {/* 3 Visual Profile Cards */}
      <section aria-label="Performance Profiles" className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
        {displayedProfiles.map((prof) => {
          const isActive = state.activeProfile === prof.slug;
          const isApplying = applyingSlug === prof.slug;
          const meta = getProfileMeta(prof.slug, prof.title, prof.subtitle);
          const Icon = meta.Icon;

          return (
            <motion.button
              key={prof.slug}
              type="button"
              disabled={isApplying || Boolean(applyingSlug)}
              onClick={() => void handleApplyProfile(prof)}
              whileTap={reducedMotion ? undefined : { scale: 0.985 }}
              transition={MACOS_SPRING_SNAPPY}
              aria-pressed={isActive}
              className={cn(
                "text-left rounded-[12px] border p-4 flex flex-col justify-between gap-4 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ubac-accent,#007AFF)]",
                isActive
                  ? resolvedDark
                    ? "bg-macos-accent-soft border-macos-accent shadow-macos-control"
                    : "bg-macos-accent-soft border-macos-accent shadow-macos-control"
                  : resolvedDark
                    ? "bg-white/[0.05] border-white/10 hover:bg-white/[0.075]"
                    : "bg-white border-black/[0.08] shadow-[0_1px_4px_rgba(0,0,0,0.04)] hover:bg-[#FAFAFC]",
              )}
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div
                    className={cn(
                      "w-9 h-9 rounded-[9px] flex items-center justify-center border",
                      isActive
                        ? "bg-[var(--ubac-accent,#007AFF)] text-white border-transparent"
                        : resolvedDark
                          ? "bg-white/[0.08] border-white/[0.12] text-white/85"
                          : "bg-[#F5F5F7] border-black/[0.08] text-[#1D1D1F]",
                    )}
                  >
                    <Icon className="w-4 h-4" strokeWidth={1.75} />
                  </div>

                  {isApplying ? (
                    <Loader2 className={cn("w-4 h-4 animate-spin", mutedText)} strokeWidth={2} />
                  ) : isActive ? (
                    <span
                      className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium bg-macos-accent text-macos-accent-fg"
                    >
                      <Check className="w-3 h-3" strokeWidth={2.5} />
                      Active
                    </span>
                  ) : meta.badge ? (
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[10px] font-medium border",
                        resolvedDark
                          ? "bg-white/[0.05] border-white/10 text-[#EBEBF5]/68"
                          : "bg-black/[0.04] border-black/[0.08] text-[#1D1D1F]/64",
                      )}
                    >
                      {meta.badge}
                    </span>
                  ) : null}
                </div>

                <div className="space-y-1">
                  <h2 className={cn("text-[15px] font-semibold tracking-[-0.012em]", primaryText)}>
                    {meta.label}
                  </h2>
                  <p className={cn("text-[12px] leading-[1.45]", mutedText)}>
                    {meta.description}
                  </p>
                </div>
              </div>

              <div className={cn("text-[11px] flex items-center gap-2 pt-1 border-t", resolvedDark ? "border-white/[0.08]" : "border-black/[0.06]", mutedText)}>
                {prof.slug === "minimal" ? (
                  <>
                    <span>Animations unchanged</span>
                    <span aria-hidden="true">·</span>
                    <span>No extra extensions</span>
                  </>
                ) : (
                  <>
                    <span>
                      {prof.enableAnimations === false
                        ? "Animations paused"
                        : "Smooth animations"}
                    </span>
                    <span aria-hidden="true">·</span>
                    <span>
                      {prof.disableHeavyExtensions
                        ? "Lighter effects"
                        : "Full visual effects"}
                    </span>
                  </>
                )}
              </div>
            </motion.button>
          );
        })}
      </section>

      {/* Motion Group */}
      <GroupedList title="Motion">
        <SettingsRow
          title="Smooth Desktop Animations"
          description="Turns GNOME window, workspace, and dialog transitions on or off instantly."
          control={
            <MacSwitch
              checked={state.animationsEnabled}
              disabled={togglingAnim}
              onCheckedChange={(checked) => void handleToggleAnimations(checked)}
              ariaLabel="Smooth Desktop Animations"
            />
          }
        />
      </GroupedList>

      {/* Recent Changes */}
      <section className="space-y-2.5">
        <div className="flex items-center gap-2 px-1">
          <History className={cn("w-4 h-4", mutedText)} strokeWidth={1.75} />
          <h3 className={cn("text-[14px] font-semibold", primaryText)}>
            Recent Changes
          </h3>
        </div>

        <GroupedList>
          {state.journal.length === 0 ? (
            <div className="px-4 py-8 text-center space-y-1">
              <p className={cn("text-[13px] font-medium", primaryText)}>
                No recent speed changes yet
              </p>
              <p className={cn("text-[12px]", mutedText)}>
                Whenever you switch profiles or toggle motion, an undoable entry will appear here.
              </p>
            </div>
          ) : (
            state.journal.map((entry) => (
              <SettingsRow
                key={entry.entry_id}
                title={entry.label}
                description={`${formatJournalTime(entry.timestamp)} · ${formatValueSummary(entry.previous_value)} → ${formatValueSummary(entry.new_value)}`}
                control={
                  entry.reverted ? (
                    <span
                      className={cn(
                        "text-[11px] font-medium px-2.5 py-1 rounded-full border",
                        resolvedDark
                          ? "bg-white/[0.05] border-white/10 text-[#EBEBF5]/55"
                          : "bg-black/[0.04] border-black/[0.08] text-[#1D1D1F]/55",
                      )}
                    >
                      Undone
                    </span>
                  ) : (
                    <MacButton
                      size="sm"
                      variant="secondary"
                      disabled={undoingId === entry.entry_id}
                      onClick={() => void handleUndoEntry(entry.entry_id)}
                    >
                      <span className="inline-flex items-center gap-1.5">
                        {undoingId === entry.entry_id ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" strokeWidth={2} />
                        ) : (
                          <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.75} />
                        )}
                        Undo
                      </span>
                    </MacButton>
                  )
                }
              />
            ))
          )}
        </GroupedList>
      </section>
    </div>
  );
}
