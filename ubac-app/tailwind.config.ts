import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        macos: {
          label: "var(--macos-label)",
          "secondary-label": "var(--macos-secondary-label)",
          "tertiary-label": "var(--macos-tertiary-label)",
          separator: "var(--macos-separator)",
          window: "var(--macos-window-bg)",
          sidebar: "var(--macos-sidebar-bg)",
          control: "var(--macos-control-bg)",
          card: "var(--macos-card-bg)",
          hover: "var(--macos-hover)",
          pressed: "var(--macos-pressed)",
          accent: "var(--macos-accent)",
          "accent-soft": "var(--macos-accent-soft)",
          "accent-fg": "var(--macos-accent-fg)",
          red: "var(--macos-system-red)",
          green: "var(--macos-system-green)",
          orange: "var(--macos-system-orange)",
          yellow: "var(--macos-system-yellow)",
          purple: "var(--macos-system-purple)",
          pink: "var(--macos-system-pink)",
          teal: "var(--macos-system-teal)",
          indigo: "var(--macos-system-indigo)",
          gray: "var(--macos-system-gray)",
        },
      },
      fontFamily: {
        sans: [
          '"Ubac Sans"',
          '"SF Pro Display"',
          '"SF Pro Text"',
          "-apple-system",
          "BlinkMacSystemFont",
          '"Inter"',
          '"Ubuntu Sans"',
          "sans-serif",
        ],
        serif: ['"Ubac Serif"', '"New York"', '"Source Serif 4"', "Georgia", "serif"],
        mono: ['"Ubac Mono"', '"SF Mono"', '"JetBrainsMono Nerd Font"', '"Ubuntu Sans Mono"', "monospace"],
      },
      fontSize: {
        display: ["32px", { lineHeight: "1.12", letterSpacing: "-0.028em", fontWeight: "700" }],
        title1: ["22px", { lineHeight: "1.2", letterSpacing: "-0.02em", fontWeight: "700" }],
        title2: ["17px", { lineHeight: "1.28", letterSpacing: "-0.015em", fontWeight: "600" }],
        headline: ["14px", { lineHeight: "1.35", letterSpacing: "-0.01em", fontWeight: "600" }],
        body: ["13px", { lineHeight: "1.45", letterSpacing: "0em", fontWeight: "400" }],
        subheadline: ["12px", { lineHeight: "1.4", letterSpacing: "0em", fontWeight: "400" }],
        caption: ["11px", { lineHeight: "1.35", letterSpacing: "0.01em", fontWeight: "500" }],
      },
      borderRadius: {
        micro: "4px",
        "segment-inner": "5px",
        control: "7px",
        card: "10px",
        popover: "10px",
        sheet: "12px",
        window: "12px",
      },
      boxShadow: {
        "macos-window": "var(--macos-shadow-window)",
        "macos-popover": "var(--macos-shadow-popover)",
        "macos-control": "var(--macos-shadow-control)",
      },
      backdropBlur: {
        vibrancy: "28px",
        popover: "24px",
        sheet: "32px",
      },
      transitionTimingFunction: {
        macos: "cubic-bezier(0.32, 0.72, 0, 1)",
      },
    },
  },
  plugins: [],
};

export default config;
