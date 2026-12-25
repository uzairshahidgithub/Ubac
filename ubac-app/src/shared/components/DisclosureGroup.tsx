import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronRight } from "lucide-react";
import { getMotionTransition, MACOS_EASE } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface IDisclosureGroupProps {
  title: string;
  subtitle?: string;
  defaultOpen?: boolean;
  badge?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}

export const DisclosureGroup: React.FC<IDisclosureGroupProps> = ({
  title,
  subtitle,
  defaultOpen = false,
  badge,
  children,
  className,
}) => {
  const [open, setOpen] = useState(defaultOpen);
  const reducedMotion = useUbacReducedMotion();

  return (
    <div
      className={cn(
        "rounded-[10px] border border-macos-separator bg-macos-card overflow-hidden",
        className,
      )}
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-macos-hover focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-macos-accent"
      >
        <div className="flex min-w-0 items-center gap-2.5">
          <motion.span
            initial={false}
            animate={{ rotate: open ? 90 : 0 }}
            transition={getMotionTransition({ duration: 0.18, ease: MACOS_EASE }, reducedMotion)}
            className="inline-flex h-[18px] w-[18px] shrink-0 items-center justify-center text-macos-secondary-label"
          >
            <ChevronRight className="h-[15px] w-[15px]" strokeWidth={1.75} />
          </motion.span>
          <div className="min-w-0">
            <div className="truncate text-[13px] font-medium text-macos-label leading-snug">
              {title}
            </div>
            {subtitle && (
              <div className="truncate text-[12px] text-macos-secondary-label leading-snug">
                {subtitle}
              </div>
            )}
          </div>
        </div>
        {badge && <div className="shrink-0">{badge}</div>}
      </button>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            key="content"
            initial={reducedMotion ? false : { height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={reducedMotion ? { opacity: 0 } : { height: 0, opacity: 0 }}
            transition={getMotionTransition({ duration: 0.2, ease: MACOS_EASE }, reducedMotion)}
            className="overflow-hidden border-t border-macos-separator"
          >
            <div className="px-4 py-3">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
