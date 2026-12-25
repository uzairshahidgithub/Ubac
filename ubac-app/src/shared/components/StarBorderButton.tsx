import React from "react";
import { cn } from "@/shared/utils/cn";
import { useUbacReducedMotion } from "./useUbacReducedMotion";

export interface IStarBorderButtonProps {
  children: React.ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  className?: string;
  ariaLabel?: string;
  type?: "button" | "submit" | "reset";
}

export const StarBorderButton: React.FC<IStarBorderButtonProps> = ({
  children,
  onClick,
  disabled = false,
  className,
  ariaLabel,
  type = "button",
}) => {
  const reducedMotion = useUbacReducedMotion();

  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      aria-label={ariaLabel}
      className={cn(
        "group relative inline-flex min-w-[184px] h-[44px] items-center justify-center overflow-hidden rounded-[14px] p-[1.5px]",
        "select-none transition-transform duration-100 ease-macos",
        "active:scale-[0.98] disabled:opacity-45 disabled:pointer-events-none",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white/80",
        "shadow-[0_10px_28px_-10px_rgba(0,0,0,0.55)]",
        className,
      )}
    >
      {/* Orbiting star bloom strictly clipped inside the 14px perimeter */}
      <span
        aria-hidden="true"
        className={cn(
          "pointer-events-none absolute -inset-[120%] opacity-90 transition-opacity duration-300 group-hover:opacity-100",
          !reducedMotion && "ubac-star-orbit",
        )}
        style={{
          background:
            "conic-gradient(from 0deg, transparent 0deg, transparent 210deg, rgba(120,180,255,0.22) 255deg, rgba(255,255,255,0.95) 292deg, rgba(110,200,255,0.75) 315deg, transparent 345deg)",
        }}
      />

      {/* Base subtle hairline rim */}
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 rounded-[14px] ring-1 ring-inset ring-white/[0.12]"
      />

      {/* Dark obsidian button face */}
      <span
        className={cn(
          "relative z-10 flex h-full w-full items-center justify-center gap-2 rounded-[12.5px] px-7",
          "bg-[#111216]/95 text-[14px] font-medium tracking-[-0.01em] text-white whitespace-nowrap",
          "transition-colors duration-150 group-hover:bg-[#16181e]/95",
          "shadow-[inset_0_1px_0_rgba(255,255,255,0.14)]",
        )}
      >
        {children}
      </span>
    </button>
  );
};
