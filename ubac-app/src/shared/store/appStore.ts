import { create } from "zustand";
import type {
  ColorSchemeMode,
  IAppearanceState,
  IBootstrapPayload,
  NavSection,
  OnboardingStage,
} from "@/shared/api-client";

export interface IToastItem {
  id: string;
  title: string;
  tone: "info" | "success" | "warning" | "error";
}

export interface IAppUiState {
  bootstrapped: boolean;
  stage: OnboardingStage;
  activeView: "wizard" | "get_started" | "dashboard" | "storybook";
  activeSection: NavSection;
  sidebarCollapsed: boolean;
  colorScheme: ColorSchemeMode;
  resolvedDark: boolean;
  accentSlug: string;
  reducedMotion: boolean;
  windowFocused: boolean;
  ubacIconUrl: string;
  assetBaseUrl: string;
  bootstrap: IBootstrapPayload | null;
  appearance: IAppearanceState | null;
  toasts: IToastItem[];
  setBootstrap: (data: IBootstrapPayload, launchView: string) => void;
  setActiveView: (v: "wizard" | "get_started" | "dashboard" | "storybook") => void;
  setStage: (stage: OnboardingStage) => void;
  setActiveSection: (s: NavSection) => void;
  toggleSidebar: () => void;
  setAppearance: (state: IAppearanceState) => void;
  setThemePreview: (scheme: ColorSchemeMode, accentSlug: string) => void;
  setReducedMotion: (reduced: boolean) => void;
  setWindowFocused: (focused: boolean) => void;
  pushToast: (title: string, tone?: IToastItem["tone"]) => void;
  dismissToast: (id: string) => void;
}

function resolveIsDark(scheme: ColorSchemeMode): boolean {
  if (scheme === "prefer-dark") return true;
  if (scheme === "prefer-light") return false;
  if (typeof window !== "undefined" && window.matchMedia) {
    return window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  return true;
}

export const useAppStore = create<IAppUiState>((set, get) => ({
  bootstrapped: false,
  stage: "wizard",
  activeView: "wizard",
  activeSection: "appearance",
  sidebarCollapsed: false,
  colorScheme: "prefer-dark",
  resolvedDark: true,
  accentSlug: "blue",
  reducedMotion: false,
  windowFocused: true,
  ubacIconUrl: "/assets/ubac.png",
  assetBaseUrl: "",
  bootstrap: null,
  appearance: null,
  toasts: [],

  setBootstrap: (data, launchView) => {
    const liveScheme = data.appearance.liveAppearance.color_scheme || "prefer-dark";
    const liveAccent = data.appearance.liveAppearance.accent_color || "blue";
    const sysReducedMotion =
      typeof window !== "undefined" &&
      Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
    const view =
      launchView === "wizard" ||
      launchView === "get_started" ||
      launchView === "dashboard" ||
      launchView === "storybook"
        ? launchView
        : data.stage;
    set({
      bootstrapped: true,
      bootstrap: data,
      stage: data.stage,
      activeView: view,
      activeSection: view === "storybook" ? "storybook" : "appearance",
      appearance: data.appearance,
      colorScheme: liveScheme,
      resolvedDark: resolveIsDark(liveScheme),
      accentSlug: liveAccent,
      ubacIconUrl: data.ubacIconUrl || "/assets/ubac.png",
      assetBaseUrl: data.assetBaseUrl,
      reducedMotion:
        sysReducedMotion || data.appearance.liveAppearance.enable_animations === false,
    });
  },

  setActiveView: (activeView) => set({ activeView }),
  setStage: (stage) => set({ stage }),
  setActiveSection: (activeSection) =>
    set({
      activeSection,
      activeView: activeSection === "storybook" ? "storybook" : "dashboard",
    }),
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  setAppearance: (appearance) => {
    const scheme = appearance.liveAppearance.color_scheme || get().colorScheme;
    const accent = appearance.liveAppearance.accent_color || get().accentSlug;
    set({
      appearance,
      colorScheme: scheme,
      resolvedDark: resolveIsDark(scheme),
      accentSlug: accent,
    });
  },
  setThemePreview: (scheme, accentSlug) =>
    set({
      colorScheme: scheme,
      resolvedDark: resolveIsDark(scheme),
      accentSlug,
    }),
  setReducedMotion: (reducedMotion) => set({ reducedMotion }),
  setWindowFocused: (windowFocused) => set({ windowFocused }),
  pushToast: (title, tone = "info") => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    set((s) => ({ toasts: [...s.toasts.slice(-2), { id, title, tone }] }));
    window.setTimeout(() => {
      get().dismissToast(id);
    }, 3800);
  },
  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}));
