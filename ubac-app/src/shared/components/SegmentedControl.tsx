import React, { useId } from "react";
import { motion } from "framer-motion";
import { getMotionTransition, MACOS_SPRING_SNAPPY } from "@/shared/tokens";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface ISegmentedOption<T extends string> {
  value: T;
  label: string;
  icon?: React.ReactNode;
}

export interface ISegmentedControlProps<T extends string> {
  options: Array<ISegmentedOption<T>>;
  value: T;
  onChange: (val: T) => void;
  size?: "sm" | "md";
  layoutId?: string;
  className?: string;
  ariaLabel?: string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  size = "md",
  layoutId,
  className,
  ariaLabel,
}: ISegmentedControlProps<T>) {
  const autoId = useId();
  const pillId = layoutId || `ubac-segment-${autoId}`;
  const reducedMotion = useUbacReducedMotion();

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={cn(
        "relative inline-flex items-center p-[2px] rounded-[7px]",
        "bg-[var(--macos-inset-bg)] border border-macos-separator",
        className,
      )}
    >
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(option.value)}
            className={cn(
              "relative z-10 inline-flex items-center justify-center gap-1.5 rounded-[5px] font-medium whitespace-nowrap select-none",
              "transition-colors duration-150 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-macos-accent",
              size === "sm" ? "h-[22px] px-2.5 text-[11.5px]" : "h-[26px] px-3 text-[12.5px]",
              selected
                ? "text-macos-label"
                : "text-macos-secondary-label hover:text-macos-label",
            )}
          >
            {selected && (
              <motion.span
                layoutId={pillId}
                transition={getMotionTransition(MACOS_SPRING_SNAPPY, reducedMotion)}
                className="absolute inset-0 -z-10 rounded-[5px] bg-macos-card border border-[var(--macos-control-border)] shadow-macos-control"
              />
            )}
            {option.icon && (
              <span className="inline-flex items-center justify-center shrink-0">
                {option.icon}
              </span>
            )}
            <span>{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}
