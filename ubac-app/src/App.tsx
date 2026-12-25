import { useEffect, useState } from "react";
import { MotionConfig, motion } from "framer-motion";
import {
  getLaunchConfig,
  isTauriRuntime,
  setWindowMode,
  ubacCall,
  type IAppearanceState,
  type IBootstrapPayload,
} from "@/shared/api-client";
import { MacWindowShell, ToastHost } from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import { MACOS_EASE } from "@/shared/tokens";
import { SetupAssistantScreen, UbacWelcomePopup } from "@/modules/onboarding";
import { AppearancePage } from "@/modules/appearance";
import { TypographyPage } from "@/modules/typography";
import { ExtensionsPage } from "@/modules/extensions";
import { PerformancePage } from "@/modules/performance";
import { BackupsPage } from "@/modules/backups";
import { AboutPage } from "@/modules/about";
import { DesignSystemStorybookPage } from "@/modules/storybook";

const SECTION_META: Record<string, { title: string; subtitle: string }> = {
  appearance: {
    title: "Appearance",
    subtitle: "Look, accent color, icons, and desktop wallpapers",
  },
  typography: {
    title: "Typography & Emojis",
    subtitle: "Preview every font and emoji live before applying system-wide",
  },
  extensions: {
    title: "Desktop Features",
    subtitle: "Dock, menu bar, blur, clipboard, and emoji tools",
  },
  performance: {
    title: "Speed & Smoothness",
    subtitle: "Tune animations and visual effects for your hardware",
  },
  backups: {
    title: "Backups",
    subtitle: "Restore points, pinning, and portable archives",
  },
  about: {
    title: "About",
    subtitle: "System details, updates, and developer support",
  },
  storybook: {
    title: "Design System",
    subtitle: "macOS HIG tokens, components, and spring motion reference",
  },
};

export function App() {
  const bootstrapped = useAppStore((s) => s.bootstrapped);
  const activeView = useAppStore((s) => s.activeView);
  const activeSection = useAppStore((s) => s.activeSection);
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const accentSlug = useAppStore((s) => s.accentSlug);
  const reducedMotion = useAppStore((s) => s.reducedMotion);
  const ubacIconUrl = useAppStore((s) => s.ubacIconUrl);
  const setBootstrap = useAppStore((s) => s.setBootstrap);
  const setActiveView = useAppStore((s) => s.setActiveView);
  const setStage = useAppStore((s) => s.setStage);
  const setActiveSection = useAppStore((s) => s.setActiveSection);
  const setAppearance = useAppStore((s) => s.setAppearance);
  const setReducedMotion = useAppStore((s) => s.setReducedMotion);
  const setWindowFocused = useAppStore((s) => s.setWindowFocused);
  const pushToast = useAppStore((s) => s.pushToast);

  const [bootError, setBootError] = useState<string | null>(null);

  // Sync light/dark theme class and accent attribute onto <html>
  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", resolvedDark);
    root.classList.toggle("light", !resolvedDark);
    root.dataset.accent = accentSlug || "blue";
  }, [resolvedDark, accentSlug]);

  // Track window focus for authentic muted traffic lights when unfocused
  useEffect(() => {
    const onFocus = () => setWindowFocused(true);
    const onBlur = () => setWindowFocused(false);
    window.addEventListener("focus", onFocus);
    window.addEventListener("blur", onBlur);
    return () => {
      window.removeEventListener("focus", onFocus);
      window.removeEventListener("blur", onBlur);
    };
  }, [setWindowFocused]);

  // Sync OS prefers-reduced-motion
  useEffect(() => {
    if (!window.matchMedia) return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (mq.matches) setReducedMotion(true);
    const handler = (ev: MediaQueryListEvent) => setReducedMotion(ev.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, [setReducedMotion]);

  // Bootstrap from Python GNOME RPC bridge + Tauri launch flags
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [launch, boot] = await Promise.all([
          getLaunchConfig(),
          ubacCall<IBootstrapPayload>("app.bootstrap"),
        ]);
        if (cancelled) return;
        setBootstrap(boot, launch.view);
      } catch (err) {
        if (cancelled) return;
        setBootError(err instanceof Error ? err.message : "Could not connect to Ubac desktop engine.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [setBootstrap]);

  // Listen for native system tray actions inside Tauri 2
  useEffect(() => {
    if (!isTauriRuntime()) return;
    let unlisten: (() => void) | null = null;
    (async () => {
      try {
        const { listen } = await import("@tauri-apps/api/event");
        unlisten = await listen<{ action?: string }>("ubac://tray-action", async (ev) => {
          if (ev.payload?.action === "open") {
            return;
          }
          try {
            const st = await ubacCall<IAppearanceState>("appearance.getState");
            setAppearance(st);
          } catch {
            // Non-fatal
          }
        });
      } catch {
        // Non-fatal
      }
    })();
    return () => {
      if (unlisten) unlisten();
    };
  }, [setAppearance]);

  // Resize/re-center Tauri window cleanly per active view
  useEffect(() => {
    if (!bootstrapped) return;
    if (activeView === "wizard" || activeView === "get_started") {
      setWindowMode("popup");
    } else {
      setWindowMode("dashboard");
    }
  }, [bootstrapped, activeView]);

  // Loading & fatal error states (clean macOS palette, no blank white flash)
  if (!bootstrapped) {
    return (
      <div
        className="flex h-screen w-screen flex-col items-center justify-center gap-4"
        style={{ background: "var(--macos-window-bg)", color: "var(--macos-label)" }}
      >
        <img src={ubacIconUrl} alt="Ubac" className="h-16 w-16 rounded-2xl shadow-lg" />
        {bootError ? (
          <div className="max-w-md space-y-3 text-center">
            <h1 className="text-[17px] font-semibold">Unable to start Ubac</h1>
            <p className="text-[13px]" style={{ color: "var(--macos-secondary-label)" }}>
              {bootError}
            </p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="rounded-[7px] px-4 py-1.5 text-[13px] font-medium text-white"
              style={{ background: "var(--macos-accent)" }}
            >
              Try Again
            </button>
          </div>
        ) : (
          <p className="text-[13px]" style={{ color: "var(--macos-secondary-label)" }}>
            Starting Ubac…
          </p>
        )}
      </div>
    );
  }

  const meta = SECTION_META[activeSection] || SECTION_META.appearance;

  const renderSection = () => {
    switch (activeSection) {
      case "typography":
        return <TypographyPage />;
      case "extensions":
        return <ExtensionsPage />;
      case "performance":
        return <PerformancePage />;
      case "backups":
        return <BackupsPage />;
      case "about":
        return <AboutPage />;
      case "appearance":
      default:
        return <AppearancePage />;
    }
  };

  return (
    <MotionConfig reducedMotion="user">
      <div className="h-screen w-screen overflow-hidden" style={{ background: "var(--macos-window-bg)" }}>
        {activeView === "wizard" && (
          <motion.div
            key="wizard"
            className="h-full w-full"
            initial={reducedMotion ? false : { opacity: 0.85 }}
            animate={{ opacity: 1 }}
            transition={{ duration: reducedMotion ? 0 : 0.2, ease: MACOS_EASE }}
          >
            <SetupAssistantScreen
              onCompleteFallback={() => {
                setStage("get_started");
                setActiveView("get_started");
              }}
            />
          </motion.div>
        )}

        {activeView === "get_started" && (
          <motion.div
            key="get_started"
            className="h-full w-full"
            initial={reducedMotion ? false : { opacity: 0.85 }}
            animate={{ opacity: 1 }}
            transition={{ duration: reducedMotion ? 0 : 0.22, ease: MACOS_EASE }}
          >
            <UbacWelcomePopup
              onContinue={() => {
                setStage("dashboard");
                setActiveSection("appearance");
                setActiveView("dashboard");
                pushToast("Welcome to Ubac Home", "success");
              }}
            />
          </motion.div>
        )}

        {activeView === "storybook" && (
          <motion.div
            key="storybook"
            className="h-full w-full"
            initial={reducedMotion ? false : { opacity: 0.9, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: reducedMotion ? 0 : 0.18, ease: MACOS_EASE }}
          >
            <DesignSystemStorybookPage />
          </motion.div>
        )}

        {activeView === "dashboard" && (
          <div key="dashboard" className="h-full w-full">
            <MacWindowShell title={meta.title} subtitle={meta.subtitle}>
              <motion.div
                key={activeSection}
                initial={reducedMotion ? false : { opacity: 0.85, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: reducedMotion ? 0 : 0.16, ease: MACOS_EASE }}
              >
                {renderSection()}
              </motion.div>
            </MacWindowShell>
          </div>
        )}
        <ToastHost />
      </div>
    </MotionConfig>
  );
}
