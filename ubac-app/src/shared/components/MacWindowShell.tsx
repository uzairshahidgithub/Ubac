import React, { useEffect } from "react";
import { motion } from "framer-motion";
import {
  Gauge,
  History,
  Info,
  Layers,
  Palette,
  PanelLeft,
  Puzzle,
  Type,
  type LucideIcon,
} from "lucide-react";
import type { NavSection } from "@/shared/api-client";
import { useAppStore } from "@/shared/store/appStore";
import { getMotionTransition, MACOS_SPRING_SNAPPY } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { TrafficLights } from "./TrafficLights";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface IMacWindowShellProps {
  title: string;
  subtitle?: string;
  headerActions?: React.ReactNode;
  children: React.ReactNode;
  sidebarFooter?: React.ReactNode;
  className?: string;
}

interface INavItemDef {
  id: Exclude<NavSection, "storybook">;
  label: string;
  shortcut: string;
  icon: LucideIcon;
}

const NAV_ITEMS: INavItemDef[] = [
  { id: "appearance", label: "Appearance", shortcut: "1", icon: Palette },
  { id: "typography", label: "Typography & Emojis", shortcut: "2", icon: Type },
  { id: "extensions", label: "Desktop Features", shortcut: "3", icon: Puzzle },
  { id: "performance", label: "Speed & Smoothness", shortcut: "4", icon: Gauge },
  { id: "backups", label: "Backups", shortcut: "5", icon: History },
  { id: "about", label: "About", shortcut: "6", icon: Info },
];

export const MacWindowShell: React.FC<IMacWindowShellProps> = ({
  title,
  subtitle,
  headerActions,
  children,
  sidebarFooter,
  className,
}) => {
  const activeSection = useAppStore((s) => s.activeSection);
  const setActiveSection = useAppStore((s) => s.setActiveSection);
  const sidebarCollapsed = useAppStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useAppStore((s) => s.toggleSidebar);
  const windowFocused = useAppStore((s) => s.windowFocused);
  const ubacIconUrl = useAppStore((s) => s.ubacIconUrl);
  const reducedMotion = useUbacReducedMotion();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isEditable =
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable);

      if ((e.ctrlKey || e.metaKey) && e.key === "\\") {
        e.preventDefault();
        toggleSidebar();
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "d") {
        e.preventDefault();
        setActiveSection("storybook");
        return;
      }

      if (!isEditable && (e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey) {
        const idx = Number(e.key);
        if (idx >= 1 && idx <= NAV_ITEMS.length) {
          const item = NAV_ITEMS[idx - 1];
          if (item) {
            e.preventDefault();
            setActiveSection(item.id);
          }
        }
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [setActiveSection, toggleSidebar]);

  return (
    <div
      className={cn(
        "relative flex h-full w-full overflow-hidden rounded-[12px] bg-macos-window text-macos-label ubac-specular-frame",
        className,
      )}
    >
      {/* Collapsible Translucent Vibrancy Sidebar */}
      <motion.aside
        initial={false}
        animate={{ width: sidebarCollapsed ? 0 : 228, opacity: sidebarCollapsed ? 0 : 1 }}
        transition={getMotionTransition(MACOS_SPRING_SNAPPY, reducedMotion)}
        aria-hidden={sidebarCollapsed}
        className={cn(
          "relative z-20 flex h-full shrink-0 flex-col overflow-hidden border-r border-macos-separator vibrancy-sidebar",
          sidebarCollapsed && "pointer-events-none border-r-0",
        )}
      >
        <div className="flex h-[52px] w-[228px] shrink-0 items-center justify-between px-4" data-tauri-drag-region>
          <TrafficLights focused={windowFocused} />
          <div className="flex items-center gap-2 pointer-events-none">
            <img
              src={ubacIconUrl}
              alt=""
              width={18}
              height={18}
              className="h-[18px] w-[18px] rounded-[4px] object-contain"
              draggable={false}
            />
            <span className="text-[13px] font-semibold tracking-[-0.015em] text-macos-label">
              Ubac
            </span>
          </div>
        </div>

        <nav
          aria-label="Primary navigation"
          className="flex w-[228px] flex-1 flex-col gap-0.5 overflow-y-auto px-2.5 py-2"
        >
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveSection(item.id)}
                aria-current={active ? "page" : undefined}
                title={`${item.label} (Ctrl+${item.shortcut})`}
                className={cn(
                  "relative flex h-[34px] w-full items-center gap-2.5 rounded-[7px] px-2.5 text-left text-[13px] font-medium",
                  "transition-colors duration-150 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-1px] focus-visible:outline-macos-accent",
                  active
                    ? "text-macos-label"
                    : "text-macos-secondary-label hover:bg-macos-hover hover:text-macos-label",
                )}
              >
                {active && (
                  <motion.span
                    layoutId="ubac-sidebar-pill"
                    transition={getMotionTransition(MACOS_SPRING_SNAPPY, reducedMotion)}
                    className="absolute inset-0 -z-10 rounded-[7px] bg-macos-accent-soft border border-macos-separator"
                  />
                )}
                <Icon
                  className={cn(
                    "h-[15px] w-[15px] shrink-0",
                    active ? "text-macos-accent" : "text-macos-secondary-label",
                  )}
                  strokeWidth={1.75}
                />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="flex w-[228px] shrink-0 flex-col gap-2 border-t border-macos-separator p-2.5">
          {sidebarFooter}
          <button
            type="button"
            onClick={() => setActiveSection("storybook")}
            aria-current={activeSection === "storybook" ? "page" : undefined}
            title="Design System (Ctrl+Shift+D)"
            className={cn(
              "flex h-[30px] w-full items-center gap-2 rounded-[6px] px-2.5 text-[12px] font-medium transition-colors",
              "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-1px] focus-visible:outline-macos-accent",
              activeSection === "storybook"
                ? "bg-macos-accent-soft text-macos-label"
                : "text-macos-secondary-label hover:bg-macos-hover hover:text-macos-label",
            )}
          >
            <Layers className="h-[13.5px] w-[13.5px] shrink-0" strokeWidth={1.75} />
            <span className="truncate">Design System</span>
          </button>
        </div>
      </motion.aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden bg-macos-window">
        <header
          data-tauri-drag-region
          className="macos-titlebar relative z-10 flex h-[52px] shrink-0 items-center justify-between gap-3 border-b border-macos-separator px-4"
        >
          <div className="flex min-w-0 items-center gap-3">
            {sidebarCollapsed && (
              <TrafficLights focused={windowFocused} className="mr-1" />
            )}
            <button
              type="button"
              onClick={toggleSidebar}
              aria-label={sidebarCollapsed ? "Show sidebar" : "Hide sidebar"}
              title={sidebarCollapsed ? "Show sidebar (Ctrl+\\)" : "Hide sidebar (Ctrl+\\)"}
              className="inline-flex h-[28px] w-[28px] shrink-0 items-center justify-center rounded-[6px] text-macos-secondary-label hover:bg-macos-hover hover:text-macos-label transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-macos-accent"
            >
              <PanelLeft className="h-[16px] w-[16px]" strokeWidth={1.75} />
            </button>

            <div className="flex min-w-0 items-baseline gap-2.5 pointer-events-none">
              <h1 className="truncate text-[15px] font-semibold tracking-[-0.015em] text-macos-label">
                {title}
              </h1>
              {subtitle && (
                <span className="hidden truncate text-[12px] text-macos-secondary-label sm:inline">
                  {subtitle}
                </span>
              )}
            </div>
          </div>

          {headerActions && (
            <div className="flex shrink-0 items-center gap-2">{headerActions}</div>
          )}
        </header>

        <main className="relative flex-1 overflow-y-auto overflow-x-hidden px-6 py-5">
          {children}
        </main>
      </div>
    </div>
  );
};
