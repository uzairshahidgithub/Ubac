import React from "react";
import * as SliderPrimitive from "@radix-ui/react-slider";
import { cn } from "@/shared/utils/cn";

export interface IMacSliderProps {
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (v: number) => void;
  ariaLabel?: string;
  disabled?: boolean;
  className?: string;
}

export const MacSlider: React.FC<IMacSliderProps> = ({
  value,
  min,
  max,
  step = 1,
  onChange,
  ariaLabel,
  disabled = false,
  className,
}) => {
  return (
    <SliderPrimitive.Root
      value={[value]}
      min={min}
      max={max}
      step={step}
      disabled={disabled}
      onValueChange={(vals) => {
        if (typeof vals[0] === "number") onChange(vals[0]);
      }}
      className={cn(
        "relative flex h-[20px] w-full touch-none select-none items-center",
        disabled && "opacity-45 pointer-events-none",
        className,
      )}
    >
      <SliderPrimitive.Track className="relative h-[4px] w-full grow overflow-hidden rounded-full bg-[rgba(120,120,128,0.24)] dark:bg-[rgba(255,255,255,0.16)]">
        <SliderPrimitive.Range className="absolute h-full rounded-full bg-macos-accent" />
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb
        aria-label={ariaLabel}
        className={cn(
          "block h-[16px] w-[16px] rounded-full bg-white border border-[rgba(0,0,0,0.12)]",
          "shadow-[0_1px_4px_rgba(0,0,0,0.22),0_0_0_0.5px_rgba(0,0,0,0.06)]",
          "transition-transform duration-100 ease-macos hover:scale-105 active:scale-95",
          "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-macos-accent",
        )}
      />
    </SliderPrimitive.Root>
  );
};
