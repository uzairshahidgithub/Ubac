import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion, useMotionValue, useSpring, useTransform } from "framer-motion";
import { AlertCircle, ArrowRight, Check, LogOut, RotateCcw, Sparkles } from "lucide-react";
import type { ColorSchemeMode, IProgressEvent } from "@/shared/api-client";
import {
  UbacRpcError,
  requestAppLogout,
  startWindowDrag,
  ubacCall,
  windowAction,
} from "@/shared/api-client";
import {
  BlueTickItem,
  DisclosureGroup,
  FluidSparkBar,
  MacButton,
  SegmentedControl,
  TrafficLights,
} from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE, MACOS_SPRING_GENTLE, MACOS_SPRING_SNAPPY } from "@/shared/tokens";
import { buildAccentAurora, FALLBACK_ACCENT_PALETTE } from "./accentAurora";

export interface SetupAssistantScreenProps {
  onCompleteFallback?: () => void;
}

type SpeedPreset = "balanced" | "fastest" | "minimal";
type WizardPhase = "ready" | "installing" | "logging_out" | "logout_blocked" | "error";

interface SetupStepDef {
  id: string;
  label: string;
  detail: string;
  threshold: number;
}

const SETUP_STEPS: SetupStepDef[] = [
  { id: "backup", label: "Saving a backup", detail: "Keeps your current Ubuntu look safe to undo anytime", threshold: 0.14 },
  { id: "theme", label: "Installing macOS look", detail: "Applies clean windows, spacing, and frosted panels", threshold: 0.34 },
  { id: "icons", label: "Setting up icons", detail: "Switches folders and apps to matching Ubac icons", threshold: 0.52 },
  { id: "features", label: "Turning on smooth features", detail: "Sets up the dock, blur, and rounded corners", threshold: 0.72 },
  { id: "wallpaper", label: "Choosing wallpaper & fonts", detail: "Pairs a crisp wallpaper and comfortable text scale", threshold: 0.88 },
  { id: "finish", label: "Finishing up", detail: "Checks everything is synced and ready for login", threshold: 0.99 },
];

const MODE_OPTIONS: Array<{ value: ColorSchemeMode; label: string }> = [
  { value: "prefer-light", label: "Light" },
  { value: "prefer-dark", label: "Dark" },
  { value: "default", label: "Auto" },
];

const SPEED_OPTIONS: Array<{ value: SpeedPreset; label: string }> = [
  { value: "balanced", label: "Balanced" },
  { value: "fastest", label: "Fastest" },
  { value: "minimal", label: "Minimal" },
];

function useSystemReducedMotion(): boolean {
  const storeReduced = useAppStore((s) => s.reducedMotion);
  const [mediaReduced, setMediaReduced] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setMediaReduced(mq.matches);
    const onChange = (ev: MediaQueryListEvent) => setMediaReduced(ev.matches);
    mq.addEventListener?.("change", onChange);
    return () => mq.removeEventListener?.("change", onChange);
  }, []);

  return storeReduced || mediaReduced;
}

export function SetupAssistantScreen({ onCompleteFallback }: SetupAssistantScreenProps) {
  const colorScheme = useAppStore((s) => s.colorScheme);
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const accentSlug = useAppStore((s) => s.accentSlug);
  const ubacIconUrl = useAppStore((s) => s.ubacIconUrl);
  const appearance = useAppStore((s) => s.appearance);
  const windowFocused = useAppStore((s) => s.windowFocused);
  const setThemePreview = useAppStore((s) => s.setThemePreview);
  const setStage = useAppStore((s) => s.setStage);
  const setActiveView = useAppStore((s) => s.setActiveView);
  const reducedMotion = useSystemReducedMotion();

  const [speedPreset, setSpeedPreset] = useState<SpeedPreset>("balanced");
  const [phase, setPhase] = useState<WizardPhase>("ready");
  const [progress, setProgress] = useState(0);
  const [statusMessage, setStatusMessage] = useState("Getting ready...");
  const [errorText, setErrorText] = useState<string | null>(null);
  const [logoutMessage, setLogoutMessage] = useState<string>("");

  const containerRef = useRef<HTMLDivElement | null>(null);
  const pauseTimerRef = useRef<number | null>(null);

  const palette = useMemo(() => {
    const src = appearance?.accentPalette;
    return src && src.length > 0 ? src : FALLBACK_ACCENT_PALETTE.slice(0, 7);
  }, [appearance?.accentPalette]);

  const aurora = useMemo(
    () => buildAccentAurora(accentSlug, resolvedDark, palette),
    [accentSlug, resolvedDark, palette],
  );

  // Subtle cursor-reactive emblem tilt and ambient glow.
  const pointerX = useMotionValue(0);
  const pointerY = useMotionValue(0);
  const smoothX = useSpring(pointerX, { stiffness: 180, damping: 24 });
  const smoothY = useSpring(pointerY, { stiffness: 180, damping: 24 });
  const tiltY = useTransform(smoothX, [-0.5, 0.5], [-8, 8]);
  const tiltX = useTransform(smoothY, [-0.5, 0.5], [7, -7]);
  const glowShiftX = useTransform(smoothX, [-0.5, 0.5], [-16, 16]);
  const glowShiftY = useTransform(smoothY, [-0.5, 0.5], [-12, 12]);

  useEffect(() => {
    return () => {
      if (pauseTimerRef.current !== null) {
        window.clearTimeout(pauseTimerRef.current);
      }
    };
  }, []);

  const handlePointerMove = useCallback(
    (ev: React.PointerEvent<HTMLDivElement>) => {
      if (reducedMotion || !containerRef.current) return;
      const rect = containerRef.current.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      pointerX.set((ev.clientX - rect.left) / rect.width - 0.5);
      pointerY.set((ev.clientY - rect.top) / rect.height - 0.5);
    },
    [pointerX, pointerY, reducedMotion],
  );

  const handlePointerLeave = useCallback(() => {
    pointerX.set(0);
    pointerY.set(0);
  }, [pointerX, pointerY]);

  const handleDragBarMouseDown = useCallback((ev: React.MouseEvent<HTMLDivElement>) => {
    if (ev.button !== 0) return;
    if ((ev.target as HTMLElement).closest("button, a, input, select, [role='button']")) return;
    void startWindowDrag();
  }, []);

  const handleSchemeChange = useCallback(
    (next: string) => {
      setThemePreview(next as ColorSchemeMode, accentSlug);
    },
    [accentSlug, setThemePreview],
  );

  const handleAccentSelect = useCallback(
    (slug: string) => {
      setThemePreview(colorScheme, slug);
    },
    [colorScheme, setThemePreview],
  );

  const handleFallbackPreview = useCallback(() => {
    if (onCompleteFallback) {
      onCompleteFallback();
    } else {
      setActiveView("get_started");
    }
  }, [onCompleteFallback, setActiveView]);

  const handleStartSetup = useCallback(async () => {
    setErrorText(null);
    setProgress(0.06);
    setStatusMessage("Saving a backup of your current desktop...");
    setPhase("installing");

    const preferredIconTheme =
      colorScheme === "prefer-light" ? "Ubac-Icons-Light" : "Ubac-Icons-Dark";

    try {
      const result = await ubacCall<{
        restorePointId: string;
        appliedSteps: string[];
        warnings: string[];
        stage: "wizard" | "get_started" | "dashboard";
        shouldLogout: boolean;
      }>(
        "onboarding.executeWizard",
        {
          profile: speedPreset,
          colorScheme,
          accentColor: accentSlug,
          iconTheme: preferredIconTheme,
          createRestoreNextTime: true,
        },
        (ev: IProgressEvent) => {
          const clamped = Math.max(0.04, Math.min(0.98, ev.fraction));
          setProgress((prev) => Math.max(prev, clamped));
          if (ev.message?.trim()) {
            setStatusMessage(ev.message.trim());
          }
        },
      );

      setProgress(1);
      setStage(result.stage || "get_started");
      setPhase("logging_out");
      setStatusMessage("Setup complete. Logging out to activate your Mac desktop...");

      const pauseMs = reducedMotion ? 80 : 500;
      await new Promise<void>((resolve) => {
        pauseTimerRef.current = window.setTimeout(resolve, pauseMs);
      });

      try {
        const logoutRes = await requestAppLogout(0);
        if (!logoutRes.triggered) {
          setLogoutMessage(
            "Sign out and sign back in to activate your updated desktop. You can also preview Ubac 1.0 right now.",
          );
          setPhase("logout_blocked");
        }
      } catch {
        setLogoutMessage(
          "Sign out and sign back in to activate your updated desktop. You can also preview Ubac 1.0 right now.",
        );
        setPhase("logout_blocked");
      }
    } catch (err: unknown) {
      const msg =
        err instanceof UbacRpcError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Something went wrong while applying your setup.";
      setErrorText(msg);
      setPhase("error");
    }
  }, [accentSlug, colorScheme, reducedMotion, setStage, speedPreset]);

  const percent = Math.round(progress * 100);
  const currentStepIndex = useMemo(() => {
    if (progress >= 1 || phase === "logging_out" || phase === "logout_blocked") {
      return SETUP_STEPS.length;
    }
    const idx = SETUP_STEPS.findIndex((s) => progress < s.threshold);
    return idx === -1 ? SETUP_STEPS.length - 1 : idx;
  }, [phase, progress]);

  const textPrimary = resolvedDark ? "rgba(255, 255, 255, 0.94)" : "#1D1D1F";
  const textSecondary = resolvedDark ? "rgba(235, 235, 245, 0.68)" : "rgba(29, 29, 31, 0.66)";
  const glassSurface = resolvedDark ? "rgba(28, 30, 38, 0.58)" : "rgba(255, 255, 255, 0.72)";
  const glassBorder = resolvedDark ? "rgba(255, 255, 255, 0.12)" : "rgba(0, 0, 0, 0.08)";

  return (
    <div
      ref={containerRef}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      className="relative flex h-[540px] w-[680px] max-w-full flex-col overflow-hidden rounded-[12px] select-none"
      style={{
        backgroundColor: aurora.baseBg,
        color: textPrimary,
        boxShadow: resolvedDark
          ? "0 24px 64px rgba(0, 0, 0, 0.52), 0 0 0 1px rgba(255, 255, 255, 0.12)"
          : "0 20px 52px rgba(15, 23, 42, 0.18), 0 0 0 1px rgba(0, 0, 0, 0.09)",
      }}
    >
      {/* Full-bleed two-color soft aurora background */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
        <div
          className="absolute -left-24 -top-24 h-[420px] w-[440px] rounded-full transition-colors duration-700"
          style={{
            background: `radial-gradient(circle, ${aurora.primaryRgba} 0%, transparent 68%)`,
            filter: "blur(34px)",
          }}
        />
        <div
          className="absolute -bottom-28 -right-20 h-[430px] w-[460px] rounded-full transition-colors duration-700"
          style={{
            background: `radial-gradient(circle, ${aurora.secondaryRgba} 0%, transparent 70%)`,
            filter: "blur(42px)",
          }}
        />
      </div>

      {/* Draggable compact window top bar */}
      <div
        onMouseDown={handleDragBarMouseDown}
        className="relative z-20 flex h-[38px] shrink-0 items-center px-3.5"
      >
        <TrafficLights
          focused={windowFocused}
          allowMaximize={false}
          onClose={() => void windowAction("close")}
          onMinimize={() => void windowAction("minimize")}
        />
      </div>

      {/* Main animated stage */}
      <div className="relative z-10 flex min-h-0 flex-1 flex-col">
        <AnimatePresence mode="wait" initial={false}>
          {phase === "ready" && (
            <motion.div
              key="setup-ready"
              initial={reducedMotion ? false : { opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={reducedMotion ? { opacity: 0 } : { opacity: 0, y: -12, scale: 0.985 }}
              transition={reducedMotion ? { duration: 0.08 } : { duration: 0.28, ease: MACOS_EASE }}
              className="flex flex-1 flex-col items-center justify-between px-9 pb-7 pt-2"
            >
              {/* Emblem + Heading */}
              <div className="flex flex-col items-center text-center">
                <div className="relative mb-3.5 flex items-center justify-center" style={{ perspective: 720 }}>
                  <motion.div
                    aria-hidden="true"
                    className="pointer-events-none absolute h-[112px] w-[112px] rounded-full"
                    style={{
                      background: `radial-gradient(circle, ${aurora.glowRgba} 0%, transparent 72%)`,
                      filter: "blur(18px)",
                      x: reducedMotion ? 0 : glowShiftX,
                      y: reducedMotion ? 0 : glowShiftY,
                    }}
                  />
                  <motion.img
                    src={ubacIconUrl}
                    alt="Ubac"
                    draggable={false}
                    className="relative h-[84px] w-[84px] rounded-[20px] object-contain"
                    style={{
                      rotateX: reducedMotion ? 0 : tiltX,
                      rotateY: reducedMotion ? 0 : tiltY,
                      filter: resolvedDark
                        ? "drop-shadow(0 14px 28px rgba(0, 0, 0, 0.45))"
                        : "drop-shadow(0 12px 24px rgba(15, 23, 42, 0.16))",
                    }}
                  />
                </div>

                <h1
                  className="text-[29px] font-bold leading-[1.14] tracking-[-0.026em]"
                  style={{ color: textPrimary }}
                >
                  Welcome to Ubac
                </h1>
                <p
                  className="mt-2 max-w-[430px] text-[13.5px] leading-[1.45]"
                  style={{ color: textSecondary }}
                >
                  Transform Ubuntu into a smooth, Mac-inspired desktop in one click.
                </p>
              </div>

              {/* Compact inline personalization row */}
              <div
                className="flex w-full max-w-[592px] flex-col gap-3 rounded-[12px] px-4 py-3.5"
                style={{
                  backgroundColor: glassSurface,
                  border: `1px solid ${glassBorder}`,
                  backdropFilter: "blur(28px) saturate(180%)",
                  boxShadow: resolvedDark
                    ? "0 8px 28px rgba(0, 0, 0, 0.24)"
                    : "0 8px 24px rgba(15, 23, 42, 0.06)",
                }}
              >
                <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2.5">
                  {/* Light / Dark / Auto */}
                  <div className="flex items-center gap-2.5">
                    <span className="text-[12px] font-medium" style={{ color: textSecondary }}>
                      Look
                    </span>
                    <SegmentedControl
                      options={MODE_OPTIONS}
                      value={colorScheme}
                      onChange={handleSchemeChange}
                      size="sm"
                      ariaLabel="Desktop appearance mode"
                    />
                  </div>

                  {/* Speed preset */}
                  <div className="flex items-center gap-2.5">
                    <span className="text-[12px] font-medium" style={{ color: textSecondary }}>
                      Speed
                    </span>
                    <SegmentedControl
                      options={SPEED_OPTIONS}
                      value={speedPreset}
                      onChange={(val) => setSpeedPreset(val as SpeedPreset)}
                      size="sm"
                      ariaLabel="Desktop performance preset"
                    />
                  </div>
                </div>

                {/* Accent dots row */}
                <div
                  className="flex items-center justify-between gap-3 border-t pt-2.5"
                  style={{ borderColor: glassBorder }}
                >
                  <span className="text-[12px] font-medium" style={{ color: textSecondary }}>
                    Accent color
                  </span>
                  <div className="flex items-center gap-2" role="radiogroup" aria-label="Accent color">
                    {palette.slice(0, 8).map((swatch) => {
                      const active = swatch.slug === accentSlug;
                      return (
                        <button
                          key={swatch.slug}
                          type="button"
                          role="radio"
                          aria-checked={active}
                          aria-label={swatch.name}
                          title={swatch.name}
                          onClick={() => handleAccentSelect(swatch.slug)}
                          className="relative flex h-[22px] w-[22px] items-center justify-center rounded-full transition-transform focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-1"
                          style={{
                            backgroundColor: swatch.hex,
                            transform: active ? "scale(1.1)" : "scale(1)",
                            boxShadow: active
                              ? `0 0 0 2px ${resolvedDark ? "#1C1E26" : "#FFFFFF"}, 0 0 0 3.5px ${swatch.hex}`
                              : "inset 0 0 0 1px rgba(0, 0, 0, 0.14)",
                          }}
                        >
                          {active && <Check size={12} strokeWidth={2.6} className="text-white" />}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Optional details disclosure + Primary CTA */}
              <div className="flex w-full max-w-[592px] flex-col items-center gap-3.5">
                <DisclosureGroup
                  title="See what will be set up"
                  defaultOpen={false}
                  className="w-full"
                >
                  <ul className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-[12px]" style={{ color: textSecondary }}>
                    {SETUP_STEPS.map((step) => (
                      <li key={step.id} className="flex items-center gap-1.5">
                        <Check size={12} strokeWidth={2} style={{ color: aurora.primaryHex }} />
                        <span>{step.label}</span>
                      </li>
                    ))}
                  </ul>
                </DisclosureGroup>

                <MacButton
                  variant="primary"
                  size="lg"
                  onClick={() => void handleStartSetup()}
                  className="min-w-[248px] justify-center gap-2 rounded-full px-7 text-[14px] font-semibold"
                >
                  <Sparkles size={15} strokeWidth={1.9} />
                  <span>Set Up My Mac Experience</span>
                </MacButton>
              </div>
            </motion.div>
          )}

          {(phase === "installing" || phase === "logging_out") && (
            <motion.div
              key="setup-installing"
              initial={reducedMotion ? false : { opacity: 0, y: 12, scale: 0.985 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={reducedMotion ? { opacity: 0 } : { opacity: 0, y: -8 }}
              transition={reducedMotion ? { duration: 0.08 } : MACOS_SPRING_GENTLE}
              className="flex min-h-0 flex-1 flex-col justify-between"
            >
              <div className="flex flex-1 flex-col justify-center px-10 pb-3">
                <div className="mb-4 flex items-center gap-3.5">
                  <img
                    src={ubacIconUrl}
                    alt=""
                    aria-hidden="true"
                    className="h-11 w-11 rounded-[11px] object-contain"
                    style={{
                      filter: resolvedDark
                        ? "drop-shadow(0 8px 18px rgba(0, 0, 0, 0.35))"
                        : "drop-shadow(0 6px 14px rgba(15, 23, 42, 0.14))",
                    }}
                  />
                  <div>
                    <h1
                      className="text-[21px] font-bold leading-[1.2] tracking-[-0.02em]"
                      style={{ color: textPrimary }}
                    >
                      {phase === "logging_out"
                        ? "Ready to activate"
                        : "Setting up your Mac desktop"}
                    </h1>
                    <p className="mt-0.5 text-[12.5px]" style={{ color: textSecondary }}>
                      {phase === "logging_out"
                        ? "Everything is in place. Refreshing your session now."
                        : "This usually takes just a moment. Feel free to sit back."}
                    </p>
                  </div>
                </div>

                <div
                  className="rounded-[12px] px-5 py-4"
                  style={{
                    backgroundColor: glassSurface,
                    border: `1px solid ${glassBorder}`,
                    backdropFilter: "blur(28px) saturate(180%)",
                    boxShadow: resolvedDark
                      ? "0 12px 36px rgba(0, 0, 0, 0.28)"
                      : "0 10px 28px rgba(15, 23, 42, 0.07)",
                  }}
                >
                  <div className="flex flex-col gap-2.5">
                    {SETUP_STEPS.map((step, index) => {
                      const done = phase === "logging_out" || index < currentStepIndex;
                      const active = phase === "installing" && index === currentStepIndex;
                      return (
                        <div
                          key={step.id}
                          className="flex items-center justify-between gap-4 py-0.5 transition-opacity duration-200"
                          style={{ opacity: done || active ? 1 : 0.48 }}
                        >
                          <BlueTickItem checked={done} active={active} label={step.label} />
                          <span
                            className="hidden text-right text-[11.5px] sm:inline"
                            style={{ color: textSecondary }}
                          >
                            {done ? "Done" : active ? step.detail : ""}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Translucent progress footer */}
              <div
                className="flex shrink-0 flex-col gap-2.5 border-t px-10 pb-5 pt-3.5"
                style={{
                  backgroundColor: resolvedDark
                    ? "rgba(18, 20, 28, 0.56)"
                    : "rgba(255, 255, 255, 0.68)",
                  borderColor: glassBorder,
                  backdropFilter: "blur(22px) saturate(170%)",
                }}
              >
                <div className="flex items-baseline justify-between gap-4">
                  <span
                    className="truncate text-[12.5px] font-medium"
                    style={{ color: textPrimary }}
                  >
                    {statusMessage}
                  </span>
                  <span
                    className="shrink-0 text-[12.5px] font-semibold tabular-nums"
                    style={{ color: textSecondary }}
                  >
                    {percent}%
                  </span>
                </div>
                <FluidSparkBar fraction={progress} active={phase === "installing"} />
              </div>
            </motion.div>
          )}

          {phase === "logout_blocked" && (
            <motion.div
              key="setup-logout-blocked"
              initial={reducedMotion ? false : { opacity: 0, scale: 0.97 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={reducedMotion ? { duration: 0.08 } : MACOS_SPRING_SNAPPY}
              className="flex flex-1 flex-col items-center justify-center px-10 pb-8 text-center"
            >
              <div
                className="mb-4 flex h-14 w-14 items-center justify-center rounded-full"
                style={{
                  backgroundColor: resolvedDark
                    ? "rgba(52, 199, 89, 0.16)"
                    : "rgba(52, 199, 89, 0.14)",
                  color: resolvedDark ? "#30D158" : "#248A3D",
                }}
              >
                <LogOut size={24} strokeWidth={1.8} />
              </div>
              <h1
                className="text-[22px] font-bold tracking-[-0.02em]"
                style={{ color: textPrimary }}
              >
                Sign out & sign back in to finish
              </h1>
              <p
                className="mt-2 max-w-[420px] text-[13px] leading-[1.5]"
                style={{ color: textSecondary }}
              >
                {logoutMessage}
              </p>
              <div className="mt-6 flex items-center gap-3">
                <MacButton
                  variant="primary"
                  size="lg"
                  onClick={handleFallbackPreview}
                  className="gap-2 rounded-full px-6"
                >
                  <span>Preview Ubac 1.0</span>
                  <ArrowRight size={15} strokeWidth={1.9} />
                </MacButton>
              </div>
            </motion.div>
          )}

          {phase === "error" && (
            <motion.div
              key="setup-error"
              initial={reducedMotion ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={reducedMotion ? { duration: 0.08 } : MACOS_SPRING_SNAPPY}
              className="flex flex-1 flex-col items-center justify-center px-10 pb-8 text-center"
            >
              <div
                className="mb-4 flex h-14 w-14 items-center justify-center rounded-full"
                style={{
                  backgroundColor: resolvedDark
                    ? "rgba(255, 69, 58, 0.16)"
                    : "rgba(255, 59, 48, 0.12)",
                  color: resolvedDark ? "#FF453A" : "#FF3B30",
                }}
              >
                <AlertCircle size={25} strokeWidth={1.8} />
              </div>
              <h1
                className="text-[21px] font-bold tracking-[-0.02em]"
                style={{ color: textPrimary }}
              >
                Setup could not finish
              </h1>
              <p
                className="mt-2 max-w-[440px] text-[13px] leading-[1.5]"
                style={{ color: textSecondary }}
              >
                {errorText || "A system step did not complete. Your backup is safe, so please try again."}
              </p>
              <div className="mt-6 flex items-center gap-3">
                <MacButton
                  variant="primary"
                  size="md"
                  onClick={() => setPhase("ready")}
                  className="gap-2 rounded-full px-5"
                >
                  <RotateCcw size={14} strokeWidth={1.9} />
                  <span>Try Again</span>
                </MacButton>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
