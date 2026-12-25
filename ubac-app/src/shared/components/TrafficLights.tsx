import React, { useState } from "react";
import { windowAction } from "@/shared/api-client";
import { cn } from "@/shared/utils/cn";

export interface ITrafficLightsProps {
  focused?: boolean;
  allowMaximize?: boolean;
  onClose?: () => void;
  onMinimize?: () => void;
  onZoom?: (fullscreen: boolean) => void;
  className?: string;
}

export const TrafficLights: React.FC<ITrafficLightsProps> = ({
  focused = true,
  allowMaximize = true,
  onClose,
  onMinimize,
  onZoom,
  className,
}) => {
  const [hovered, setHovered] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const handleClose = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (onClose) onClose();
    else void windowAction("close");
  };

  const handleMinimize = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (onMinimize) onMinimize();
    else void windowAction("minimize");
  };

  const handleZoom = (e: React.MouseEvent) => {
    e.stopPropagation();
    const next = !isFullscreen;
    if (e.altKey || !allowMaximize) {
      setIsFullscreen(next);
      if (onZoom) onZoom(next);
      else void windowAction("toggleFullscreen");
    } else if (onZoom) {
      setIsFullscreen(next);
      onZoom(next);
    } else {
      void windowAction("toggleMaximize");
    }
  };

  const mutedBg = "bg-[rgba(142,142,147,0.34)] border-[rgba(0,0,0,0.08)] dark:bg-[rgba(255,255,255,0.18)] dark:border-[rgba(255,255,255,0.06)]";

  return (
    <div
      className={cn("inline-flex items-center gap-[8px] shrink-0", className)}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      role="group"
      aria-label="Window controls"
    >
      <button
        type="button"
        onClick={handleClose}
        aria-label="Close window"
        className={cn(
          "relative flex h-[12px] w-[12px] items-center justify-center rounded-full border transition-colors duration-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent active:brightness-90",
          focused
            ? "bg-[#FF5F57] border-[#E0443E]/60"
            : mutedBg,
        )}
      >
        <svg
          width="8"
          height="8"
          viewBox="0 0 8 8"
          fill="none"
          aria-hidden="true"
          className={cn("transition-opacity duration-100", hovered ? "opacity-100" : "opacity-0")}
        >
          <path
            d="M1.8 1.8L6.2 6.2M6.2 1.8L1.8 6.2"
            stroke="#4D0000"
            strokeWidth="1.2"
            strokeLinecap="round"
          />
        </svg>
      </button>

      <button
        type="button"
        onClick={handleMinimize}
        aria-label="Minimize window"
        className={cn(
          "relative flex h-[12px] w-[12px] items-center justify-center rounded-full border transition-colors duration-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent active:brightness-90",
          focused
            ? "bg-[#FEBC2E] border-[#DEA123]/60"
            : mutedBg,
        )}
      >
        <svg
          width="8"
          height="8"
          viewBox="0 0 8 8"
          fill="none"
          aria-hidden="true"
          className={cn("transition-opacity duration-100", hovered ? "opacity-100" : "opacity-0")}
        >
          <path
            d="M1.5 4H6.5"
            stroke="#593B00"
            strokeWidth="1.25"
            strokeLinecap="round"
          />
        </svg>
      </button>

      <button
        type="button"
        onClick={handleZoom}
        aria-label={isFullscreen ? "Exit zoom" : "Zoom window"}
        className={cn(
          "relative flex h-[12px] w-[12px] items-center justify-center rounded-full border transition-colors duration-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent active:brightness-90",
          focused
            ? "bg-[#28C840] border-[#1AAB29]/60"
            : mutedBg,
        )}
      >
        <svg
          width="8"
          height="8"
          viewBox="0 0 8 8"
          fill="none"
          aria-hidden="true"
          className={cn("transition-opacity duration-100", hovered ? "opacity-100" : "opacity-0")}
        >
          <path d="M1.8 6.2V3.5L4.5 6.2H1.8Z" fill="#004D0D" />
          <path d="M6.2 1.8V4.5L3.5 1.8H6.2Z" fill="#004D0D" />
        </svg>
      </button>
    </div>
  );
};
