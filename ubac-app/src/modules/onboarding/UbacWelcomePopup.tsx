import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import { startWindowDrag, ubacCall, windowAction } from "@/shared/api-client";
import { HeatwaveCanvas, StarBorderButton, TrafficLights } from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE, MACOS_SPRING_POP } from "@/shared/tokens";

export interface UbacWelcomePopupProps {
  onContinue: () => void;
}

function useWelcomeReducedMotion(): boolean {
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

export function UbacWelcomePopup({ onContinue }: UbacWelcomePopupProps) {
  const ubacIconUrl = useAppStore((s) => s.ubacIconUrl);
  const windowFocused = useAppStore((s) => s.windowFocused);
  const setStage = useAppStore((s) => s.setStage);
  const pushToast = useAppStore((s) => s.pushToast);
  const reducedMotion = useWelcomeReducedMotion();

  const [submitting, setSubmitting] = useState(false);

  const handleDragBarMouseDown = useCallback((ev: React.MouseEvent<HTMLDivElement>) => {
    if (ev.button !== 0) return;
    if ((ev.target as HTMLElement).closest("button, a, [role='button']")) return;
    void startWindowDrag();
  }, []);

  const handleContinue = useCallback(async () => {
    if (submitting) return;
    setSubmitting(true);
    try {
      await ubacCall<{ stage: "dashboard" }>("onboarding.completeWelcome");
      setStage("dashboard");
      onContinue();
    } catch {
      pushToast("Could not save welcome status. Opening Home anyway.", "warning");
      setStage("dashboard");
      onContinue();
    } finally {
      setSubmitting(false);
    }
  }, [onContinue, pushToast, setStage, submitting]);

  return (
    <div
      className="relative h-[540px] w-[680px] max-w-full overflow-hidden rounded-[12px] bg-[#070A12] select-none"
      style={{
        boxShadow:
          "0 28px 72px rgba(0, 0, 0, 0.56), 0 0 0 1px rgba(255, 255, 255, 0.14)",
      }}
    >
      {/* Full-bleed interactive Heatwave shader background */}
      <div className="absolute inset-0">
        <HeatwaveCanvas />
      </div>

      {/* Subtle legibility vignette so typography stays effortlessly crisp */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "radial-gradient(ellipse 76% 68% at 50% 48%, rgba(6, 9, 18, 0.22) 0%, rgba(6, 9, 18, 0.54) 100%)",
        }}
      />

      {/* Overlaid frameless top bar with TrafficLights (no opaque seam) */}
      <div
        onMouseDown={handleDragBarMouseDown}
        className="absolute inset-x-0 top-0 z-20 flex h-[38px] items-center px-3.5"
      >
        <TrafficLights
          focused={windowFocused}
          allowMaximize={false}
          onClose={() => void windowAction("close")}
          onMinimize={() => void windowAction("minimize")}
        />
      </div>

      {/* Centered staggered Apple launch choreography */}
      <div className="relative z-10 flex h-full w-full flex-col items-center justify-center px-10 text-center">
        {/* Emblem: scale 0.84 -> 1.0 entrance, then gentle breathing 1.0 <-> 1.03 */}
        <motion.div
          initial={reducedMotion ? false : { opacity: 0, scale: 0.84 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={
            reducedMotion
              ? { duration: 0.08 }
              : { duration: 0.58, ease: MACOS_EASE }
          }
          className="mb-5"
        >
          <motion.img
            src={ubacIconUrl}
            alt="Ubac"
            draggable={false}
            className="h-[112px] w-[112px] rounded-[26px] object-contain"
            animate={
              reducedMotion
                ? undefined
                : { scale: [1, 1.03, 1] }
            }
            transition={
              reducedMotion
                ? undefined
                : {
                    delay: 0.65,
                    duration: 3.6,
                    repeat: Infinity,
                    ease: "easeInOut",
                  }
            }
            style={{
              filter: "drop-shadow(0 18px 40px rgba(0, 0, 0, 0.52))",
            }}
          />
        </motion.div>

        {/* Wordmark + frosted glass 1.0 release pill */}
        <div className="flex items-center justify-center gap-3">
          <motion.h1
            initial={reducedMotion ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={
              reducedMotion
                ? { duration: 0.08 }
                : { delay: 0.18, duration: 0.44, ease: MACOS_EASE }
            }
            className="text-[40px] font-bold leading-none tracking-[-0.032em] text-white"
            style={{
              textShadow: "0 2px 18px rgba(0, 0, 0, 0.36)",
            }}
          >
            Ubac
          </motion.h1>

          <motion.span
            initial={reducedMotion ? false : { opacity: 0, scale: 0.72 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={
              reducedMotion
                ? { duration: 0.08 }
                : { delay: 0.34, ...MACOS_SPRING_POP }
            }
            className="inline-flex items-center rounded-full px-3 py-1 text-[14px] font-semibold tracking-[-0.01em] text-white tabular-nums"
            style={{
              backgroundColor: "rgba(255, 255, 255, 0.18)",
              border: "1px solid rgba(255, 255, 255, 0.34)",
              backdropFilter: "blur(18px) saturate(180%)",
              boxShadow:
                "0 6px 20px rgba(0, 0, 0, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.32)",
            }}
          >
            1.0
          </motion.span>
        </div>

        {/* Subtitle */}
        <motion.p
          initial={reducedMotion ? false : { opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={
            reducedMotion
              ? { duration: 0.08 }
              : { delay: 0.44, duration: 0.42, ease: MACOS_EASE }
          }
          className="mt-3 max-w-[390px] text-[14px] leading-[1.45]"
          style={{
            color: "rgba(255, 255, 255, 0.84)",
            textShadow: "0 1px 12px rgba(0, 0, 0, 0.45)",
          }}
        >
          Your Ubac 1.0 Mac desktop is ready. Continue to open Home.
        </motion.p>

        {/* StarBorderButton Continue */}
        <motion.div
          initial={reducedMotion ? false : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={
            reducedMotion
              ? { duration: 0.08 }
              : { delay: 0.56, duration: 0.4, ease: MACOS_EASE }
          }
          className="mt-7"
        >
          <StarBorderButton
            onClick={() => void handleContinue()}
            disabled={submitting}
          >
            {submitting ? "Opening Home..." : "Continue"}
          </StarBorderButton>
        </motion.div>
      </div>
    </div>
  );
}
