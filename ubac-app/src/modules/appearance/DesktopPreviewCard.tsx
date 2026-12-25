import { Check } from "lucide-react";
import type { ColorSchemeMode } from "@/shared/api-client";

export interface DesktopPreviewCardProps {
  mode: ColorSchemeMode;
  label: string;
  selected: boolean;
  accentHex: string;
  disabled?: boolean;
  onSelect: (mode: ColorSchemeMode) => void;
}

function MiniDesktopArt({ mode, accentHex }: { mode: ColorSchemeMode; accentHex: string }) {
  const uid = `ubac-desk-${mode}`;

  if (mode === "default") {
    return (
      <svg viewBox="0 0 132 82" className="h-full w-full" aria-hidden="true">
        <defs>
          <clipPath id={`${uid}-left`}>
            <rect x="0" y="0" width="66" height="82" />
          </clipPath>
          <clipPath id={`${uid}-right`}>
            <rect x="66" y="0" width="66" height="82" />
          </clipPath>
          <linearGradient id={`${uid}-wl`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#D6E6FF" />
            <stop offset="55%" stopColor="#EBF0F8" />
            <stop offset="100%" stopColor="#CFD8F0" />
          </linearGradient>
          <linearGradient id={`${uid}-wd`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#1B2845" />
            <stop offset="55%" stopColor="#141824" />
            <stop offset="100%" stopColor="#261E3D" />
          </linearGradient>
        </defs>

        {/* Left half: Light */}
        <g clipPath={`url(#${uid}-left)`}>
          <rect width="132" height="82" fill={`url(#${uid}-wl)`} />
          <circle cx="28" cy="24" r="30" fill={accentHex} opacity="0.22" />
          <rect x="0" y="0" width="132" height="8" fill="rgba(255,255,255,0.78)" />
          <rect x="6" y="2.8" width="18" height="2.4" rx="1.2" fill="rgba(29,29,31,0.45)" />
          <rect x="20" y="18" width="92" height="46" rx="5" fill="#FFFFFF" stroke="rgba(0,0,0,0.08)" />
          <rect x="20" y="18" width="92" height="11" rx="5" fill="#F2F2F7" />
          <rect x="20" y="24" width="92" height="5" fill="#F2F2F7" />
          <circle cx="26.5" cy="23.5" r="1.8" fill="#FF5F57" />
          <circle cx="32.5" cy="23.5" r="1.8" fill="#FEBC2E" />
          <circle cx="38.5" cy="23.5" r="1.8" fill="#28C840" />
          <rect x="20" y="29" width="24" height="35" fill="#F7F7FA" />
          <rect x="25" y="35" width="14" height="3.2" rx="1.6" fill={accentHex} opacity="0.9" />
          <rect x="25" y="42" width="12" height="2.6" rx="1.3" fill="rgba(29,29,31,0.18)" />
          <rect x="51" y="36" width="28" height="3" rx="1.5" fill="rgba(29,29,31,0.22)" />
          <rect x="51" y="43" width="48" height="2.5" rx="1.25" fill="rgba(29,29,31,0.12)" />
          <rect x="34" y="70" width="64" height="7" rx="3.5" fill="rgba(255,255,255,0.72)" stroke="rgba(0,0,0,0.08)" strokeWidth="0.6" />
          <rect x="40" y="71.8" width="3.4" height="3.4" rx="1" fill={accentHex} />
          <rect x="47" y="71.8" width="3.4" height="3.4" rx="1" fill="#34C759" />
          <rect x="54" y="71.8" width="3.4" height="3.4" rx="1" fill="#FF9500" />
        </g>

        {/* Right half: Dark */}
        <g clipPath={`url(#${uid}-right)`}>
          <rect width="132" height="82" fill={`url(#${uid}-wd)`} />
          <circle cx="102" cy="28" r="32" fill={accentHex} opacity="0.28" />
          <rect x="0" y="0" width="132" height="8" fill="rgba(22,22,28,0.78)" />
          <rect x="108" y="2.8" width="16" height="2.4" rx="1.2" fill="rgba(255,255,255,0.45)" />
          <rect x="20" y="18" width="92" height="46" rx="5" fill="#1F2128" stroke="rgba(255,255,255,0.12)" />
          <rect x="20" y="18" width="92" height="11" rx="5" fill="#2A2D36" />
          <rect x="20" y="24" width="92" height="5" fill="#2A2D36" />
          <rect x="51" y="36" width="28" height="3" rx="1.5" fill="rgba(255,255,255,0.34)" />
          <rect x="51" y="43" width="48" height="2.5" rx="1.25" fill="rgba(255,255,255,0.16)" />
          <rect x="51" y="51" width="20" height="6" rx="3" fill={accentHex} />
          <rect x="34" y="70" width="64" height="7" rx="3.5" fill="rgba(34,36,44,0.78)" stroke="rgba(255,255,255,0.12)" strokeWidth="0.6" />
          <rect x="68" y="71.8" width="3.4" height="3.4" rx="1" fill="#BF5AF2" />
          <rect x="75" y="71.8" width="3.4" height="3.4" rx="1" fill="#40CBE0" />
          <rect x="82" y="71.8" width="3.4" height="3.4" rx="1" fill="#FF375F" />
          <rect x="89" y="71.8" width="3.4" height="3.4" rx="1" fill={accentHex} />
        </g>

        {/* Crisp split divider */}
        <line x1="66" y1="0" x2="66" y2="82" stroke="rgba(255,255,255,0.45)" strokeWidth="0.9" />
      </svg>
    );
  }

  const isDark = mode === "prefer-dark";
  const topBar = isDark ? "rgba(22,22,28,0.78)" : "rgba(255,255,255,0.78)";
  const winBg = isDark ? "#1F2128" : "#FFFFFF";
  const winBorder = isDark ? "rgba(255,255,255,0.12)" : "rgba(0,0,0,0.08)";
  const titleBar = isDark ? "#2A2D36" : "#F2F2F7";
  const sidebar = isDark ? "#252730" : "#F7F7FA";
  const lineStrong = isDark ? "rgba(255,255,255,0.34)" : "rgba(29,29,31,0.22)";
  const lineSoft = isDark ? "rgba(255,255,255,0.15)" : "rgba(29,29,31,0.12)";
  const dockBg = isDark ? "rgba(34,36,44,0.78)" : "rgba(255,255,255,0.72)";
  const dockBorder = isDark ? "rgba(255,255,255,0.14)" : "rgba(0,0,0,0.08)";

  return (
    <svg viewBox="0 0 132 82" className="h-full w-full" aria-hidden="true">
      <defs>
        <linearGradient id={`${uid}-bg`} x1="0" y1="0" x2="1" y2="1">
          {isDark ? (
            <>
              <stop offset="0%" stopColor="#1B2845" />
              <stop offset="55%" stopColor="#141824" />
              <stop offset="100%" stopColor="#261E3D" />
            </>
          ) : (
            <>
              <stop offset="0%" stopColor="#D6E6FF" />
              <stop offset="55%" stopColor="#EEF2FA" />
              <stop offset="100%" stopColor="#CFD8F0" />
            </>
          )}
        </linearGradient>
      </defs>

      <rect width="132" height="82" fill={`url(#${uid}-bg)`} />
      <circle cx="96" cy="24" r="34" fill={accentHex} opacity={isDark ? 0.28 : 0.2} />
      <circle cx="28" cy="64" r="28" fill={accentHex} opacity={isDark ? 0.16 : 0.14} />

      {/* Menu bar */}
      <rect x="0" y="0" width="132" height="8" fill={topBar} />
      <rect x="6" y="2.8" width="18" height="2.4" rx="1.2" fill={lineStrong} />
      <rect x="108" y="2.8" width="18" height="2.4" rx="1.2" fill={lineStrong} />

      {/* Mini macOS window */}
      <rect x="20" y="18" width="92" height="46" rx="5" fill={winBg} stroke={winBorder} />
      <rect x="20" y="18" width="92" height="11" rx="5" fill={titleBar} />
      <rect x="20" y="24" width="92" height="5" fill={titleBar} />
      <circle cx="26.5" cy="23.5" r="1.8" fill="#FF5F57" />
      <circle cx="32.5" cy="23.5" r="1.8" fill="#FEBC2E" />
      <circle cx="38.5" cy="23.5" r="1.8" fill="#28C840" />

      {/* Sidebar inside mini window */}
      <rect x="20" y="29" width="24" height="35" fill={sidebar} />
      <rect x="25" y="35" width="14" height="3.2" rx="1.6" fill={accentHex} opacity="0.92" />
      <rect x="25" y="42" width="12" height="2.6" rx="1.3" fill={lineSoft} />
      <rect x="25" y="48" width="13" height="2.6" rx="1.3" fill={lineSoft} />

      {/* Content area */}
      <rect x="51" y="36" width="28" height="3" rx="1.5" fill={lineStrong} />
      <rect x="51" y="43" width="48" height="2.5" rx="1.25" fill={lineSoft} />
      <rect x="51" y="51" width="20" height="6" rx="3" fill={accentHex} />

      {/* Floating dock */}
      <rect x="34" y="70" width="64" height="7" rx="3.5" fill={dockBg} stroke={dockBorder} strokeWidth="0.6" />
      <rect x="42" y="71.8" width="3.4" height="3.4" rx="1" fill={accentHex} />
      <rect x="49" y="71.8" width="3.4" height="3.4" rx="1" fill="#34C759" />
      <rect x="56" y="71.8" width="3.4" height="3.4" rx="1" fill="#FF9500" />
      <rect x="63" y="71.8" width="3.4" height="3.4" rx="1" fill="#BF5AF2" />
      <rect x="70" y="71.8" width="3.4" height="3.4" rx="1" fill="#40CBE0" />
      <rect x="77" y="71.8" width="3.4" height="3.4" rx="1" fill="#FF375F" />
      <rect x="84" y="71.8" width="3.4" height="3.4" rx="1" fill={accentHex} opacity="0.7" />
    </svg>
  );
}

export function DesktopPreviewCard({
  mode,
  label,
  selected,
  accentHex,
  disabled = false,
  onSelect,
}: DesktopPreviewCardProps) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      disabled={disabled}
      onClick={() => onSelect(mode)}
      className="group flex flex-col items-center gap-2 rounded-[10px] p-1 text-center transition-transform focus-visible:outline-none focus-visible:ring-2 disabled:opacity-55"
      style={{
        outlineOffset: 2,
      }}
    >
      <div
        className="relative aspect-[132/82] w-full overflow-hidden rounded-[9px] transition-all duration-150"
        style={{
          boxShadow: selected
            ? `0 0 0 2px var(--macos-card-bg), 0 0 0 4px ${accentHex}, 0 8px 20px rgba(0,0,0,0.14)`
            : "0 0 0 1px var(--macos-separator), 0 4px 12px rgba(0,0,0,0.06)",
        }}
      >
        <MiniDesktopArt mode={mode} accentHex={accentHex} />
        {selected && (
          <span
            className="absolute right-1.5 top-1.5 flex h-[18px] w-[18px] items-center justify-center rounded-full text-white"
            style={{
              backgroundColor: accentHex,
              boxShadow: "0 2px 6px rgba(0, 0, 0, 0.28)",
            }}
          >
            <Check size={11} strokeWidth={2.7} />
          </span>
        )}
      </div>
      <span
        className="text-[12.5px] transition-colors"
        style={{
          fontWeight: selected ? 600 : 500,
          color: selected ? "var(--macos-label)" : "var(--macos-secondary-label)",
        }}
      >
        {label}
      </span>
    </button>
  );
}
