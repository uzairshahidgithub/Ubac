import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  Bell,
  Check,
  Info,
  Moon,
  Play,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Trash2,
} from "lucide-react";
import type { ColorSchemeMode, IEmojiPack, IInstalledFontFamily } from "@/shared/api-client";
import {
  BlueTickItem,
  DisclosureGroup,
  EmojiPreviewMenu,
  FluidSparkBar,
  FontPreviewMenu,
  GroupedList,
  HeatwaveCanvas,
  MacButton,
  MacPopover,
  MacSheet,
  MacSlider,
  MacSwitch,
  SearchField,
  SegmentedControl,
  SettingsRow,
  StarBorderButton,
  ToastHost,
  TrafficLights,
} from "@/shared/components";
import { useAppStore } from "@/shared/store/appStore";
import {
  ACCENT_LIST,
  getMotionTransition,
  MACOS_SPRING_GENTLE,
  MACOS_SPRING_POP,
  MACOS_SPRING_SNAPPY,
  MACOS_TYPOGRAPHY_SCALE,
} from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";

const SAMPLE_FONTS: IInstalledFontFamily[] = [
  {
    family: "Inter",
    slug: "inter",
    styles: ["Regular", "Medium", "SemiBold", "Bold"],
    source: "ubac-custom",
    category: "sans-serif",
    langs: ["en", "de", "fr", "es"],
    sampleFile: "",
    fontUrl: "",
  },
  {
    family: "Source Serif 4",
    slug: "source-serif-4",
    styles: ["Regular", "SemiBold"],
    source: "ubac-custom",
    category: "serif",
    langs: ["en", "fr", "de"],
    sampleFile: "",
    fontUrl: "",
  },
  {
    family: "JetBrainsMono Nerd Font",
    slug: "jetbrains-mono",
    styles: ["Regular", "Medium"],
    source: "ubac-custom",
    category: "monospace",
    langs: ["en"],
    sampleFile: "",
    fontUrl: "",
  },
  {
    family: "Ubuntu Sans",
    slug: "ubuntu-sans",
    styles: ["Regular", "Medium", "Bold"],
    source: "system",
    category: "sans-serif",
    langs: ["en", "ru", "el"],
    sampleFile: "",
    fontUrl: "",
  },
  {
    family: "Georgia",
    slug: "georgia",
    styles: ["Regular", "Bold"],
    source: "system",
    category: "serif",
    langs: ["en", "fr"],
    sampleFile: "",
    fontUrl: "",
  },
  {
    family: "Liberation Mono",
    slug: "liberation-mono",
    styles: ["Regular", "Bold"],
    source: "system",
    category: "monospace",
    langs: ["en"],
    sampleFile: "",
    fontUrl: "",
  },
];

const SAMPLE_EMOJI_PACKS: IEmojiPack[] = [
  {
    id: "apple-color",
    family: "Apple Color Emoji",
    license: "System",
    sourceKind: "reference",
    description: "Glossy dimensional glyphs modeled after macOS.",
    sampleEmojis: "😀🎉🚀✨❤️🔥",
    installed: false,
    active: false,
    fontUrl: "",
  },
  {
    id: "noto-color",
    family: "Noto Color Emoji",
    license: "OFL-1.1",
    sourceKind: "open",
    description: "Friendly rounded glyphs with wide Unicode coverage.",
    sampleEmojis: "😄🌟🎯💡💜🌿",
    installed: true,
    active: true,
    fontUrl: "",
  },
  {
    id: "twemoji",
    family: "Twemoji Mozilla",
    license: "CC-BY-4.0",
    sourceKind: "open",
    description: "Flat, high-contrast vector emoji set.",
    sampleEmojis: "😎🎵🌍⚡🏆☕",
    installed: false,
    active: false,
    fontUrl: "",
  },
  {
    id: "fluent-ui",
    family: "Fluent UI Emoji",
    license: "MIT",
    sourceKind: "open",
    description: "Soft-shaded modern geometric emoji suite.",
    sampleEmojis: "🥳🪐🎨🧩💎🌈",
    installed: false,
    active: false,
    fontUrl: "",
  },
  {
    id: "openmoji",
    family: "OpenMoji",
    license: "CC-BY-SA-4.0",
    sourceKind: "open",
    description: "Crisp outline-driven editorial glyphs.",
    sampleEmojis: "🙂📚🛠️🧭☀️🍀",
    installed: false,
    active: false,
    fontUrl: "",
  },
];

const SURFACE_SWATCHES = [
  { name: "Window", cssVar: "--macos-window-bg" },
  { name: "Sidebar", cssVar: "--macos-sidebar-bg" },
  { name: "Card", cssVar: "--macos-card-bg" },
  { name: "Control", cssVar: "--macos-control-bg" },
  { name: "Accent", cssVar: "--macos-accent" },
  { name: "Accent Soft", cssVar: "--macos-accent-soft" },
  { name: "Label", cssVar: "--macos-label" },
  { name: "Secondary Label", cssVar: "--macos-secondary-label" },
  { name: "Separator", cssVar: "--macos-separator" },
];

const SPRING_DEMOS = [
  {
    id: "snappy",
    name: "Snappy",
    spec: "stiffness 380 · damping 30 · mass 0.8",
    transition: MACOS_SPRING_SNAPPY,
  },
  {
    id: "gentle",
    name: "Gentle",
    spec: "stiffness 180 · damping 22 · mass 1.0",
    transition: MACOS_SPRING_GENTLE,
  },
  {
    id: "pop",
    name: "Pop",
    spec: "stiffness 420 · damping 24 · mass 0.7",
    transition: MACOS_SPRING_POP,
  },
];

export const DesignSystemStorybookPage: React.FC = () => {
  const colorScheme = useAppStore((s) => s.colorScheme);
  const resolvedDark = useAppStore((s) => s.resolvedDark);
  const accentSlug = useAppStore((s) => s.accentSlug);
  const reducedMotion = useAppStore((s) => s.reducedMotion);
  const setThemePreview = useAppStore((s) => s.setThemePreview);
  const setReducedMotion = useAppStore((s) => s.setReducedMotion);
  const setActiveSection = useAppStore((s) => s.setActiveSection);
  const windowFocused = useAppStore((s) => s.windowFocused);
  const pushToast = useAppStore((s) => s.pushToast);

  const [switchA, setSwitchA] = useState(true);
  const [switchB, setSwitchB] = useState(false);
  const [sliderVal, setSliderVal] = useState(64);
  const [searchVal, setSearchVal] = useState("");
  const [segmentVal, setSegmentVal] = useState<"compact" | "balanced" | "spacious">("balanced");
  const [sheetOpen, setSheetOpen] = useState(false);
  const [selectedFont, setSelectedFont] = useState("Inter");
  const [selectedEmoji, setSelectedEmoji] = useState("Noto Color Emoji");
  const [springMoved, setSpringMoved] = useState(false);
  const [progress, setProgress] = useState(0.68);
  const [demoFocused, setDemoFocused] = useState(true);

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", resolvedDark);
    root.classList.toggle("light", !resolvedDark);
    root.setAttribute("data-accent", accentSlug || "blue");
  }, [resolvedDark, accentSlug]);

  const currentAccent = ACCENT_LIST.find((a) => a.slug === accentSlug) ?? ACCENT_LIST[0];
  const currentAccentHex = resolvedDark ? currentAccent.dark : currentAccent.light;

  const handleSchemeChange = (val: "prefer-light" | "prefer-dark") => {
    setThemePreview(val as ColorSchemeMode, accentSlug);
  };

  return (
    <div className="relative flex h-full w-full flex-col overflow-hidden bg-macos-window text-macos-label">
      {/* Top Toolbar */}
      <header
        data-tauri-drag-region
        className="macos-titlebar z-20 flex h-[54px] shrink-0 items-center justify-between gap-4 border-b border-macos-separator px-5"
      >
        <div className="flex min-w-0 items-center gap-4">
          <TrafficLights focused={windowFocused} />
          <MacButton
            variant="ghost"
            size="sm"
            icon={<ArrowLeft className="h-[14px] w-[14px]" strokeWidth={1.75} />}
            onClick={() => setActiveSection("appearance")}
          >
            Back to Ubac
          </MacButton>
          <h1 className="truncate text-[15px] font-semibold tracking-[-0.015em] text-macos-label">
            Design System
          </h1>
        </div>

        <div className="flex shrink-0 items-center gap-3">
          <SegmentedControl<"prefer-light" | "prefer-dark">
            size="sm"
            layoutId="storybook-theme-mode"
            ariaLabel="Color scheme"
            value={resolvedDark ? "prefer-dark" : "prefer-light"}
            onChange={handleSchemeChange}
            options={[
              { value: "prefer-light", label: "Light", icon: <Sun className="h-[13px] w-[13px]" strokeWidth={1.75} /> },
              { value: "prefer-dark", label: "Dark", icon: <Moon className="h-[13px] w-[13px]" strokeWidth={1.75} /> },
            ]}
          />
          <div className="hidden items-center gap-2 sm:flex">
            <span className="text-[12px] text-macos-secondary-label">Reduce motion</span>
            <MacSwitch
              checked={reducedMotion}
              onCheckedChange={setReducedMotion}
              ariaLabel="Toggle reduced motion"
            />
          </div>
        </div>
      </header>

      {/* Scrollable Specimen Canvas */}
      <main className="flex-1 overflow-y-auto px-6 py-8">
        <div className="mx-auto flex max-w-[1040px] flex-col gap-10 pb-16">
          {/* Intro Header */}
          <section className="flex flex-col gap-3">
            <h2 className="text-display text-macos-label text-balance">
              Ubac Component Language
            </h2>
            <p className="max-w-[68ch] text-[14px] leading-relaxed text-macos-secondary-label">
              Live reference for macOS-aligned surfaces, high-contrast semantic tokens, spring physics, and
              interactive controls across Light, Dark, and all ten system accents.
            </p>
          </section>

          {/* 10-Accent Palette Switcher */}
          <GroupedList
            title="System Accent"
            description="Select an accent to preview rings, selections, switches, sliders, and primary actions across every token."
          >
            <div className="flex flex-wrap items-center gap-2.5 p-4">
              {ACCENT_LIST.map((accent) => {
                const active = accent.slug === accentSlug;
                const swatchColor = resolvedDark ? accent.dark : accent.light;
                return (
                  <button
                    key={accent.slug}
                    type="button"
                    onClick={() => setThemePreview(colorScheme, accent.slug)}
                    aria-pressed={active}
                    className={cn(
                      "inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-[12.5px] font-medium transition-colors",
                      "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent",
                      active
                        ? "border-macos-accent bg-macos-accent-soft text-macos-label"
                        : "border-macos-separator bg-macos-control text-macos-secondary-label hover:bg-macos-hover hover:text-macos-label",
                    )}
                  >
                    <span
                      className="flex h-[14px] w-[14px] items-center justify-center rounded-full border border-black/15"
                      style={{ backgroundColor: swatchColor }}
                    >
                      {active && (
                        <Check
                          className="h-[9px] w-[9px]"
                          style={{ color: "var(--macos-accent-fg)" }}
                          strokeWidth={3}
                        />
                      )}
                    </span>
                    <span>{accent.label}</span>
                  </button>
                );
              })}
            </div>
          </GroupedList>

          {/* Semantic Color Swatches */}
          <section className="flex flex-col gap-3">
            <h3 className="text-title2 text-macos-label">Color Tokens</h3>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {SURFACE_SWATCHES.map((swatch) => (
                <div
                  key={swatch.cssVar}
                  className="overflow-hidden rounded-[10px] border border-macos-separator bg-macos-card"
                >
                  <div
                    className="h-[52px] w-full border-b border-macos-separator"
                    style={{ background: `var(${swatch.cssVar})` }}
                  />
                  <div className="px-3 py-2">
                    <div className="text-[12.5px] font-medium text-macos-label">{swatch.name}</div>
                    <div className="mt-0.5 truncate font-mono text-[10.5px] text-macos-secondary-label">
                      {swatch.cssVar}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* Typography Scale */}
          <section className="flex flex-col gap-3">
            <h3 className="text-title2 text-macos-label">Typography Scale</h3>
            <div className="overflow-hidden rounded-[10px] border border-macos-separator bg-macos-card divide-y divide-macos-separator">
              {(Object.entries(MACOS_TYPOGRAPHY_SCALE) as Array<[string, { size: string; lineHeight: string; weight: number; tracking: string }]>).map(
                ([name, spec]) => (
                  <div
                    key={name}
                    className="flex flex-col justify-between gap-2 px-4 py-3 sm:flex-row sm:items-baseline"
                  >
                    <span
                      className="text-macos-label truncate"
                      style={{
                        fontSize: spec.size,
                        lineHeight: spec.lineHeight,
                        fontWeight: spec.weight,
                        letterSpacing: spec.tracking,
                      }}
                    >
                      {name.charAt(0).toUpperCase() + name.slice(1)} specimen
                    </span>
                    <span className="shrink-0 font-mono text-[11px] tabular-nums text-macos-secondary-label">
                      {spec.size} / {spec.lineHeight} · w{spec.weight} · {spec.tracking}
                    </span>
                  </div>
                ),
              )}
            </div>
          </section>

          {/* Motion Spring Curves */}
          <GroupedList
            title="Motion Physics"
            description="Spring presets automatically collapse to instant transitions when system or app Reduce Motion is enabled."
            headerAction={
              <MacButton
                variant="secondary"
                size="sm"
                icon={<Play className="h-[13px] w-[13px]" strokeWidth={1.75} />}
                onClick={() => setSpringMoved((v) => !v)}
              >
                Trigger springs
              </MacButton>
            }
          >
            {SPRING_DEMOS.map((demo) => (
              <div key={demo.id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-[210px]">
                  <div className="text-[13px] font-medium text-macos-label">{demo.name}</div>
                  <div className="font-mono text-[11px] tabular-nums text-macos-secondary-label">
                    {demo.spec}
                  </div>
                </div>
                <div className="relative h-[28px] flex-1 max-w-[420px] rounded-full bg-[var(--macos-inset-bg)] border border-macos-separator px-1 flex items-center">
                  <motion.div
                    initial={false}
                    animate={{ left: springMoved ? "calc(100% - 22px)" : "4px" }}
                    transition={getMotionTransition(demo.transition, reducedMotion)}
                    className="absolute top-[4px] h-[18px] w-[18px] rounded-full bg-macos-accent shadow-macos-control"
                  />
                </div>
              </div>
            ))}
          </GroupedList>

          {/* Font & Emoji Live Preview Menus */}
          <GroupedList
            title="Live Font & Emoji Previews"
            description="Every dropdown row renders its own typeface and sample text using @font-face before applying system-wide."
          >
            <SettingsRow
              title="Interface Typeface"
              description="Virtualized Radix Popover with live search and per-row @font-face loading."
              control={
                <FontPreviewMenu
                  value={selectedFont}
                  onSelect={setSelectedFont}
                  fonts={SAMPLE_FONTS}
                  allowDefault
                  sampleText="Pack my box with five dozen liquor jugs 0123"
                  ariaLabel="Storybook font preview selector"
                />
              }
            />
            <SettingsRow
              title="Emoji Style Pack"
              description="Distinct miniature vector chips identify uninstalled packs prior to download."
              control={
                <EmojiPreviewMenu
                  value={selectedEmoji}
                  onSelect={setSelectedEmoji}
                  packs={SAMPLE_EMOJI_PACKS}
                  ariaLabel="Storybook emoji preview selector"
                />
              }
            />
          </GroupedList>

          {/* Core Controls Specimen */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <GroupedList title="Buttons & Window Controls">
              <div className="flex flex-wrap items-center gap-2.5 p-4">
                <MacButton variant="primary" onClick={() => pushToast("Primary action triggered", "success")}>
                  Primary
                </MacButton>
                <MacButton variant="secondary">Secondary</MacButton>
                <MacButton variant="ghost">Ghost</MacButton>
                <MacButton variant="glass">Glass</MacButton>
                <MacButton variant="destructive" icon={<Trash2 className="h-[13.5px] w-[13.5px]" strokeWidth={1.75} />}>
                  Remove
                </MacButton>
                <MacButton variant="secondary" loading>
                  Applying
                </MacButton>
              </div>
              <SettingsRow
                title="Traffic Lights"
                description="Hover to reveal crisp SVG glyphs; muted when window is unfocused."
                control={
                  <div className="flex items-center gap-3">
                    <TrafficLights focused={demoFocused} />
                    <MacButton size="sm" variant="ghost" onClick={() => setDemoFocused((f) => !f)}>
                      {demoFocused ? "Unfocus" : "Focus"}
                    </MacButton>
                  </div>
                }
              />
              <SettingsRow
                title="Overlays & Notifications"
                control={
                  <div className="flex items-center gap-2">
                    <MacPopover
                      align="end"
                      trigger={
                        <MacButton size="sm" variant="secondary" icon={<Info className="h-[13px] w-[13px]" strokeWidth={1.75} />}>
                          Popover
                        </MacButton>
                      }
                    >
                      <div className="w-[220px] p-2 text-[12.5px] text-macos-secondary-label">
                        Translucent vibrancy popover aligned cleanly to its trigger.
                      </div>
                    </MacPopover>
                    <MacButton size="sm" variant="secondary" onClick={() => setSheetOpen(true)}>
                      Open Sheet
                    </MacButton>
                    <MacButton
                      size="sm"
                      variant="ghost"
                      icon={<Bell className="h-[13px] w-[13px]" strokeWidth={1.75} />}
                      onClick={() => pushToast("Saved appearance snapshot", "info")}
                    >
                      Toast
                    </MacButton>
                  </div>
                }
              />
            </GroupedList>

            <GroupedList title="Selection & Inputs">
              <SettingsRow
                title="Density"
                control={
                  <SegmentedControl<"compact" | "balanced" | "spacious">
                    size="sm"
                    layoutId="storybook-density"
                    value={segmentVal}
                    onChange={setSegmentVal}
                    options={[
                      { value: "compact", label: "Compact" },
                      { value: "balanced", label: "Balanced" },
                      { value: "spacious", label: "Spacious" },
                    ]}
                  />
                }
              />
              <SettingsRow
                title="Pair wallpapers with mode"
                control={<MacSwitch checked={switchA} onCheckedChange={setSwitchA} ariaLabel="Pair wallpapers" />}
              />
              <SettingsRow
                title="Watch external changes"
                control={<MacSwitch checked={switchB} onCheckedChange={setSwitchB} ariaLabel="Watch external changes" />}
              />
              <SettingsRow
                title="Blur intensity"
                description={`Current value: ${sliderVal}%`}
                control={
                  <div className="flex w-[160px] items-center gap-3">
                    <MacSlider
                      value={sliderVal}
                      min={0}
                      max={100}
                      onChange={setSliderVal}
                      ariaLabel="Blur intensity"
                    />
                    <span className="w-[32px] text-right font-mono text-[11.5px] tabular-nums text-macos-secondary-label">
                      {sliderVal}%
                    </span>
                  </div>
                }
              />
              <div className="p-4">
                <SearchField
                  value={searchVal}
                  onChange={setSearchVal}
                  placeholder="Filter settings, fonts, or extensions…"
                />
              </div>
            </GroupedList>
          </section>

          {/* Progress & Disclosure */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <GroupedList
              title="Apply Progress"
              headerAction={
                <MacButton
                  size="sm"
                  variant="ghost"
                  onClick={() => setProgress((p) => (p >= 0.99 ? 0.25 : Math.min(1, p + 0.25)))}
                >
                  Step
                </MacButton>
              }
            >
              <div className="flex flex-col gap-3 p-4">
                <FluidSparkBar fraction={progress} active={progress < 1} />
                <div className="flex flex-col gap-0.5">
                  <BlueTickItem label="Snapshot created" checked detail="ubac-backup-2026" />
                  <BlueTickItem label="Applying shell & GTK tokens" checked={progress >= 0.5} active={progress > 0.25 && progress < 0.5} />
                  <BlueTickItem label="Compiling unified font stack" checked={progress >= 0.99} active={progress >= 0.5 && progress < 0.99} />
                </div>
              </div>
            </GroupedList>

            <div className="flex flex-col gap-3">
              <h3 className="px-1 text-[13px] font-semibold tracking-[-0.01em] text-macos-label">
                Disclosure Group
              </h3>
              <DisclosureGroup
                title="Advanced compositor options"
                subtitle="Expand to inspect corner radius and shadow tuning"
                defaultOpen
                badge={
                  <span className="inline-flex items-center gap-1 rounded-full bg-[var(--macos-inset-bg)] px-2 py-0.5 text-[11px] font-medium text-macos-secondary-label">
                    <SlidersHorizontal className="h-[11px] w-[11px]" strokeWidth={1.75} />
                    3 keys
                  </span>
                }
              >
                <p className="text-[12.5px] leading-relaxed text-macos-secondary-label">
                  Disclosure containers reveal secondary configuration inline without pushing users into unnecessary modal workflows.
                </p>
              </DisclosureGroup>
            </div>
          </section>

          {/* Heatwave Shader + StarBorderButton Hero */}
          <section className="relative h-[220px] w-full overflow-hidden rounded-[12px] border border-macos-separator shadow-macos-window">
            <HeatwaveCanvas
              accentHex={currentAccentHex}
              reducedMotion={reducedMotion}
            />
            <div className="relative z-10 flex h-full w-full flex-col items-center justify-center gap-4 px-6 text-center">
              <p className="max-w-[44ch] text-[15px] font-medium leading-snug text-white drop-shadow-[0_1px_12px_rgba(0,0,0,0.45)]">
                Interactive WebGL2 Heatwave shader with pointer drift, click ripple, and reduced-motion stillness.
              </p>
              <StarBorderButton onClick={() => pushToast("Get Started action invoked", "success")}>
                <Sparkles className="h-[15px] w-[15px]" strokeWidth={1.75} />
                <span>Get Started</span>
              </StarBorderButton>
            </div>
          </section>
        </div>
      </main>

      <MacSheet
        open={sheetOpen}
        onOpenChange={setSheetOpen}
        title="Restore Point Details"
        description="Titlebar-anchored spring sheet with frosted backdrop and Escape dismissal."
        headerActions={
          <MacButton variant="primary" size="sm" onClick={() => setSheetOpen(false)}>
            Done
          </MacButton>
        }
      >
        <div className="flex flex-col gap-3 text-[13px] leading-relaxed text-macos-secondary-label">
          <p>
            Sheets keep context visible behind the frosted overlay so you can inspect changes, confirm backups, or edit extension preferences without losing your place.
          </p>
          <div className="rounded-[8px] border border-macos-separator bg-macos-card p-3 font-mono text-[11.5px] tabular-nums text-macos-label">
            accent={accentSlug} · scheme={resolvedDark ? "dark" : "light"} · reducedMotion={String(reducedMotion)}
          </div>
        </div>
      </MacSheet>

      <ToastHost />
    </div>
  );
};
